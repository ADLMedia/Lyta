"""
Lyta Exporters — Tekil parça 1:1 DXF (R2000) ihracı.
"""
from __future__ import annotations

import math
import os

import ezdxf
from ezdxf.enums import TextEntityAlignment

from lyta.core.config import Settings
from lyta.core.marking import build_vector_text_strokes, sanitize_dxf_text
from lyta.core.models import BendLine, KIND_BENT, PartResult
from lyta.core.section import MANY_BENDS, compute_bend_section_data, compute_bent_3views_data
from lyta.core.shape import flatten
from lyta.core.standards import resolve_standard
from lyta.core.utils import (
    _clean_dxf_tr_text,
    fmt_mm,
    fmt_thk,
    format_angle_val,
    format_bend_label,
)
from lyta.exporters.dxf_common import (
    _dxf_dim_linear,
    _emit_bent_3views_to_msp,
    _emit_contour_dxf,
    _emit_section_profile_dxf,
    _lwpoly_bbox,
    _slot_to_lwpoly,
    extract_plate_dxf_geometry,
    setup_dxf_layers,
)
from lyta.i18n import t


def _text_spot_free(cx, cy, ux, uy, half_w, half_h, obstacles, size) -> bool:
    """Döndürülmüş yazı kutusu plakanın içinde mi ve hiçbir deliğe/boşluğa değmiyor mu."""
    for sx in (-half_w, half_w):
        for sy in (-half_h, half_h):
            x, y = cx + ux * sx - uy * sy, cy + uy * sx + ux * sy
            if not (0.0 <= x <= size[0] and 0.0 <= y <= size[1]):
                return False
    for ox, oy, r in obstacles:
        a, b = (ox - cx) * ux + (oy - cy) * uy, -(ox - cx) * uy + (oy - cy) * ux
        if math.hypot(max(abs(a) - half_w, 0.0), max(abs(b) - half_h, 0.0)) <= r + 0.5:
            return False
    return True


