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
from lyta.core.section import compute_section_solid_quads
from lyta.core.standards import PROJ_FIRST_ANGLE
from lyta.core.utils import (
    _clean_dxf_tr_text,
    _safe_filename_part,
    fmt_mm,
    fmt_thk,
    format_angle_val,
)
from lyta.i18n import t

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

def dxf_thickness_folder(thickness: float, lang: str | None = None) -> str:
    """Kalınlık değerine göre DXF alt klasör adını döner (örn. '8mm', '12.5mm')."""
    if thickness and thickness > 0:
        return f"{fmt_thk(thickness)}mm"
    return t("out.folder_other", lang)


def dxf_category_folder(res: PartResult, lang: str | None = None) -> str:
    """Parçanın DXF kategori klasörünü döner: bükümlüler ayrı 'Bukumlu', düz saclar '8mm'/'10mm'."""
    if res.kind == KIND_BENT:
        return t("out.folder_bent", lang)
    return dxf_thickness_folder(res.thickness, lang)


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

def _emit_contour_dxf(
    msp,
    verts: list[tuple[float, float, float]],
    dxfattribs: dict,
    *,
    explode_to_lines: bool = True,
    close: bool = True,
) -> None:
    """Kapalı/açık (x, y, bulge) konturunu evrensel LINE+ARC veya LWPOLYLINE olarak DXF'e yazar."""
    if len(verts) < 2:
        return
    if not explode_to_lines:
        msp.add_lwpolyline(
            [(round(x, 4), round(y, 4), 0.0, 0.0, b) for x, y, b in verts],
            format="xyseb",
            close=close,
            dxfattribs=dxfattribs,
        )
        return

    n = len(verts)
    edge_count = n if close else n - 1
    for i in range(edge_count):
        x0, y0, b = verts[i]
        x1, y1, _ = verts[(i + 1) % n]
        if math.hypot(x1 - x0, y1 - y0) < 1e-5:
            continue
        if abs(b) < 1e-9:
            msp.add_line((round(x0, 4), round(y0, 4)), (round(x1, 4), round(y1, 4)), dxfattribs=dxfattribs)
        else:
            try:
                center, start_ang, end_ang, radius = bulge_to_arc((x0, y0), (x1, y1), b)
                if radius > 1e-5:
                    msp.add_arc(
                        (round(center.x, 4), round(center.y, 4)),
                        round(radius, 4),
                        round(math.degrees(start_ang) % 360.0, 4),
                        round(math.degrees(end_ang) % 360.0, 4),
                        dxfattribs=dxfattribs,
                    )
                else:
                    msp.add_line((round(x0, 4), round(y0, 4)), (round(x1, 4), round(y1, 4)), dxfattribs=dxfattribs)
            except Exception:
                msp.add_line((round(x0, 4), round(y0, 4)), (round(x1, 4), round(y1, 4)), dxfattribs=dxfattribs)


