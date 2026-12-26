"""
Lyta Engine — DSTV (.nc1) dosya ve klasör analizörü + önizleme geometri çıkarıcısı.
"""
from __future__ import annotations

import os
import re
from dataclasses import replace

from lyta.core.bending import parse_ka_blocks, process_ka_plate, unfold_l
from lyta.core.checks import cut_warnings
from lyta.core.config import Settings
from lyta.core.dstv import (
    F_CODE,
    F_HEIGHT,
    F_LENGTH,
    F_MATERIAL,
    F_PIECE,
    F_PROFILE,
    F_QTY,
    F_TF,
    F_TW,
    F_WIDTH,
    Nc1,
    extract_plate_geometry,
    list_nc1,
    map_material,
    read_text,
)
from lyta.core.marking import (
    build_mark_text,
    inject_si_block,
    place_bend_angle_marks,
    place_mark_text,
)
from lyta.core.models import (
    BendLine,
    KIND_BENT,
    KIND_ERROR,
    KIND_MANUAL,
    KIND_PLATE,
    KIND_SKIP,
    PartResult,
)
from lyta.core.shape import extract_shape, flatten
from lyta.core.utils import fmt_mm, format_bend_label, parse_qty_int
from lyta.i18n import t

L_PROFILE_RE = re.compile(r"L\s*\d")


