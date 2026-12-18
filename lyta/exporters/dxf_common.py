"""
Lyta Exporters — Ortak DXF (R2000) geometri, kesit, 3 görünüş ve dosya/klasör adlandırma yardımcıları.
"""
from __future__ import annotations

import math
import os

from ezdxf.enums import TextEntityAlignment
from ezdxf.math import bulge_to_arc

from lyta.core.config import Settings
from lyta.core.dstv import (
    _extract_dstv_blocks,
    parse_contours_with_bulge,
    parse_data_line,
)
from lyta.core.marking import build_dashed_segments
from lyta.core.models import Hole, KIND_BENT, PartResult
from lyta.core.utils import (
    _clean_dxf_tr_text,
    _safe_filename_part,
    fmt_mm,
    fmt_thk,
    format_angle_val,
)

def _dstv_points_to_lwpoly(pts_r: list[tuple[float, float, float]]) -> list[tuple[float, float, float]]:
    """DSTV kontur noktalarını (x, y, radyüs) kapalı LWPOLYLINE (x, y, bulge) listesine çevirir."""
    cleaned: list[tuple[float, float, float]] = []
    for x, y, r in pts_r:
        if cleaned and math.hypot(x - cleaned[-1][0], y - cleaned[-1][1]) < 1e-4:
            if abs(r) > 1e-6:
                cleaned[-1] = (cleaned[-1][0], cleaned[-1][1], r)
            continue
        cleaned.append((x, y, r))
    if len(cleaned) >= 3 and math.hypot(cleaned[-1][0] - cleaned[0][0], cleaned[-1][1] - cleaned[0][1]) < 0.01:
        cleaned.pop()
    if len(cleaned) < 2:
        return []

    n = len(cleaned)
    out: list[tuple[float, float, float]] = []
    for i in range(n):
        x0, y0, r0 = cleaned[i]
        x1, y1, _ = cleaned[(i + 1) % n]
        bulge = 0.0
        if abs(r0) > 1e-6:
            chord = math.hypot(x1 - x0, y1 - y0)
            if chord > 1e-6 and abs(r0) >= chord / 2.0 - 1e-3:
                rad = max(abs(r0), chord / 2.0)
                half_angle = math.asin(min(1.0, chord / (2.0 * rad)))
                bulge = math.copysign(math.tan(half_angle / 2.0), r0)
        out.append((round(x0, 4), round(y0, 4), bulge))
    return out


def _lwpoly_bbox(verts: list[tuple[float, float, float]]) -> tuple[float, float, float, float]:
    """Bulge yaylarını da hesaba katarak kapalı LWPOLYLINE sınır kutusunu döner."""
    xs = [v[0] for v in verts]
    ys = [v[1] for v in verts]
    n = len(verts)
    for i in range(n):
        x0, y0, b = verts[i]
        if abs(b) < 1e-9:
            continue
        x1, y1, _ = verts[(i + 1) % n]
        try:
            center, start_ang, end_ang, radius = bulge_to_arc((x0, y0), (x1, y1), b)
            sweep = (end_ang - start_ang) % (2.0 * math.pi)
            if sweep < 1e-9:
                sweep = 2.0 * math.pi
            for k in range(1, 16):
                ang = start_ang + sweep * (k / 16.0)
                xs.append(center[0] + radius * math.cos(ang))
                ys.append(center[1] + radius * math.sin(ang))
        except Exception:
            pass
    return min(xs), min(ys), max(xs), max(ys)