def setup_dxf_layers(
    doc,
    mark_layer: str = "MARK",
    cut_layer: str = "0",
    *,
    minimal: bool = False,
    include_mark: bool = True,
) -> dict[str, dict]:
    """R2000 DXF için katmanları, çizgi tiplerini ve çizgi kalınlıklarını kurar.

    `minimal=True` iken (düz sac / display kapalı kesim DXF'i) yalnızca kesim
    (ve gerekirse markalama) katmanı oluşturulur; boş teknik resim katmanları eklenmez.
    """
    doc.header["$INSUNITS"] = 4       # Milimetre
    doc.header["$MEASUREMENT"] = 1    # Metrik
    if not minimal and "LYTA_ARIAL" not in doc.styles:
        doc.styles.add("LYTA_ARIAL", font="arial.ttf")

    c_lyr = cut_layer if cut_layer in ("0", "CUT") else "0"
    m_lyr = mark_layer if mark_layer in ("MARK", "SCRIBE", "2") else "MARK"

    if c_lyr == "0":
        cut_spec = ("0", 7, "CONTINUOUS", 35)
        cut_attr = {"layer": "0"}
    else:
        cut_spec = ("CUT", 1, "CONTINUOUS", 35)
        cut_attr = {"layer": "CUT", "color": 1, "linetype": "CONTINUOUS"}

    if minimal:
        specs = [cut_spec]
        if include_mark:
            specs.append((m_lyr, 2, "CONTINUOUS", 25))
    else:
        specs = [
            cut_spec,
            (m_lyr, 2, "CONTINUOUS", 25),
            ("DISPLAY", 7, "CONTINUOUS", 25),
            ("OLCU", 3, "CONTINUOUS", 18),
            ("ETIKET", 4, "CONTINUOUS", 18),
            ("CERCEVE", 5, "CONTINUOUS", 30),
            ("KESIT", 6, "CONTINUOUS", 35),
            ("BASLIK", 7, "CONTINUOUS", 25),
            ("PARCA_CERCEVE", 8, "CONTINUOUS", 18),
            ("TARAMA", 8, "CONTINUOUS", 13),
            ("GIZLI", 9, "DASHED", 18),
            ("EKSEN", 30, "CENTER", 18),
            ("KESIT_ISARET", 30, "PHANTOM", 35),
        ]

    for lname, lcol, ltype, lw in specs:
        lt_use = ltype if ltype in doc.linetypes else "CONTINUOUS"
        if lname in doc.layers:
            lyr = doc.layers.get(lname)
            if lname != "0":
                lyr.color = lcol
                lyr.dxf.linetype = lt_use
                lyr.dxf.lineweight = lw
        else:
            lyr = doc.layers.add(lname, color=lcol, linetype=lt_use)
            lyr.dxf.lineweight = lw

    return {
        "cut": cut_attr,
        "mark": {"layer": m_lyr, "color": 2, "linetype": "CONTINUOUS"},
        "disp": {"layer": "DISPLAY", "color": 7, "linetype": "CONTINUOUS", "style": "LYTA_ARIAL"},
        "disp_line": {"layer": "DISPLAY", "color": 7, "linetype": "CONTINUOUS"},
        "olcu": {"layer": "OLCU", "color": 3, "linetype": "CONTINUOUS", "style": "LYTA_ARIAL"},
        "etiket": {"layer": "ETIKET", "color": 4, "linetype": "CONTINUOUS", "style": "LYTA_ARIAL"},
        "cerceve": {"layer": "CERCEVE", "color": 5, "linetype": "CONTINUOUS"},
        "kesit": {"layer": "KESIT", "color": 6, "linetype": "CONTINUOUS"},
        "baslik": {"layer": "BASLIK", "color": 7, "linetype": "CONTINUOUS", "style": "LYTA_ARIAL"},
        "pcerceve": {"layer": "PARCA_CERCEVE", "color": 8, "linetype": "CONTINUOUS"},
        "tarama": {"layer": "TARAMA", "color": 8, "linetype": "CONTINUOUS"},
        "gizli": {"layer": "GIZLI", "color": 9, "linetype": "BYLAYER"},
        "eksen": {"layer": "EKSEN", "color": 30, "linetype": "BYLAYER"},
        "isaret": {"layer": "KESIT_ISARET", "color": 30, "linetype": "CONTINUOUS"},
        "isaret_text": {"layer": "KESIT_ISARET", "color": 30, "linetype": "CONTINUOUS", "style": "LYTA_ARIAL"},
    }


def _emit_projection_symbol_dxf(
    msp,
    cx: float,
    cy: float,
    size: float,
    projection: str,
    line_attr: dict,
    center_attr: dict,
) -> None:
    """ISO 128-30 (1. Açı) veya ASME Y14.3 (3. Açı) standart izdüşüm sembolünü çizer."""
    r_big = max(size * 0.42, 3.0)
    r_sm = r_big * 0.52
    cone_w = r_big * 2.1
    gap = r_big * 0.75

    if projection == PROJ_FIRST_ANGLE:
        # Sol: kesik koni, Sağ: eş merkezli iki daire
        cone_x0 = cx - gap * 0.5 - cone_w
        cone_x1 = cx - gap * 0.5
        circ_x = cx + gap * 0.5 + r_big
    else:
        # 3. Açı: Sol: eş merkezli iki daire, Sağ: kesik koni
        circ_x = cx - gap * 0.5 - r_big
        cone_x0 = cx + gap * 0.5
        cone_x1 = cx + gap * 0.5 + cone_w

    # Kesik koni (sol kenar büyük, sağ kenar küçük — ISO/ASME standart yönü)
    geom_attr = {k: v for k, v in line_attr.items() if k != "style"}
    cl_geom_attr = {k: v for k, v in center_attr.items() if k != "style"}
    msp.add_lwpolyline(
        [
            (round(cone_x0, 3), round(cy - r_big, 3)),
            (round(cone_x1, 3), round(cy - r_sm, 3)),
            (round(cone_x1, 3), round(cy + r_sm, 3)),
            (round(cone_x0, 3), round(cy + r_big, 3)),
        ],
        close=True,
        dxfattribs=geom_attr,
    )
    # Eş merkezli daireler
    msp.add_circle((round(circ_x, 3), round(cy, 3)), round(r_big, 3), dxfattribs=geom_attr)
    msp.add_circle((round(circ_x, 3), round(cy, 3)), round(r_sm, 3), dxfattribs=geom_attr)
    # Eksen çizgileri
    ext = r_big * 0.35
    x_min = min(cone_x0, circ_x - r_big) - ext
    x_max = max(cone_x1, circ_x + r_big) + ext
    msp.add_line((round(x_min, 3), round(cy, 3)), (round(x_max, 3), round(cy, 3)), dxfattribs=cl_geom_attr)
    msp.add_line((round(circ_x, 3), round(cy - r_big - ext, 3)), (round(circ_x, 3), round(cy + r_big + ext, 3)), dxfattribs=cl_geom_attr)