def analyze_file(path: str, s: Settings) -> PartResult:
    fname = os.path.basename(path)
    ov = s.get_override(path)
    try:
        nc = Nc1(path)
    except Exception as ex:
        return PartResult(fname, path, KIND_ERROR, note=t("err.unreadable", s.language, err=ex), override=ov)

    res = PartResult(fname, path, KIND_SKIP, encoding=nc.encoding, override=ov)
    if not nc.valid:
        res.note = t("err.no_header", s.language)
        return res

    res.piece = nc.get(F_PIECE)
    res.profile = nc.get(F_PROFILE)
    res.qty_orig = nc.get(F_QTY)
    orig_qty = parse_qty_int(res.qty_orig, default=1)
    if ov.qty is not None:
        eff_qty = max(0, int(ov.qty))
        res.qty = str(eff_qty)
    else:
        eff_qty = orig_qty
        res.qty = res.qty_orig
    res.material_old = nc.get(F_MATERIAL)
    code = nc.get(F_CODE).upper()
    prof = res.profile.upper()
    lang = s.language

    if not ov.include:
        res.kind = KIND_SKIP
        res.thickness = nc.getf(F_TF) or nc.getf(F_WIDTH)
        res.length, res.width = nc.getf(F_LENGTH), nc.getf(F_HEIGHT)
        res.note = t("status.excluded", lang)
        return res

    if eff_qty <= 0:
        res.kind = KIND_SKIP
        res.qty = "0"
        res.thickness = nc.getf(F_TF) or nc.getf(F_WIDTH)
        res.length, res.width = nc.getf(F_LENGTH), nc.getf(F_HEIGHT)
        res.note = t("status.qty_zero", lang)
        return res

    plate_prefix = prof.startswith(("PL", "BL")) or (s.convert_fl and prof.startswith("FL"))
    ka_bends: list[BendLine] = []
    if code == "B" and plate_prefix:
        ka_bends = parse_ka_blocks(nc)
        res.kind = KIND_BENT if ka_bends else KIND_PLATE
    elif code == "L" and (
        prof.startswith(("BL", "PL")) or (s.convert_l and L_PROFILE_RE.match(prof))
    ):
        if not s.unfold_l:
            res.note = t("status.unfold_off", lang)
            return res
        res.kind = KIND_BENT
    else:
        res.note = t("status.not_plate", lang, prof=res.profile, code=code)
        return res

    # Profil, malzeme ve adet
    hdr_notes: list[str] = []
    if res.profile != "PL":
        nc.set(F_PROFILE, "  PL")
        res.changes.append(t("status.chg_profile", lang, old=res.profile))
        hdr_notes.append("PL")

    mat_mode = ov.material if ov.material else s.material_mode
    res.material_new = map_material(res.material_old, mat_mode)
    if res.material_new != res.material_old:
        nc.set(F_MATERIAL, f"  {res.material_new}")
        res.changes.append(t("status.chg_material", lang, old=res.material_old, new=res.material_new))
        hdr_notes.append(res.material_new)

    if ov.qty is not None and eff_qty != orig_qty:
        nc.set(F_QTY, f"  {eff_qty}")
        res.changes.append(t("status.chg_qty", lang, old=res.qty_orig or orig_qty, new=eff_qty))
        hdr_notes.append(f"x{eff_qty}")

    part_notes: list[str] = []
    if res.kind == KIND_PLATE:
        res.thickness = nc.getf(F_WIDTH) or nc.getf(F_TF)
        res.length, res.width = nc.getf(F_LENGTH), nc.getf(F_HEIGHT)
        res.output_lines = nc.lines
        # Başlıktaki boy kesilmeden önceki parçaya ait olabilir; listede kesilecek konturun ölçüsü görünür
        outer = extract_shape(nc.lines)[0]
        if len(outer) >= 3:
            pts = flatten(outer)
            for name, vals in (("length", [q[0] for q in pts]), ("width", [q[1] for q in pts])):
                if abs(max(vals) - min(vals) - getattr(res, name)) > 0.5:
                    setattr(res, name, round(max(vals) - min(vals), 2))
    elif ka_bends:
        new_lines, info = process_ka_plate(nc, s, ka_bends, ov)
        res.bend_info = info
        res.warnings = list(info["warnings"])
        res.thickness = info["t"]
        res.length, res.width = info["length"], info["w"]
        res.output_lines = new_lines
        ang_txt = ", ".join(format_bend_label(b.angle, style="ui") for b in info["bends"])
        b_note = t("status.ka_bends", lang, n=len(ka_bends), ang=ang_txt)
        if s.bend_section_only:
            b_note += t("status.sec_only_tag", lang)
        elif info.get("bd_zero"):
            b_note += t("status.no_bd_tag", lang)
        res.changes.append(b_note)
        part_notes.append(b_note)
    else:
        new_lines, info, err = unfold_l(nc, s, ov)
        if new_lines is None:
            res.kind = KIND_MANUAL
            res.note = err
            res.thickness = nc.getf(F_TF)
            return res
        res.bend_info = info
        res.warnings = list(info["warnings"])
        res.thickness = info["t"]
        res.length, res.width = info["length"], info["w"]
        res.output_lines = new_lines
        if s.bend_section_only:
            u_note = t("status.l_sec_only", lang, a=fmt_mm(info["a"]), b=fmt_mm(info["b"]))
        elif abs(info["bd"]) < 1e-6:
            u_note = t("status.l_no_bd", lang, a=fmt_mm(info["a"]), b=fmt_mm(info["b"]), w=fmt_mm(info["w"]))
        else:
            u_note = t(
                "status.l_unfold",
                lang,
                a=fmt_mm(info["a"]),
                b=fmt_mm(info["b"]),
                bd=f"{info['bd']:.1f}",
                w=fmt_mm(info["w"]),
            )
        res.changes.append(f"{u_note} ({info['bd_label']})")
        part_notes.append(u_note)
        if info["flipped"]:
            res.changes.append(t("part.det_hole_flipped", lang))
            part_notes.append(t("status.flipped", lang))

    if s.check_cut and res.output_lines and not (res.kind == KIND_BENT and s.bend_section_only):
        res.warnings += cut_warnings(res.output_lines, res.thickness, s)

    # Opsiyonel lazer yazısı (SI / DXF markalama) + opsiyonel büküm açısı kazıma
    mtext_si = build_mark_text(res.piece, os.path.dirname(path), s, ov, preserve_turkish=False)
    mtext_dxf = build_mark_text(res.piece, os.path.dirname(path), s, ov, preserve_turkish=True)
    need_geo = bool(mtext_si or mtext_dxf) or (
        s.bend_mark_angle and res.bend_info and s.bend_line != "NONE"
    )
    if need_geo and res.output_lines:
        outer_pts, inner_geo, holes_geo = extract_plate_geometry(res.output_lines)
        bends_geo = (res.bend_info or {}).get("bends")
        by = (res.bend_info or {}).get("y_bend")
        if mtext_si or mtext_dxf:
            mark = place_mark_text(
                outer_pts, holes_geo, mtext_dxf or mtext_si, s.mark_height, bend_y=by, bends=bends_geo,
                inner=inner_geo,
            )
            if mark:
                mark["text"] = mtext_si
                mark["dxf_text"] = mtext_dxf
                res.output_lines = inject_si_block(res.output_lines, mark, nc.eol)
                res.mark_info = mark
                m_note = t("status.mark", lang, txt=mtext_dxf or mtext_si)
                res.changes.append(m_note)
                part_notes.append(m_note)
            elif outer_pts:
                res.warnings.append(t("status.mark_no_room", lang))

        if s.bend_mark_angle and res.bend_info and bends_geo and s.bend_line != "NONE":
            ang_marks = place_bend_angle_marks(
                outer_pts, holes_geo, bends_geo, s.mark_height, lang, inner=inner_geo,
                boxes=[res.mark_info["rect"]] if res.mark_info else None,
            )
            if len(ang_marks) < len(bends_geo):
                res.warnings.append(t("status.angle_no_room", lang, n=len(bends_geo) - len(ang_marks)))
            if ang_marks:
                res.bend_info["angle_marks"] = ang_marks
                for am in ang_marks:
                    res.output_lines = inject_si_block(res.output_lines, am, nc.eol)
                res.changes.append(t("status.angle_marked", lang))
                part_notes.append(t("status.angle_marked", lang))

    res.needs_write = bool(res.changes)
    note_parts = list(part_notes)
    if hdr_notes:
        note_parts.append(" · ".join(hdr_notes) if part_notes else " | ".join(res.changes))
    res.note = "  ·  ".join(note_parts) if note_parts else t("status.already_ok", lang)
    if res.warnings:
        res.note = f"{res.warnings[0]}  |  {res.note}"
    return res