def _slot_to_lwpoly(h: Hole, dx: float, dy: float) -> list[tuple[float, float, float]]:
    """Oval (slot) deliği kapalı stadyum LWPOLYLINE köşe listesine çevirir."""
    c1x, c1y = h.x - dx, h.y - dy
    c2x, c2y = h.x + h.ex - dx, h.y + h.ey - dy
    r = h.d / 2.0
    length = math.hypot(h.ex, h.ey)
    ux, uy = h.ex / length, h.ey / length
    nx, ny = -uy, ux
    return [
        (round(c1x - nx * r, 4), round(c1y - ny * r, 4), 0.0),
        (round(c2x - nx * r, 4), round(c2y - ny * r, 4), 1.0),
        (round(c2x + nx * r, 4), round(c2y + ny * r, 4), 0.0),
        (round(c1x + nx * r, 4), round(c1y + ny * r, 4), 1.0),
    ]

def extract_plate_dxf_geometry(
    lines: list[str],
) -> tuple[list[tuple[float, float, float]], list[list[tuple[float, float, float]]], list[Hole]]:
    """DXF ihracı için dış kontur (bulge'lu), iç konturlar ve tekrarları ayıklanmış delikleri döner."""
    outer: list[tuple[float, float, float]] = []
    inner: list[list[tuple[float, float, float]]] = []
    holes: list[Hole] = []
    seen_holes: set[tuple[float, float, float, float, float]] = set()
    for tag, bl in _extract_dstv_blocks(lines):
        if tag == "AK":
            pts_r = parse_contours_with_bulge(bl).get("v")
            if pts_r and not outer:
                outer = _dstv_points_to_lwpoly(pts_r)
        elif tag == "IK":
            pts_r = parse_contours_with_bulge(bl).get("v")
            if pts_r:
                poly = _dstv_points_to_lwpoly(pts_r)
                if len(poly) >= 3:
                    inner.append(poly)
        elif tag == "BO":
            for l in bl:
                face, toks = parse_data_line(l)
                if face not in (None, "v") or len(toks) < 3:
                    continue
                d = toks[2][0]
                if d <= 0:
                    continue
                ex = ey = 0.0
                if len(toks) >= 7 and toks[3][1] == "l":
                    ex, ey = toks[4][0], toks[5][0]
                hl = Hole(toks[0][0], toks[1][0], d, ex, ey)
                key = (round(hl.x, 3), round(hl.y, 3), round(hl.d, 3), round(hl.ex, 3), round(hl.ey, 3))
                if key not in seen_holes:
                    seen_holes.add(key)
                    holes.append(hl)
    return outer, inner, holes

def dxf_thickness_folder(thickness: float) -> str:
    """Kalınlık değerine göre DXF alt klasör adını döner (örn. '8mm', '12.5mm')."""
    if thickness and thickness > 0:
        return f"{fmt_thk(thickness)}mm"
    return "Diger"


def dxf_category_folder(res: PartResult) -> str:
    """Parçanın DXF kategori klasörünü döner: bükümlüler ayrı 'Bukumlu', düz saclar '8mm'/'10mm'."""
    if res.kind == KIND_BENT:
        return "Bukumlu"
    return dxf_thickness_folder(res.thickness)


def build_dxf_filename(
    res: PartResult, s: Settings, used_names: set[str] | None = None, folder_key: str = ""
) -> str:
    """DXF çıktı dosya adını oluşturur ve çakışma varsa numaralandırır."""
    poz = _safe_filename_part(res.piece) or _safe_filename_part(os.path.splitext(res.filename)[0]) or "PARCA"
    if s.dxf_name_mode == "SIMPLE":
        stem = poz
    else:
        thk = fmt_thk(res.thickness) if res.thickness > 0 else "0"
        qty = _safe_filename_part(res.qty or "1") or "1"
        if s.dxf_name_include_material:
            mat = _safe_filename_part(res.material_new or res.material_old or "MS") or "MS"
            stem = f"{poz}_{mat}_{thk}mm_x{qty}"
        else:
            stem = f"{poz}_{thk}mm_x{qty}"
    if used_names is not None:
        base_stem = stem
        fk = folder_key.lower()
        n = 2
        while (f"{fk}/{stem.lower()}" if fk else stem.lower()) in used_names:
            stem = f"{base_stem}_{n}"
            n += 1
        used_names.add(f"{fk}/{stem.lower()}" if fk else stem.lower())
    return f"{stem}.dxf"