def export_dxf(res: PartResult, s: Settings, target_path: str) -> str:
    """Parçayı 1:1 ölçekli DXF R2000 (mm) dosyasına aktarır."""
    if not res.output_lines:
        raise ValueError(t("err.no_output", s.language))

    lang = s.language
    std = resolve_standard(s.drawing_standard, lang)

    # Bükümlü parçalarda 'Sadece 3 görünüş + kesit' modu açıksa düz açınım (CUT) yerine 1:1 3 görünüş çizilir
    if res.kind == KIND_BENT and s.bend_section_only:
        v3 = compute_bent_3views_data(res, dim_mode=s.section_dim_mode, projection=std.projection)
        if v3:
            doc = ezdxf.new("R2000", setup=True)
            lyrs = setup_dxf_layers(doc, s.dxf_mark_layer)
            msp = doc.modelspace()

            pad = max(v3["th"] * 2.5, 30.0)
            hdr_h = max(v3["th"] * 3.8, 42.0)
            t_main = hdr_h * 0.32
            t_sub = hdr_h * 0.23
            poz_lbl = _clean_dxf_tr_text(res.piece or os.path.splitext(res.filename)[0]) or t("dxf.part_word", lang)
            mat_lbl = _clean_dxf_tr_text(res.material_new or res.material_old or "MS") or "MS"
            hdr_txt1 = (
                f"{t('dxf.pos', lang)}: {poz_lbl}  |  {t('dxf.qty', lang)}: {res.qty or '1'}  |  "
                f"{t('dxf.only_3views_tag', lang)}  [{std.short_label}]"
            )
            hdr_txt2 = (
                f"{t('dxf.material', lang)}: {mat_lbl}  |  {t('dxf.thickness', lang)} t={fmt_thk(v3['t'])} mm  |  "
                f"{t('dxf.length', lang)}: {fmt_mm(v3['bend_len'])} mm  |  "
                f"{t('dxf.folded_env', lang)}: {fmt_mm(v3['sec_w'])} × {fmt_mm(v3['sec_h'])} mm"
            )
            min_hdr_w = max(len(hdr_txt1) * t_main * 0.8, len(hdr_txt2) * t_sub * 0.75) + pad * 2.0
            box_w = max(v3["total_w"] + 2.0 * pad, min_hdr_w)
            box_h = v3["total_h"] + 2.0 * pad + hdr_h

            msp.add_lwpolyline(
                [(0.0, 0.0), (round(box_w, 3), 0.0), (round(box_w, 3), round(box_h, 3)), (0.0, round(box_h, 3))],
                close=True,
                dxfattribs=lyrs["cerceve"],
            )
            div_y = box_h - hdr_h
            msp.add_line((0.0, round(div_y, 3)), (round(box_w, 3), round(div_y, 3)), dxfattribs=lyrs["cerceve"])
            msp.add_text(
                hdr_txt1,
                height=round(t_main, 2),
                dxfattribs=lyrs["baslik"],
            ).set_placement((round(pad * 0.7, 2), round(box_h - hdr_h * 0.34, 2)), align=TextEntityAlignment.MIDDLE_LEFT)
            msp.add_text(
                hdr_txt2,
                height=round(t_sub, 2),
                dxfattribs=lyrs["etiket"],
            ).set_placement((round(pad * 0.7, 2), round(div_y + hdr_h * 0.25, 2)), align=TextEntityAlignment.MIDDLE_LEFT)

            _emit_bent_3views_to_msp(
                msp, v3, pad, pad,
                kesit_attr=lyrs["kesit"],
                isaret_attr=lyrs["isaret"],
                isaret_text_attr=lyrs["isaret_text"],
                gizli_attr=lyrs["gizli"],
                olcu_attr=lyrs["olcu"],
                etiket_attr=lyrs["etiket"],
                tarama_attr=lyrs["tarama"],
                eksen_attr=lyrs["eksen"],
                lang=lang,
            )
            os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)
            doc.saveas(target_path)
            return target_path

    outer, inners, holes = extract_plate_dxf_geometry(res.output_lines)
    if len(outer) < 3:
        raise ValueError(t("err.no_contour", lang))

    min_x, min_y, max_x, max_y = _lwpoly_bbox(outer)
    dx, dy = min_x, min_y

    bends: list[BendLine] = (res.bend_info or {}).get("bends") or []
    need_display = bool(s.dxf_include_display and bends)
    need_mark = bool(
        (bends and s.bend_line != "NONE")
        or res.mark_info
        or (s.bend_mark_angle and s.bend_line != "NONE" and (res.bend_info or {}).get("angle_marks"))
    )
    explode_cut = (s.dxf_geometry_mode != "LWPOLYLINE")

    doc = ezdxf.new("R2000", setup=need_display)
    lyrs = setup_dxf_layers(
        doc,
        s.dxf_mark_layer,
        s.dxf_cut_layer,
        minimal=not need_display,
        include_mark=need_mark,
    )

    msp = doc.modelspace()
    cut_attr = lyrs["cut"]
    mark_attr = lyrs["mark"]
    disp_attr = lyrs["disp"]
    disp_line_attr = lyrs["disp_line"]

    _emit_contour_dxf(
        msp,
        [(x - dx, y - dy, b) for x, y, b in outer],
        cut_attr,
        explode_to_lines=explode_cut,
        close=True,
    )
    for ik in inners:
        _emit_contour_dxf(
            msp,
            [(x - dx, y - dy, b) for x, y, b in ik],
            cut_attr,
            explode_to_lines=explode_cut,
            close=True,
        )
    for h in holes:
        if abs(h.ex) > 1e-6 or abs(h.ey) > 1e-6:
            _emit_contour_dxf(
                msp,
                _slot_to_lwpoly(h, dx, dy),
                cut_attr,
                explode_to_lines=explode_cut,
                close=True,
            )
        else:
            msp.add_circle(
                (round(h.x - dx, 4), round(h.y - dy, 4)),
                round(h.d / 2.0, 4),
                dxfattribs=cut_attr,
            )

    if bends and s.bend_line != "NONE":
        seen_segs: set[tuple[float, float, float, float]] = set()
        for b in bends:
            for (sx, sy), (ex, ey) in b.segments:
                p1x, p1y = round(sx - dx, 4), round(sy - dy, 4)
                p2x, p2y = round(ex - dx, 4), round(ey - dy, 4)
                if math.hypot(p2x - p1x, p2y - p1y) <= 1e-4:
                    continue
                key = (p1x, p1y, p2x, p2y) if (p1x, p1y) <= (p2x, p2y) else (p2x, p2y, p1x, p1y)
                if key not in seen_segs:
                    seen_segs.add(key)
                    msp.add_line((p1x, p1y), (p2x, p2y), dxfattribs=mark_attr)

    def _emit_mark_text_ent(mk_dict: dict) -> None:
        dxf_txt = mk_dict.get("dxf_text") or mk_dict["text"]
        mx, my = round(mk_dict["x"] - dx, 4), round(mk_dict["y"] - dy, 4)
        ang = float(mk_dict.get("angle", 0.0))
        mh = float(mk_dict["height"])
        if s.dxf_text_mode == "TEXT":
            t_ent = msp.add_text(dxf_txt, height=mh, dxfattribs={**mark_attr, "rotation": ang})
            t_ent.set_placement((mx, my))
        else:
            bounds = (0.0, 0.0, round(max_x - dx, 4), round(max_y - dy, 4))
            strokes = build_vector_text_strokes(dxf_txt, mx, my, mh, ang, bounds=bounds)
            for stroke in strokes:
                if len(stroke) == 2:
                    msp.add_line(stroke[0], stroke[1], dxfattribs=mark_attr)
                elif len(stroke) > 2:
                    if explode_cut:
                        for i_st in range(len(stroke) - 1):
                            msp.add_line(stroke[i_st], stroke[i_st + 1], dxfattribs=mark_attr)
                    else:
                        msp.add_lwpolyline(stroke, close=False, dxfattribs=mark_attr)

    if res.mark_info:
        _emit_mark_text_ent(res.mark_info)

    if s.bend_mark_angle and s.bend_line != "NONE":
        for am in (res.bend_info or {}).get("angle_marks") or []:
            _emit_mark_text_ent(am)

    if s.dxf_include_display and bends:
        pw, ph = max_x - dx, max_y - dy
        pcx, pcy = pw / 2.0, ph / 2.0
        dh = max(5.0, min(18.0, max(min(pw, ph) * 0.04, max(pw, ph) * 0.011)))
        sec = compute_bend_section_data(res, dim_mode=s.section_dim_mode)

        # 1. Açınım büküm çizgileri üzerinde bükme + abkant iç açısı notları (numaralar tabloyla aynı sırada)
        clear_pts = [
            (h.x + h.ex * f - dx, h.y + h.ey * f - dy, h.d / 2.0)
            for h in holes for f in ([0.0] if not (h.ex or h.ey) else [i / 12.0 for i in range(13)])
        ] + [(x - dx, y - dy, 0.0) for ik in inners for x, y in flatten(ik)]
        last_out: tuple[float, float] | None = None
        vert_lines = bool(sec and sec["axis"] == "X")
        for idx, b in enumerate(sorted(bends, key=lambda q: (q.x1 + q.x2) if vert_lines else (q.y1 + q.y2)), 1):
            bmx = (b.x1 + b.x2) / 2.0 - dx
            bmy = (b.y1 + b.y2) / 2.0 - dy
            ang = math.degrees(math.atan2(b.y2 - b.y1, b.x2 - b.x1))
            if ang > 90.0:
                ang -= 180.0
            elif ang <= -90.0:
                ang += 180.0
            rad_a = math.radians(ang)
            nx, ny = -math.sin(rad_a), math.cos(rad_a)
            if (pcx - bmx) * nx + (pcy - bmy) * ny < 0:
                nx, ny = -nx, -ny
            off = dh * 0.8 + 4.0
            b_val = format_angle_val(b.angle)
            i_val = format_angle_val(max(0.0, 180.0 - abs(b.angle)))
            dir_w = t("dxf.up" if b.angle >= 0 else "dxf.down", lang)
            pref = f"B{idx}: " if len(bends) > 1 else ""
            lbl = f"{pref}{dir_w} {b_val}° ({t('dxf.inner_cap', lang)} {i_val}°)"
            # Yazı çizginin yanında, deliğe binmeyen ilk yere; yer yoksa plakanın dışına yalnız büküm numarası
            line_len = math.hypot(b.x2 - b.x1, b.y2 - b.y1)
            half_w = len(lbl) * dh * 0.36
            spot = None
            if len(bends) <= MANY_BENDS and half_w * 2.0 < line_len:
                ux_b, uy_b = math.cos(rad_a), math.sin(rad_a)
                for side in (1.0, -1.0):
                    for step in (0.0, 0.12, -0.12, 0.24, -0.24, 0.36, -0.36):
                        along = step * line_len
                        if abs(along) + half_w > line_len / 2.0:
                            continue
                        cx_t = bmx + ux_b * along + side * nx * off
                        cy_t = bmy + uy_b * along + side * ny * off
                        if _text_spot_free(cx_t, cy_t, ux_b, uy_b, half_w, dh * 0.6, clear_pts, (pw, ph)):
                            spot = (cx_t, cy_t)
                            break
                    if spot:
                        break
            if spot:
                t_on = msp.add_text(lbl, height=round(dh, 2), dxfattribs={**disp_attr, "rotation": round(ang, 2)})
                t_on.set_placement((round(spot[0], 3), round(spot[1], 3)), align=TextEntityAlignment.MIDDLE_CENTER)
            else:
                # Düşey çizgide alt kenarın, yatay çizgide sağ kenarın dışı (ölçü zincirlerinin arasında)
                if abs(ny) < 0.707:
                    px_t, py_t = bmx, -dh * 0.9
                    if last_out is not None and px_t - last_out[0] < dh * 2.4 and last_out[1] > -dh * 2.0:
                        py_t = -dh * 3.3
                else:
                    px_t, py_t = -dh * 1.1, bmy
                    if last_out is not None and py_t - last_out[1] < dh * 1.2 and last_out[0] > -dh * 2.0:
                        px_t = -dh * 3.6
                last_out = (px_t, py_t)
                msp.add_text(f"B{idx}", height=round(dh * 0.8, 2), dxfattribs=disp_attr).set_placement(
                    (round(px_t, 3), round(py_t, 3)), align=TextEntityAlignment.MIDDLE_CENTER
                )

        # 2. Açınım kenar-büküm dayama ölçü zincirleri (tam mm, gereksiz çift sıra yok)
        if sec:
            p_ch = sec["primary_chain"]
            s_ch = sec["secondary_chain"]
            if sec["axis"] == "X":
                pts_top = [v - dx for v in ([p_ch["start"]] + p_ch["cuts"] + [p_ch["end"]])]
                for i in range(len(pts_top) - 1):
                    seg_v = pts_top[i + 1] - pts_top[i]
                    if seg_v > 0.5 and (len(bends) <= MANY_BENDS or seg_v > dh * 2.4):
                        _dxf_dim_linear(msp, (pts_top[i], ph), (pts_top[i + 1], ph), dh * 1.9, fmt_mm(seg_v), disp_attr, dh * 0.95)
                if s_ch:
                    _dxf_dim_linear(msp, (0.0, ph), (pw, ph), dh * 4.1, f"{t('dxf.total_width', lang)} {fmt_mm(pw)}", disp_attr, dh * 0.95)
                    pts_bot = [v - dx for v in ([s_ch["start"]] + s_ch["cuts"] + [s_ch["end"]])]
                    for i in range(len(pts_bot) - 1):
                        seg_v = pts_bot[i + 1] - pts_bot[i]
                        if seg_v > 0.5:
                            _dxf_dim_linear(msp, (pts_bot[i], 0.0), (pts_bot[i + 1], 0.0), -dh * 2.1, fmt_mm(seg_v), disp_attr, dh * 0.95)
                else:
                    _dxf_dim_linear(msp, (0.0, 0.0), (pw, 0.0), -dh * 2.1, f"{t('dxf.total_width', lang)} {fmt_mm(pw)}", disp_attr, dh * 0.95)
                _dxf_dim_linear(msp, (0.0, 0.0), (0.0, ph), dh * 2.2, f"{t('dxf.bend_length', lang)} {fmt_mm(ph)}", disp_attr, dh * 0.95)
            else:
                pts_r = [v - dy for v in ([p_ch["start"]] + p_ch["cuts"] + [p_ch["end"]])]
                for i in range(len(pts_r) - 1):
                    seg_v = pts_r[i + 1] - pts_r[i]
                    if seg_v > 0.5 and (len(bends) <= MANY_BENDS or seg_v > dh * 2.4):
                        _dxf_dim_linear(msp, (pw, pts_r[i]), (pw, pts_r[i + 1]), -dh * 1.9, fmt_mm(seg_v), disp_attr, dh * 0.95)
                if s_ch:
                    _dxf_dim_linear(msp, (pw, 0.0), (pw, ph), -dh * 4.1, f"{t('dxf.total', lang)} {fmt_mm(ph)}", disp_attr, dh * 0.95)
                    pts_l = [v - dy for v in ([s_ch["start"]] + s_ch["cuts"] + [s_ch["end"]])]
                    for i in range(len(pts_l) - 1):
                        seg_v = pts_l[i + 1] - pts_l[i]
                        if seg_v > 0.5:
                            _dxf_dim_linear(msp, (0.0, pts_l[i]), (0.0, pts_l[i + 1]), dh * 2.1, fmt_mm(seg_v), disp_attr, dh * 0.95)
                else:
                    _dxf_dim_linear(msp, (0.0, 0.0), (0.0, ph), dh * 2.1, f"{t('dxf.total', lang)} {fmt_mm(ph)}", disp_attr, dh * 0.95)
                _dxf_dim_linear(msp, (0.0, 0.0), (pw, 0.0), -dh * 2.1, f"{t('dxf.bend_length', lang)} {fmt_mm(pw)}", disp_attr, dh * 0.95)

            # 3. Sağ tarafta çerçeveli 1:1 KESİT A-A (Gerçek 1:1 mm Kıvrılmış Görünüm + Abkant Büküm Tablosu)
            sec_g = sec.get("section_1to1") or sec["section"]
            sw = max(float(sec_g["sec_w"]), 1e-3)
            sh = max(float(sec_g["sec_h"]), 1e-3)
            sub_h = max(4.5, min(14.0, max(sw, sh) * 0.032))
            row_h = max(sub_h * 2.15, 13.0)
            title_h = row_h * 0.62
            pad_x = max(sub_h * 22.5, 130.0)
            pad_y_top = max(sub_h * 6.8, 40.0)
            pad_y_bot = max(sub_h * 7.2, 42.0)
            tab_area_h = row_h * (len(sec["schedule"]) + 2.6)
            header_h = row_h * 2.5
            box_w = max(sw + 2.0 * pad_x, row_h * 28.0)
            draw_h = sh + pad_y_top + pad_y_bot
            box_h = tab_area_h + draw_h + header_h
            bx0 = pw + max(dh * 8.0, 90.0)
            by0 = max(0.0, (ph - box_h) / 2.0)

            # Çerçeve
            msp.add_lwpolyline(
                [(round(bx0, 3), round(by0, 3)), (round(bx0 + box_w, 3), round(by0, 3)),
                 (round(bx0 + box_w, 3), round(by0 + box_h, 3)), (round(bx0, 3), round(by0 + box_h, 3))],
                close=True,
                dxfattribs=disp_line_attr,
            )
            mode_lbl = t("dxf.inner_dim", lang) if sec.get("dim_mode") == "INNER" else t("dxf.outer_dim", lang)
            msp.add_text(
                f"{t('dxf.section_aa', lang)} (1:1 - {mode_lbl})",
                height=round(title_h, 2),
                dxfattribs=disp_attr,
            ).set_placement((round(bx0 + 12.0, 2), round(by0 + box_h - row_h * 0.9, 2)))
            poz_lbl = _clean_dxf_tr_text(res.piece or os.path.splitext(res.filename)[0])
            mat_lbl = _clean_dxf_tr_text(res.material_new or res.material_old)
            bd0_tag = f"  |  {t('dxf.bd_zero_note', lang)}" if sec.get("bd_zero") else ""
            msp.add_text(
                f"{t('dxf.pos', lang)}: {poz_lbl}  |  {mat_lbl}  t={fmt_thk(sec['t'])} mm  |  "
                f"{t('dxf.qty', lang)}: {res.qty or '1'}  |  {t('dxf.length', lang)}: {fmt_mm(sec['bend_len'])} mm{bd0_tag}",
                height=round(sub_h, 2),
                dxfattribs=disp_attr,
            ).set_placement((round(bx0 + 12.0, 2), round(by0 + box_h - row_h * 1.8, 2)))

            # Gerçek 1:1 yerleşim (ölçek faktörü = 1.0 — hiçbir geometri ölçeklenmez)
            sx_off = bx0 + (box_w - sw) / 2.0
            sy_off = by0 + tab_area_h + pad_y_bot

            def _sp(pt: tuple[float, float]) -> tuple[float, float]:
                return (round(sx_off + pt[0], 4), round(sy_off + pt[1], 4))

            _emit_section_profile_dxf(
                msp, sec_g, _sp,
                wall_attr=lyrs["kesit"],
                gizli_attr=lyrs["gizli"],
                center_attr=lyrs["eksen"],
                tarama_attr=lyrs["tarama"],
                thickness=sec["t"],
            )

            # Kol boyları — seçili dış/iç yüzey köşelerinden 1:1 CAD ölçü çizgisi
            for sg in sec_g["segments"]:
                if sec_g["many"] and sg["length"] < sub_h * 3.0:
                    continue
                sp1, sp2 = _sp(sg["dim_p1"]), _sp(sg["dim_p2"])
                _dxf_dim_linear(
                    msp, sp1, sp2,
                    sg["face_sign"] * sub_h * 1.9,
                    fmt_mm(sg["length"]),
                    disp_attr,
                    sub_h * 0.85,
                )

            for crn in sec_g["corners"]:
                cx_c, cy_c = _sp(crn["pt"])
                ox_c, oy_c = crn["out_dir"]
                tag = f"B{crn['index']}:" if len(sec_g["corners"]) > 1 else ""
                dw = t("dxf.up_short" if crn["dir_up"] else "dxf.down_short", lang)
                c_lbl = f"{tag}{dw} {format_angle_val(crn['bend_angle'])}° ({t('dxf.inner_cap', lang)} {format_angle_val(crn['inner_angle'])}°)"
                if sec_g["many"]:
                    c_lbl = f"B{crn['index']}"
                msp.add_line((cx_c, cy_c), (round(cx_c + ox_c * sub_h * 3.0, 3), round(cy_c + oy_c * sub_h * 3.0, 3)), dxfattribs=disp_line_attr)
                if ox_c <= -0.15:
                    c_align = TextEntityAlignment.MIDDLE_RIGHT
                elif ox_c >= 0.15:
                    c_align = TextEntityAlignment.MIDDLE_LEFT
                else:
                    c_align = TextEntityAlignment.MIDDLE_CENTER
                msp.add_text(c_lbl, height=round(sub_h * 0.80, 2), dxfattribs=disp_attr).set_placement(
                    (round(cx_c + ox_c * sub_h * 3.3, 3), round(cy_c + oy_c * sub_h * 3.3, 3)), align=c_align
                )

            # Alt kısımda tablo çizgisi ve satırları
            msp.add_line((bx0, round(by0 + tab_area_h, 2)), (bx0 + box_w, round(by0 + tab_area_h, 2)), dxfattribs=disp_line_attr)
            ty_cur = by0 + tab_area_h - row_h * 0.85
            msp.add_text(
                t("dxf.schedule", lang, edge=t(f"part.edge_{sec['primary_chain']['edge_key']}", lang)),
                height=round(sub_h * 0.95, 2),
                dxfattribs=disp_attr,
            ).set_placement((round(bx0 + 12.0, 2), round(ty_cur, 2)))
            ty_cur -= row_h
            for row in sec["schedule"]:
                dw_full = t("dxf.up" if row["dir_up"] else "dxf.down", lang)
                alt_txt = t("dxf.schedule_other", lang, a=fmt_mm(row["alt_from_start"]), b=fmt_mm(row["alt_from_end"])) if row["alt_from_start"] is not None else ""
                r_txt = t(
                    "dxf.schedule_row",
                    lang,
                    i=row["index"],
                    a=fmt_mm(row["from_start"]),
                    b=fmt_mm(row["from_end"]),
                    dir=dw_full,
                    ang=format_angle_val(row["bend_angle"]),
                    inner=format_angle_val(row["inner_angle"]),
                ) + alt_txt
                msp.add_text(r_txt, height=round(sub_h * 0.88, 2), dxfattribs=disp_attr).set_placement(
                    (round(bx0 + 12.0, 2), round(ty_cur, 2))
                )
                ty_cur -= row_h

    os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)
    doc.saveas(target_path)
    return target_path