def _emit_section_profile_dxf(
    msp,
    sec_g: dict,
    sp_fn,
    *,
    wall_attr: dict,
    gizli_attr: dict,
    center_attr: dict,
    tarama_attr: dict | None = None,
    thickness: float = 8.0,
) -> None:
    """ISO 128-40 / DIN ISO 128-50 / ASME Y14.3 kurallarına uygun Kesit A-A çizer.

    - Dolu çelik bölgeleri (kesilen delikler hariç) 45° ANSI31 HATCH ile taranır.
    - Sacın dış ve iç kenar profili (thick_poly) HER ZAMAN kesintisiz kapalı çizgi olarak çizilir
      (delik arkasında sac devam ettiği için yarık gibi koparılmaz).
    - Kesilen delik duvarları dolu çizgi, gizli delik duvarları kesikli (DASHED), eksenler CENTER çizilir.
    """
    # 1. Dolu çelik bölgelerine 45° ANSI31 tarama (kesilen delik içleri taranmaz!)
    solid_quads = compute_section_solid_quads(sec_g)
    if solid_quads:
        h_attr = tarama_attr or {"layer": "TARAMA", "color": 8, "linetype": "CONTINUOUS"}
        h_scale = round(max(0.35, min(2.5, max(float(thickness), 1.0) / 4.5)), 2)
        hatch = msp.add_hatch(dxfattribs=h_attr)
        hatch.set_pattern_fill("ANSI31", scale=h_scale, angle=0.0)
        for quad in solid_quads:
            pts = [sp_fn(pt) for pt in quad]
            if len(pts) >= 3:
                hatch.paths.add_polyline_path(pts, is_closed=True)

    # 2. Sac dış ve iç sürekli kapalı konturu (asla koparılmaz!)
    msp.add_lwpolyline([sp_fn(pt) for pt in sec_g["thick_poly"]], close=True, dxfattribs=wall_attr)

    # 3. Kesit duvarı delik yan kenarları ve nokta-kesik eksen çizgileri
    sec_holes: list[dict] = sec_g.get("sec_holes") or []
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
    tarama_attr: dict | None = None,
    eksen_attr: dict | None = None,
    lang: str = "tr",
) -> None:
    """Bükümlü parçanın 1:1 3 ortografik görünüşünü (ISO 1. Açı veya ASME 3. Açı), 45° kesit taraması ve delikleriyle çizer."""
    L_b = v3["bend_len"]
    sec_w = v3["sec_w"]
    sec_h = v3["sec_h"]
    sec1 = v3["sec1"]
    th = v3["th"]
    sec_th = v3["sec_th"]
    projection = v3.get("projection", PROJ_FIRST_ANGLE)
    cl_attr = eksen_attr or isaret_attr

    front_x0 = ox + v3["left_m"]
    top_x0 = front_x0
    if projection == PROJ_FIRST_ANGLE:
        # ISO 128 / DIN (1. Açı): Ön Görünüş ÜSTTE, Üst Görünüş ALTTA
        top_y0 = oy + v3["bot_m"]
        front_y0 = top_y0 + sec_w + v3["v_gap"]
    else:
        # ASME Y14.3 (3. Açı): Üst Görünüş ÜSTTE, Ön Görünüş ALTTA
        front_y0 = oy + v3["bot_m"]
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
            # Delik artı eksen çizgisi (EKSEN - CENTER)
            msp.add_line((round(cx_h - abs(h["ex"]) / 2.0 - r_ext, 3), round(cy_h, 3)),
                         (round(cx_h + abs(h["ex"]) / 2.0 + r_ext, 3), round(cy_h, 3)), dxfattribs=cl_attr)
            msp.add_line((round(cx_h, 3), round(cy_h - abs(h["ey"]) / 2.0 - r_ext, 3)),
                         (round(cx_h, 3), round(cy_h + abs(h["ey"]) / 2.0 + r_ext, 3)), dxfattribs=cl_attr)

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
            msp.add_line((round(zm, 3), round(y_lo - ext_cl, 3)), (round(zm, 3), round(y_hi + ext_cl, 3)), dxfattribs=cl_attr)

    # 1. ÖN GÖRÜNÜŞ (L_b x sec_h)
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
        msp.add_line(
            (round(front_x0, 4), round(front_y0 + fv, 4)),
            (round(front_x0 + L_b, 4), round(front_y0 + fv, 4)),
            dxfattribs=gizli_attr,
        )
    _emit_proj_holes(v3["front_holes"], front_x0, front_y0)
    _emit_wall_holes(v3["front_wall_holes"], front_x0, front_y0)

    msp.add_text(t("dxf.front_view", lang), height=round(th * 0.95, 2), dxfattribs=etiket_attr).set_placement(
        (round(front_x0, 3), round(front_y0 + sec_h + th * 1.45, 3)), align=TextEntityAlignment.MIDDLE_LEFT
    )
    _dxf_dim_linear(
        msp, (front_x0, front_y0), (front_x0 + L_b, front_y0),
        -th * 2.1, f"{t('dxf.length_lbl', lang)} {fmt_mm(L_b)}", olcu_attr, th * 0.92,
    )
    _dxf_dim_linear(
        msp, (front_x0, front_y0), (front_x0, front_y0 + sec_h),
        th * 2.1, fmt_mm(sec_h), olcu_attr, th * 0.92,
    )

    # 2. ÜST GÖRÜNÜŞ (L_b x sec_w) + A-A KESİT İŞARETLERİ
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
        msp.add_line(
            (round(top_x0, 4), round(top_y0 + tu, 4)),
            (round(top_x0 + L_b, 4), round(top_y0 + tu, 4)),
            dxfattribs=gizli_attr,
        )
    _emit_proj_holes(v3["top_holes"], top_x0, top_y0)
    _emit_wall_holes(v3["top_wall_holes"], top_x0, top_y0)

    ext = max(th * 1.8, 16.0)
    h_sum = v3.get("hole_summary", "")
    top_title_base = t("dxf.top_view", lang)
    top_title = f"{top_title_base}  -  {h_sum}" if h_sum else top_title_base
    top_title_y = (
        top_y0 - ext - th * 1.65
        if projection == PROJ_FIRST_ANGLE
        else top_y0 + sec_w + ext + th * 2.1
    )
    msp.add_text(top_title, height=round(th * 0.95, 2), dxfattribs=etiket_attr).set_placement(
        (round(top_x0, 3), round(top_title_y, 3)), align=TextEntityAlignment.MIDDLE_LEFT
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

    # 3. KESİT A-A (Sağ Taraf: 1:1 gerçek kıvrılmış profil + 45° tarama + taranmamış delikler!)
    sec_x0 = front_x0 + L_b + v3["h_gap"]
    sec_y0 = front_y0

    def _sp3(pt: tuple[float, float]) -> tuple[float, float]:
        return (round(sec_x0 + pt[0], 4), round(sec_y0 + pt[1], 4))

    dim_lbl = t("dxf.inner_dim", lang) if v3["dim_mode"] == "INNER" else t("dxf.outer_dim", lang)
    msp.add_text(
        f"{t('dxf.section_aa', lang)} (1:1 - {dim_lbl} - t={fmt_thk(v3['t'])} mm)",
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
        center_attr=cl_attr,
        tarama_attr=tarama_attr,
        thickness=v3["t"],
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

    in_short = t("dxf.inner_angle_short", lang)
    for crn in sec1["corners"]:
        cx_c, cy_c = _sp3(crn["pt"])
        ox_c, oy_c = crn["out_dir"]
        tag = f"B{crn['index']}:" if len(sec1["corners"]) > 1 else ""
        c_lbl = f"{tag}{format_angle_val(crn['bend_angle'])}° ({in_short} {format_angle_val(crn['inner_angle'])}°)"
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

    # Standart izdüşüm sembolü (ISO 1. Açı: sağ alt boşlukta | ASME 3. Açı: sağ üst boşlukta)
    sym_size = max(th * 2.2, 16.0)
    sym_cx = sec_x0 + sec_w * 0.5
    if projection == PROJ_FIRST_ANGLE:
        sym_cy = oy + max(v3["bot_m"] * 0.45, sym_size * 0.9)
        can_draw = sym_cy + sym_size * 0.8 < sec_y0 - sec_th * 2.5
    else:
        sym_cy = top_y0 + sec_w * 0.5
        can_draw = sym_cy - sym_size * 1.1 > sec_y0 + sec_h + max(sec_th * 5.0, 30.0)
    if can_draw:
        _emit_projection_symbol_dxf(msp, sym_cx, sym_cy, sym_size, projection, etiket_attr, cl_attr)
        proj_lbl = t("dxf.proj_first", lang) if projection == PROJ_FIRST_ANGLE else t("dxf.proj_third", lang)
        msp.add_text(proj_lbl, height=round(th * 0.72, 2), dxfattribs=etiket_attr).set_placement(
            (round(sym_cx, 3), round(sym_cy - sym_size * 0.72, 3)),
            align=TextEntityAlignment.MIDDLE_CENTER,
        )