def _emit_section_profile_dxf(
    msp,
    sec_g: dict,
    sp_fn,
    *,
    wall_attr: dict,
    gizli_attr: dict,
    center_attr: dict,
) -> None:
    """Kesit profilini çizer; A-A düzleminin kestiği deliklerde duvarı fiziksel olarak kesip açar, diğerlerini kesikli gösterir."""
    sec_holes: list[dict] = sec_g.get("sec_holes") or []
    cut_by_seg: dict[int, list[tuple[float, float]]] = {}
    for sh in sec_holes:
        if sh["is_cut"]:
            cut_by_seg.setdefault(sh["seg"], []).append((sh["s_lo"], sh["s_hi"]))

    if not cut_by_seg or "top_s" not in sec_g or "bot_s" not in sec_g:
        msp.add_lwpolyline([sp_fn(pt) for pt in sec_g["thick_poly"]], close=True, dxfattribs=wall_attr)
    else:
        nodes = sec_g["nodes"]
        top_s = sec_g["top_s"]
        bot_s = sec_g["bot_s"]
        m_seg = len(nodes) - 1
        # Başlangıç ve bitiş uç kapakları
        msp.add_line(sp_fn(bot_s[0]), sp_fn(top_s[0]), dxfattribs=wall_attr)
        msp.add_line(sp_fn(top_s[-1]), sp_fn(bot_s[-1]), dxfattribs=wall_attr)

        for k in range(m_seg):
            ax, ay = nodes[k]
            bx, by = nodes[k + 1]
            L_k = max(math.hypot(bx - ax, by - ay), 1e-6)
            ux, uy = (bx - ax) / L_k, (by - ay) / L_k
            raw_cuts = sorted(cut_by_seg.get(k, []))
            if not raw_cuts:
                msp.add_line(sp_fn(top_s[k]), sp_fn(top_s[k + 1]), dxfattribs=wall_attr)
                msp.add_line(sp_fn(bot_s[k]), sp_fn(bot_s[k + 1]), dxfattribs=wall_attr)
                continue
            # Üst ve alt kenar çizgilerini kesilen delik aralıklarında böl
            merged_iv: list[tuple[float, float]] = []
            for lo, hi in raw_cuts:
                if merged_iv and lo <= merged_iv[-1][1] + 0.5:
                    merged_iv[-1] = (merged_iv[-1][0], max(merged_iv[-1][1], hi))
                else:
                    merged_iv.append((lo, hi))

            for face_pts in (top_s, bot_s):
                p0x, p0y = face_pts[k]
                p1x, p1y = face_pts[k + 1]
                t0 = (p0x - ax) * ux + (p0y - ay) * uy
                t1 = (p1x - ax) * ux + (p1y - ay) * uy
                # Face segmentini t0..t1 ekseninde kes
                cur = t0
                for lo, hi in merged_iv:
                    c_lo = max(cur, min(t1, lo))
                    c_hi = max(c_lo, min(t1, hi))
                    if c_lo > cur + 0.2:
                        f0 = (cur - t0) / max(t1 - t0, 1e-6)
                        f1 = (c_lo - t0) / max(t1 - t0, 1e-6)
                        msp.add_line(
                            sp_fn((p0x + f0 * (p1x - p0x), p0y + f0 * (p1y - p0y))),
                            sp_fn((p0x + f1 * (p1x - p0x), p0y + f1 * (p1y - p0y))),
                            dxfattribs=wall_attr,
                        )
                    cur = max(cur, c_hi)
                if t1 > cur + 0.2:
                    f0 = (cur - t0) / max(t1 - t0, 1e-6)
                    msp.add_line(
                        sp_fn((p0x + f0 * (p1x - p0x), p0y + f0 * (p1y - p0y))),
                        sp_fn((p1x, p1y)),
                        dxfattribs=wall_attr,
                    )

    # Kesit duvarı delik yan kenarları ve eksen çizgileri
    for sh in sec_holes:
        w_attr = wall_attr if sh["is_cut"] else gizli_attr
        msp.add_line(sp_fn(sh["lo_bot"]), sp_fn(sh["lo_top"]), dxfattribs=w_attr)
        msp.add_line(sp_fn(sh["hi_bot"]), sp_fn(sh["hi_top"]), dxfattribs=w_attr)
        msp.add_line(sp_fn(sh["cl_bot"]), sp_fn(sh["cl_top"]), dxfattribs=center_attr)