def analyze_directory(folder: str, s: Settings) -> list[PartResult]:
    """Klasördeki tüm DSTV (.nc1) dosyalarını analiz edip PartResult listesi döner."""
    return [analyze_file(path, s) for path in list_nc1(folder)]


def analyze_revision(folder: str, s: Settings) -> list[PartResult]:
    """Karşılaştırma için: parça ayarları ve lazer yazısı olmadan, dosyada ne varsa onu okur."""
    plain = replace(
        s, overrides={}, deltas={}, mark_enabled=False, bend_mark_angle=False, check_cut=False,
        unfold_l=True, bend_section_only=False, material_mode="NONE",
    )
    return analyze_directory(folder, plain)


def preview_geometry(res: PartResult) -> dict | None:
    """Önizleme için çıktı dosyasındaki dış kontur, iç konturlar, delikler ve markalamayı çıkarır."""
    if not res.output_lines:
        return None
    outer, inner, holes = extract_plate_geometry(res.output_lines)
    if not outer:
        return None
    bi = res.bend_info or {}
    return {
        "outer": outer,
        "inner": inner,
        "holes": holes,
        "bend_y": bi.get("y_bend"),
        "leg_v": bi.get("leg_v"),
        "leg_u": bi.get("leg_u"),
        "warn_hole_indices": set(bi.get("warn_hole_indices", [])),
        "bend_segments": bi.get("bend_segments"),
        "bend_line_mode": bi.get("bend_line_mode"),
        "bends": bi.get("bends", []),
        "angle_marks": bi.get("angle_marks", []),
        "bend_source": bi.get("source"),
        "mark": res.mark_info,
    }