def _dxf_dim_linear(
    msp,
    p1: tuple[float, float],
    p2: tuple[float, float],
    offset: float,
    text: str,
    attr: dict,
    text_h: float,
    text_rot_override: float | None = None,
) -> None:
    """DISPLAY katmanına basit CAD ölçü çizgisi (uzatma çizgisi + ok/tik + metin) çizer."""
    x1, y1 = p1
    x2, y2 = p2
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy)
    if length < 1e-4:
        return
    ux, uy = dx / length, dy / length
    nx, ny = -uy, ux  # offset pozitifse sola / yukarıya çıkar
    if abs(offset) > 1e-4:
        sign = 1.0 if offset >= 0 else -1.0
    else:
        sign = 1.0

    d1x, d1y = x1 + nx * offset, y1 + ny * offset
    d2x, d2y = x2 + nx * offset, y2 + ny * offset
    ext_over = sign * text_h * 0.45
    l_attr = {k: v for k, v in attr.items() if k != "style"}

    msp.add_line((round(x1, 3), round(y1, 3)), (round(d1x + nx * ext_over, 3), round(d1y + ny * ext_over, 3)), dxfattribs=l_attr)
    msp.add_line((round(x2, 3), round(y2, 3)), (round(d2x + nx * ext_over, 3), round(d2y + ny * ext_over, 3)), dxfattribs=l_attr)
    msp.add_line((round(d1x, 3), round(d1y, 3)), (round(d2x, 3), round(d2y, 3)), dxfattribs=l_attr)

    # Uç eğik mimari tikler
    tk = text_h * 0.35
    tx, ty = (ux + nx) * tk, (uy + ny) * tk
    for px, py in ((d1x, d1y), (d2x, d2y)):
        msp.add_line((round(px - tx, 3), round(py - ty, 3)), (round(px + tx, 3), round(py + ty, 3)), dxfattribs=l_attr)

    ang = math.degrees(math.atan2(dy, dx))
    if ang > 90.0:
        ang -= 180.0
    elif ang <= -90.0:
        ang += 180.0
    if text_rot_override is not None:
        ang = text_rot_override

    mx, my = (d1x + d2x) / 2.0, (d1y + d2y) / 2.0
    t_gap = text_h * 0.72
    tx_pos = mx + nx * sign * t_gap
    ty_pos = my + ny * sign * t_gap
    t_ent = msp.add_text(text, height=round(text_h, 2), dxfattribs={**attr, "rotation": round(ang, 2)})
    t_ent.set_placement((round(tx_pos, 3), round(ty_pos, 3)), align=TextEntityAlignment.MIDDLE_CENTER)

def _emit_bent_3views_to_msp(
    msp,
    v3: dict,
    ox: float,
    oy: float,
    *,
    kesit_attr: dict,
    isaret_attr: dict,
    isaret_text_attr: dict,
    gizli_attr: dict,
    olcu_attr: dict,
    etiket_attr: dict,
) -> None:
    """Bükümlü parçanın 1:1 3 ortografik görünüşünü (Üst, Ön, Kesit A-A), gerçek et kalınlığı, delikler ve A-A kesit işaretleriyle çizer."""
    L_b = v3["bend_len"]
    sec_w = v3["sec_w"]
    sec_h = v3["sec_h"]
    sec1 = v3["sec1"]
    th = v3["th"]
    sec_th = v3["sec_th"]

    front_x0 = ox + v3["left_m"]
    front_y0 = oy + v3["bot_m"]
    top_x0 = front_x0
    top_y0 = front_y0 + sec_h + v3["v_gap"]

    def _emit_proj_holes(hlist: list[dict], bx: float, by: float) -> None:
        for h in hlist:
            cx_h = bx + h["x"] + h["ex"] / 2.0
            cy_h = by + h["y"] + h["ey"] / 2.0
            r_ext = h["d"] / 2.0 + 3.0
            if abs(h["ex"]) > 1e-3 or abs(h["ey"]) > 1e-3:
                hl_obj = Hole(h["x"], h["y"], h["d"], h["ex"], h["ey"])
                msp.add_lwpolyline(
                    [(x, y, 0.0, 0.0, b) for x, y, b in _slot_to_lwpoly(hl_obj, -bx, -by)],
                    format="xyseb",
                    close=True,
                    dxfattribs=kesit_attr,
                )
            else:
                msp.add_circle(
                    (round(bx + h["x"], 4), round(by + h["y"], 4)),
                    round(h["d"] / 2.0, 4),
                    dxfattribs=kesit_attr,
                )
            # Delik artı eksen çizgisi
            msp.add_line((round(cx_h - abs(h["ex"]) / 2.0 - r_ext, 3), round(cy_h, 3)),
                         (round(cx_h + abs(h["ex"]) / 2.0 + r_ext, 3), round(cy_h, 3)), dxfattribs=isaret_attr)
            msp.add_line((round(cx_h, 3), round(cy_h - abs(h["ey"]) / 2.0 - r_ext, 3)),
                         (round(cx_h, 3), round(cy_h + abs(h["ey"]) / 2.0 + r_ext, 3)), dxfattribs=isaret_attr)

    def _emit_wall_holes(wlist: list[dict], bx: float, by: float) -> None:
        """Sac et kalınlığı içinden geçen delikleri kesikli duvar çizgisi + eksen çizgisiyle gösterir."""
        seen: set[tuple[float, float, float, float]] = set()
        for wh in wlist:
            key = (round(wh["z_lo"], 1), round(wh["z_hi"], 1), round(wh["w_lo"], 1), round(wh["w_hi"], 1))
            if key in seen:
                continue
            seen.add(key)
            y_lo, y_hi = by + wh["w_lo"], by + wh["w_hi"]
            for zx in (bx + wh["z_lo"], bx + wh["z_hi"]):
                msp.add_line((round(zx, 3), round(y_lo, 3)), (round(zx, 3), round(y_hi, 3)), dxfattribs=gizli_attr)
            ext_cl = max((y_hi - y_lo) * 0.35, 2.5)
            zm = bx + wh["z_mid"]
            msp.add_line((round(zm, 3), round(y_lo - ext_cl, 3)), (round(zm, 3), round(y_hi + ext_cl, 3)), dxfattribs=isaret_attr)

    # 1. ÖN GÖRÜNÜŞ (Sol Alt: L_b x sec_h)
    msp.add_lwpolyline(
        [(round(front_x0 + px, 4), round(front_y0 + py, 4)) for px, py in v3["front_outline"]],
        close=True,
        dxfattribs=kesit_attr,
    )
    for fv in v3["front_vis_v"]:
        msp.add_line(
            (round(front_x0, 4), round(front_y0 + fv, 4)),
            (round(front_x0 + L_b, 4), round(front_y0 + fv, 4)),
            dxfattribs=kesit_attr,
        )
    for fv in v3["front_hid_v"]:
        for s0, s1 in build_dashed_segments(0.0, L_b, max(th * 1.2, 10.0), max(th * 0.6, 5.0), margin=0.0):
            msp.add_line(
                (round(front_x0 + s0, 4), round(front_y0 + fv, 4)),
                (round(front_x0 + s1, 4), round(front_y0 + fv, 4)),
                dxfattribs=gizli_attr,
            )
    _emit_proj_holes(v3["front_holes"], front_x0, front_y0)
    _emit_wall_holes(v3["front_wall_holes"], front_x0, front_y0)

    msp.add_text("ÖN GÖRÜNÜŞ (1:1)", height=round(th * 0.95, 2), dxfattribs=etiket_attr).set_placement(
        (round(front_x0, 3), round(front_y0 + sec_h + th * 1.35, 3)), align=TextEntityAlignment.MIDDLE_LEFT
    )
    _dxf_dim_linear(
        msp, (front_x0, front_y0), (front_x0 + L_b, front_y0),
        -th * 2.1, f"BOY {fmt_mm(L_b)}", olcu_attr, th * 0.92,
    )
    _dxf_dim_linear(
        msp, (front_x0, front_y0), (front_x0, front_y0 + sec_h),
        th * 2.1, fmt_mm(sec_h), olcu_attr, th * 0.92,
    )

    # 2. ÜST GÖRÜNÜŞ (Sol Üst: L_b x sec_w) + A-A KESİT İŞARETLERİ
    msp.add_lwpolyline(
        [(round(top_x0 + px, 4), round(top_y0 + py, 4)) for px, py in v3["top_outline"]],
        close=True,
        dxfattribs=kesit_attr,
    )
    for tu in v3["top_vis_u"]:
        msp.add_line(
            (round(top_x0, 4), round(top_y0 + tu, 4)),
            (round(top_x0 + L_b, 4), round(top_y0 + tu, 4)),
            dxfattribs=kesit_attr,
        )
    for tu in v3["top_hid_u"]:
        for s0, s1 in build_dashed_segments(0.0, L_b, max(th * 1.2, 10.0), max(th * 0.6, 5.0), margin=0.0):
            msp.add_line(
                (round(top_x0 + s0, 4), round(top_y0 + tu, 4)),
                (round(top_x0 + s1, 4), round(top_y0 + tu, 4)),
                dxfattribs=gizli_attr,
            )
    _emit_proj_holes(v3["top_holes"], top_x0, top_y0)
    _emit_wall_holes(v3["top_wall_holes"], top_x0, top_y0)

    ext = max(th * 2.0, 18.0)
    h_sum = v3.get("hole_summary", "")
    top_title = f"ÜST GÖRÜNÜŞ (1:1)  -  {h_sum}" if h_sum else "ÜST GÖRÜNÜŞ (1:1)"
    msp.add_text(top_title, height=round(th * 0.95, 2), dxfattribs=etiket_attr).set_placement(
        (round(top_x0, 3), round(top_y0 + sec_w + ext + th * 2.1, 3)), align=TextEntityAlignment.MIDDLE_LEFT
    )
    _dxf_dim_linear(
        msp, (top_x0, top_y0), (top_x0, top_y0 + sec_w),
        th * 2.1, fmt_mm(sec_w), olcu_attr, th * 0.92,
    )

    # A-A Kesit kesme çizgisi ve okları (KESIT_ISARET katmanı — delik varsa tam delik merkezinden geçer!)
    cut_x = top_x0 + max(10.0, min(L_b - 10.0, float(v3["cut_z"])))
    cut_y_bot = top_y0 - ext
    cut_y_top = top_y0 + sec_w + ext
    for s0, s1 in build_dashed_segments(cut_y_bot, cut_y_top, max(th * 1.5, 14.0), max(th * 0.65, 6.0), margin=0.0):
        msp.add_line((round(cut_x, 3), round(s0, 3)), (round(cut_x, 3), round(s1, 3)), dxfattribs=isaret_attr)

    tail_len = max(th * 2.4, 22.0)
    arr_l = max(th * 0.95, 8.0)
    arr_w = max(th * 0.45, 4.0)
    for cy_end in (cut_y_top, cut_y_bot):
        tip_x = cut_x + tail_len
        msp.add_line((round(cut_x, 3), round(cy_end, 3)), (round(tip_x, 3), round(cy_end, 3)), dxfattribs=isaret_attr)
        msp.add_lwpolyline(
            [
                (round(tip_x, 3), round(cy_end, 3)),
                (round(tip_x - arr_l, 3), round(cy_end + arr_w, 3)),
                (round(tip_x - arr_l, 3), round(cy_end - arr_w, 3)),
            ],
            close=True,
            dxfattribs=isaret_attr,
        )
        t_a = msp.add_text("A", height=round(th * 1.35, 2), dxfattribs=isaret_text_attr)
        t_a.set_placement(
            (round(tip_x + th * 0.9, 3), round(cy_end, 3)),
            align=TextEntityAlignment.MIDDLE_LEFT,
        )

    # 3. KESİT A-A (Sağ Taraf: 1:1 gerçek kıvrılmış profil + fiziksel delik kesitleri!)
    sec_x0 = front_x0 + L_b + v3["h_gap"]
    sec_y0 = max(oy + sec_th * 5.0, front_y0 + ((top_y0 + sec_w - front_y0) - sec_h) / 2.0)

    def _sp3(pt: tuple[float, float]) -> tuple[float, float]:
        return (round(sec_x0 + pt[0], 4), round(sec_y0 + pt[1], 4))

    dim_lbl = "İÇ ÖLÇÜ" if v3["dim_mode"] == "INNER" else "DIŞ ÖLÇÜ"
    msp.add_text(
        f"KESİT A-A (1:1 - {dim_lbl} - t={fmt_thk(v3['t'])} mm)",
        height=round(sec_th * 0.98, 2),
        dxfattribs=etiket_attr,
    ).set_placement(
        (round(sec_x0 + sec_w / 2.0, 3), round(sec_y0 + sec_h + max(sec_th * 4.5, 26.0), 3)),
        align=TextEntityAlignment.MIDDLE_CENTER,
    )
    _emit_section_profile_dxf(
        msp, sec1, _sp3,
        wall_attr=kesit_attr,
        gizli_attr=gizli_attr,
        center_attr=isaret_attr,
    )

    for sg in sec1["segments"]:
        sp1, sp2 = _sp3(sg["dim_p1"]), _sp3(sg["dim_p2"])
        _dxf_dim_linear(
            msp, sp1, sp2,
            sg["face_sign"] * sec_th * 1.9,
            fmt_mm(sg["length"]),
            olcu_attr,
            sec_th * 0.85,
        )

    for crn in sec1["corners"]:
        cx_c, cy_c = _sp3(crn["pt"])
        ox_c, oy_c = crn["out_dir"]
        tag = f"B{crn['index']}:" if len(sec1["corners"]) > 1 else ""
        c_lbl = f"{tag}{format_angle_val(crn['bend_angle'])}° (İÇ {format_angle_val(crn['inner_angle'])}°)"
        msp.add_line(
            (cx_c, cy_c),
            (round(cx_c + ox_c * sec_th * 2.8, 3), round(cy_c + oy_c * sec_th * 2.8, 3)),
            dxfattribs=kesit_attr,
        )
        if ox_c <= -0.15:
            c_align = TextEntityAlignment.MIDDLE_RIGHT
        elif ox_c >= 0.15:
            c_align = TextEntityAlignment.MIDDLE_LEFT
        else:
            c_align = TextEntityAlignment.MIDDLE_CENTER
        msp.add_text(c_lbl, height=round(sec_th * 0.82, 2), dxfattribs=etiket_attr).set_placement(
            (round(cx_c + ox_c * sec_th * 3.1, 3), round(cy_c + oy_c * sec_th * 3.1, 3)),
            align=c_align,
        )
