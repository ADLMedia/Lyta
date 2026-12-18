"""
Lyta Exporters — Tüm kesimler özet DXF (tum_kesimler.dxf) ihracı.
"""
from __future__ import annotations

import math
import os
from datetime import datetime

import ezdxf
from ezdxf.enums import TextEntityAlignment

from lyta.core.config import Settings
from lyta.core.marking import build_vector_text_strokes, sanitize_dxf_text
from lyta.core.models import BendLine, KIND_BENT, KIND_PLATE, PartResult
from lyta.core.section import compute_bend_section_data, compute_bent_3views_data
from lyta.core.utils import (
    _clean_dxf_tr_text,
    _natural_sort_key,
    fmt_mm,
    fmt_thk,
    format_angle_val,
    parse_qty_int,
)
from lyta.exporters.dxf_common import (
    _dxf_dim_linear,
    _emit_bent_3views_to_msp,
    _emit_section_profile_dxf,
    _lwpoly_bbox,
    _slot_to_lwpoly,
    dxf_category_folder,
    extract_plate_dxf_geometry,
)

def export_overview_dxf(
    results: list[PartResult],
    s: Settings,
    target_path: str,
    project_name: str = "",
) -> str:
    """Tüm kesimleri (düz sac kalınlıkları + ayrı Bükümlü kategorisi) tek 1:1 DXF dosyasında toplar."""
    active = [r for r in results if r.kind in (KIND_PLATE, KIND_BENT) and r.output_lines]
    if not active:
        raise ValueError("Özet DXF için geçerli parça bulunamadı")

    doc = ezdxf.new("R2000")
    doc.header["$INSUNITS"] = 4       # Milimetre
    doc.header["$MEASUREMENT"] = 1    # Metrik
    if "LYTA_ARIAL" not in doc.styles:
        doc.styles.add("LYTA_ARIAL", font="arial.ttf")

    mark_layer = s.dxf_mark_layer if s.dxf_mark_layer in ("MARK", "SCRIBE", "2") else "MARK"
    layers_spec = (
        ("CUT", 1),            # Kırmızı: 1:1 kesim konturları ve delikler
        (mark_layer, 2),       # Sarı: büküm çizgileri ve markalama yazısı
        ("OLCU", 3),           # Yeşil: 1:1 dış en/boy ölçülendirmeleri
        ("ETIKET", 4),         # Camgöbeği (Cyan): parça üst başlığı (Poz + Adet + Kalınlık) ve kesit açıları
        ("CERCEVE", 5),        # Mavi: kategori dış çerçeveleri (border)
        ("KESIT", 6),          # Magenta (Mor): bükümlü parçaların 1:1 kıvrılmış yandan kesiti ve 3 görünüş
        ("BASLIK", 7),         # Beyaz/Siyah: kategori ve proje başlıkları
        ("PARCA_CERCEVE", 8),  # Gri: parça hücre ayırıcı çerçeveleri
        ("GIZLI", 9),          # Açık Gri: görünüş içi et kalınlığı / gizli kenar çizgileri
        ("KESIT_ISARET", 30),  # Turuncu: A-A kesit kesme çizgisi ve okları
    )
    for lname, lcol in layers_spec:
        if lname in doc.layers:
            lyr = doc.layers.get(lname)
            lyr.color = lcol
            lyr.dxf.linetype = "CONTINUOUS"
        else:
            doc.layers.add(lname, color=lcol, linetype="CONTINUOUS")

    msp = doc.modelspace()
    cut_attr = {"layer": "CUT", "color": 1, "linetype": "CONTINUOUS"}
    mark_attr = {"layer": mark_layer, "color": 2, "linetype": "CONTINUOUS"}
    olcu_attr = {"layer": "OLCU", "color": 3, "linetype": "CONTINUOUS", "style": "LYTA_ARIAL"}
    etiket_attr = {"layer": "ETIKET", "color": 4, "linetype": "CONTINUOUS", "style": "LYTA_ARIAL"}
    cerceve_attr = {"layer": "CERCEVE", "color": 5, "linetype": "CONTINUOUS"}
    kesit_attr = {"layer": "KESIT", "color": 6, "linetype": "CONTINUOUS"}
    baslik_attr = {"layer": "BASLIK", "color": 7, "linetype": "CONTINUOUS", "style": "LYTA_ARIAL"}
    pcerceve_attr = {"layer": "PARCA_CERCEVE", "color": 8, "linetype": "CONTINUOUS"}
    gizli_attr = {"layer": "GIZLI", "color": 9, "linetype": "CONTINUOUS"}
    isaret_attr = {"layer": "KESIT_ISARET", "color": 30, "linetype": "CONTINUOUS"}
    isaret_text_attr = {"layer": "KESIT_ISARET", "color": 30, "linetype": "CONTINUOUS", "style": "LYTA_ARIAL"}

    # Kategorilendirme (klasörleme ile birebir aynı: düz saclar kalınlığa göre, bükümlüler ayrı 'BUKUMLU')
    plate_groups: dict[float, list[PartResult]] = {}
    bent_list: list[PartResult] = []
    for r in active:
        if r.kind == KIND_BENT:
            bent_list.append(r)
        else:
            thk_key = round(float(r.thickness or 0.0), 3)
            plate_groups.setdefault(thk_key, []).append(r)

    categories: list[tuple[str, list[PartResult]]] = []
    for thk_val in sorted(plate_groups.keys()):
        grp = sorted(plate_groups[thk_val], key=lambda r: _natural_sort_key(r.piece or r.filename))
        title = f"{fmt_thk(thk_val)} mm DÜZ SAC" if thk_val > 0 else "DİĞER DÜZ SAC"
        categories.append((title, grp))
    if bent_list:
        bent_sorted = sorted(
            bent_list,
            key=lambda r: (round(float(r.thickness or 0.0), 3), _natural_sort_key(r.piece or r.filename)),
        )
        categories.append(("BÜKÜMLÜ PLAKALAR", bent_sorted))

    # Her kategori için hücreleri ve satır yerleşimini hesapla (1:1 ölçek!)
    built_cats: list[dict] = []
    total_poz = 0
    total_qty = 0
    for cat_title, items in categories:
        cells: list[dict] = []
        cat_qty = 0
        for r in items:
            outer, inners, holes = extract_plate_dxf_geometry(r.output_lines)
            if len(outer) < 3:
                continue
            min_x, min_y, max_x, max_y = _lwpoly_bbox(outer)
            pw = max(max_x - min_x, 1.0)
            ph = max(max_y - min_y, 1.0)
            ref_dim = max(pw, ph)
            dim_h = max(6.0, min(28.0, ref_dim * 0.042))
            hdr_h = max(9.0, min(36.0, ref_dim * 0.055))
            sub_h = hdr_h * 0.72

            poz = _clean_dxf_tr_text(r.piece or os.path.splitext(r.filename)[0]) or "PARÇA"
            qty_i = max(1, parse_qty_int(r.qty, default=1))
            mat = _clean_dxf_tr_text(r.material_new or r.material_old or "MS") or "MS"
            thk_s = fmt_thk(r.thickness) if r.thickness else "?"
            line1 = f"POZ: {poz}  |  ADET: {qty_i}"
            if r.kind == KIND_BENT:
                bends_r = (r.bend_info or {}).get("bends") or []
                b_sum = ", ".join(
                    f"{'YUK' if b.angle >= 0 else 'AŞG'} {format_angle_val(b.angle)}°"
                    for b in bends_r
                )
                b_part = f"  |  {b_sum}" if b_sum else ""
                line2 = f"BÜKÜMLÜ t={thk_s}mm  |  {mat}  |  {fmt_mm(pw)} × {fmt_mm(ph)} mm{b_part}"
            else:
                line2 = f"t={thk_s}mm  |  {mat}  |  {fmt_mm(pw)} × {fmt_mm(ph)} mm"

            est_hdr_w = max(len(line1) * hdr_h * 0.72, len(line2) * sub_h * 0.66)
            left_pad = dim_h * 4.8 + 12.0
            bot_pad = dim_h * 4.6 + 12.0
            right_pad = max(20.0, dim_h * 1.8)
            top_gap = max(dim_h * 1.6, 16.0)
            hdr_band_h = hdr_h * 1.55 + sub_h * 1.60 + 16.0

            sec1: dict | None = None
            v3_data: dict | None = None
            sec_txt_h = 6.0
            sec_gap = 0.0
            sec_pad_bot = 0.0
            if r.kind == KIND_BENT and s.bend_section_only:
                v3_data = compute_bent_3views_data(r, dim_mode=s.section_dim_mode)
                if v3_data:
                    line2 = f"BÜKÜMLÜ SADECE KESİT (3 GÖRÜNÜŞ)  |  t={thk_s}mm  |  {mat}  |  Boy: {fmt_mm(v3_data['bend_len'])} mm"
                    est_hdr_w = max(len(line1) * hdr_h * 0.72, len(line2) * sub_h * 0.66)
                    cell_w = max(v3_data["total_w"] + 40.0, est_hdr_w + 36.0)
                    cell_h = v3_data["total_h"] + 30.0 + hdr_band_h
                else:
                    cell_w = max(left_pad + pw + right_pad, est_hdr_w + 36.0)
                    cell_h = bot_pad + ph + top_gap + hdr_band_h
            elif r.kind == KIND_BENT:
                sec_data = compute_bend_section_data(r, dim_mode=s.section_dim_mode)
                if sec_data:
                    sec1 = sec_data.get("section_1to1") or sec_data["section"]
                    sec_w = max(float(sec1["sec_w"]), 1.0)
                    sec_h = max(float(sec1["sec_h"]), 1.0)
                    sec_txt_h = max(5.0, min(16.0, max(sec_w, sec_h) * 0.045))
                    sec_pad_x = max(sec_txt_h * 19.0, 95.0)
                    sec_pad_top = max(sec_txt_h * 5.8, 34.0)
                    sec_pad_bot = max(sec_txt_h * 5.2, 30.0)
                    sec_panel_w = sec_w + 2.0 * sec_pad_x
                    sec_panel_h = sec_h + sec_pad_top + sec_pad_bot
                    sec_gap = max(28.0, dim_h * 2.2)
                    content_w = left_pad + pw + sec_gap + sec_panel_w + right_pad
                    content_h = max(bot_pad + ph + top_gap, sec_panel_h + 24.0)
                    cell_w = max(content_w, est_hdr_w + 36.0)
                    cell_h = content_h + hdr_band_h
                else:
                    cell_w = max(left_pad + pw + right_pad, est_hdr_w + 36.0)
                    cell_h = bot_pad + ph + top_gap + hdr_band_h
            else:
                cell_w = max(left_pad + pw + right_pad, est_hdr_w + 36.0)
                cell_h = bot_pad + ph + top_gap + hdr_band_h

            cells.append({
                "res": r,
                "outer": outer,
                "inners": inners,
                "holes": holes,
                "min_x": min_x,
                "min_y": min_y,
                "pw": pw,
                "ph": ph,
                "dim_h": dim_h,
                "hdr_h": hdr_h,
                "sub_h": sub_h,
                "line1": line1,
                "line2": line2,
                "left_pad": left_pad,
                "bot_pad": bot_pad,
                "hdr_band_h": hdr_band_h,
                "cell_w": cell_w,
                "cell_h": cell_h,
                "sec1": sec1,
                "v3": v3_data,
                "sec_txt_h": sec_txt_h,
                "sec_gap": sec_gap,
                "sec_pad_bot": sec_pad_bot,
            })
            cat_qty += qty_i
            total_poz += 1
            total_qty += qty_i

        if not cells:
            continue

        refs_sorted = sorted(max(c["pw"], c["ph"]) for c in cells)
        median_ref = refs_sorted[len(refs_sorted) // 2]
        cell_gap = max(45.0, min(120.0, median_ref * 0.14))
        total_area = sum(c["cell_w"] * c["cell_h"] for c in cells)
        target_w = max(max(c["cell_w"] for c in cells), math.sqrt(total_area) * 1.55)

        rows: list[list[dict]] = []
        cur_row: list[dict] = []
        cur_w = 0.0
        for c in cells:
            add_w = c["cell_w"] if not cur_row else (cell_gap + c["cell_w"])
            if cur_row and (cur_w + add_w > target_w):
                rows.append(cur_row)
                cur_row = [c]
                cur_w = c["cell_w"]
            else:
                cur_row.append(c)
                cur_w += add_w
        if cur_row:
            rows.append(cur_row)

        row_widths = [sum(c["cell_w"] for c in rw) + cell_gap * max(0, len(rw) - 1) for rw in rows]
        row_heights = [max(c["cell_h"] for c in rw) for rw in rows]
        inner_w = max(row_widths)
        inner_h = sum(row_heights) + cell_gap * max(0, len(rows) - 1)

        cat_pad = 70.0
        cat_hdr_h = max(65.0, min(140.0, inner_w * 0.028))
        cat_txt_h = cat_hdr_h * 0.50
        cat_header_txt = f"{cat_title}   |   {len(cells)} POZ   |   TOPLAM {cat_qty} ADET"
        min_hdr_w = len(cat_header_txt) * cat_txt_h * 0.72 + 80.0
        cat_w = max(inner_w + 2.0 * cat_pad, min_hdr_w)
        cat_h = cat_hdr_h + inner_h + 2.0 * cat_pad

        built_cats.append({
            "header_txt": cat_header_txt,
            "rows": rows,
            "row_heights": row_heights,
            "cell_gap": cell_gap,
            "cat_pad": cat_pad,
            "cat_hdr_h": cat_hdr_h,
            "cat_txt_h": cat_txt_h,
            "cat_w": cat_w,
            "cat_h": cat_h,
        })

    if not built_cats:
        raise ValueError("Özet DXF için çizilebilir geometri bulunamadı")

    # Kategorileri yukarıdan aşağıya istifle (en alttaki kategori y = 0'da başlar)
    cat_gap = 220.0
    total_stack_h = sum(bc["cat_h"] for bc in built_cats) + cat_gap * max(0, len(built_cats) - 1)
    max_cat_w = max(bc["cat_w"] for bc in built_cats)

    # En üstte Genel Proje Özeti Başlığı (BASLIK katmanı)
    main_title_h = max(48.0, min(130.0, max_cat_w * 0.024))
    main_sub_h = main_title_h * 0.62
    proj_s = _clean_dxf_tr_text(project_name) if project_name else "LYTA NEST"
    date_s = datetime.now().strftime("%d.%m.%Y")
    top_y = total_stack_h + max(100.0, main_title_h * 1.6)
    msp.add_text(
        "TÜM KESİMLER ÖZETİ (1:1 ÖLÇEK)",
        height=round(main_title_h, 2),
        dxfattribs=baslik_attr,
    ).set_placement((0.0, round(top_y + main_sub_h * 1.8, 2)))
    msp.add_text(
        f"PROJE: {proj_s}  |  TARİH: {date_s}  |  KATEGORİ: {len(built_cats)}  |  POZ: {total_poz}  |  TOPLAM ADET: {total_qty}",
        height=round(main_sub_h, 2),
        dxfattribs=baslik_attr,
    ).set_placement((0.0, round(top_y, 2)))

    # Kategorileri üstten alta yerleştir
    cur_top_y = total_stack_h
    for bc in built_cats:
        cat_y0 = cur_top_y - bc["cat_h"]
        cat_w = bc["cat_w"]
        cat_h = bc["cat_h"]
        cat_hdr_h = bc["cat_hdr_h"]
        cat_pad = bc["cat_pad"]

        # Kategori dış çerçevesi (CERCEVE - Mavi) + başlık ayırıcı çizgi
        msp.add_lwpolyline(
            [
                (0.0, round(cat_y0, 3)),
                (round(cat_w, 3), round(cat_y0, 3)),
                (round(cat_w, 3), round(cat_y0 + cat_h, 3)),
                (0.0, round(cat_y0 + cat_h, 3)),
            ],
            close=True,
            dxfattribs=cerceve_attr,
        )
        hdr_div_y = cat_y0 + cat_h - cat_hdr_h
        msp.add_line((0.0, round(hdr_div_y, 3)), (round(cat_w, 3), round(hdr_div_y, 3)), dxfattribs=cerceve_attr)

        # Kategori başlık metni (BASLIK - Beyaz/Siyah)
        t_cat = msp.add_text(
            bc["header_txt"],
            height=round(bc["cat_txt_h"], 2),
            dxfattribs=baslik_attr,
        )
        t_cat.set_placement(
            (round(cat_pad * 0.5, 2), round(hdr_div_y + cat_hdr_h * 0.5, 2)),
            align=TextEntityAlignment.MIDDLE_LEFT,
        )

        # Satırlar ve parça hücreleri
        row_top_y = hdr_div_y - cat_pad
        for rw, rh in zip(bc["rows"], bc["row_heights"]):
            cx = cat_pad
            for c in rw:
                cw = c["cell_w"]
                ch = c["cell_h"]
                cy = row_top_y - ch
                r = c["res"]

                # Parça hücre çerçevesi (PARCA_CERCEVE - Gri) + üst başlık çizgisi
                msp.add_lwpolyline(
                    [
                        (round(cx, 3), round(cy, 3)),
                        (round(cx + cw, 3), round(cy, 3)),
                        (round(cx + cw, 3), round(cy + ch, 3)),
                        (round(cx, 3), round(cy + ch, 3)),
                    ],
                    close=True,
                    dxfattribs=pcerceve_attr,
                )
                p_hdr_y = cy + ch - c["hdr_band_h"]
                msp.add_line(
                    (round(cx, 3), round(p_hdr_y, 3)),
                    (round(cx + cw, 3), round(p_hdr_y, 3)),
                    dxfattribs=pcerceve_attr,
                )

                # Parça başlık metinleri (ETIKET - Cyan)
                t1 = msp.add_text(c["line1"], height=round(c["hdr_h"], 2), dxfattribs=etiket_attr)
                t1.set_placement(
                    (round(cx + 16.0, 3), round(cy + ch - c["hdr_h"] * 0.85 - 6.0, 3)),
                    align=TextEntityAlignment.MIDDLE_LEFT,
                )
                t2 = msp.add_text(c["line2"], height=round(c["sub_h"], 2), dxfattribs=etiket_attr)
                t2.set_placement(
                    (round(cx + 16.0, 3), round(p_hdr_y + c["sub_h"] * 0.85 + 4.0, 3)),
                    align=TextEntityAlignment.MIDDLE_LEFT,
                )

                # Sadece 3 görünüş + kesit modu açıksa bükümlü parça için düz açınım yerine 3 görünüş çizilir
                v3_cell = c.get("v3")
                if v3_cell:
                    _emit_bent_3views_to_msp(
                        msp, v3_cell, cx + 20.0, cy + 15.0,
                        kesit_attr=kesit_attr,
                        isaret_attr=isaret_attr,
                        isaret_text_attr=isaret_text_attr,
                        gizli_attr=gizli_attr,
                        olcu_attr=olcu_attr,
                        etiket_attr=etiket_attr,
                    )
                    cx += cw + bc["cell_gap"]
                    continue

                # 1:1 Parça kesim geometrisi (CUT - Kırmızı)
                part_x0 = cx + c["left_pad"]
                part_y0 = cy + c["bot_pad"]
                dx_o = c["min_x"] - part_x0
                dy_o = c["min_y"] - part_y0

                msp.add_lwpolyline(
                    [(round(x - dx_o, 4), round(y - dy_o, 4), 0.0, 0.0, b) for x, y, b in c["outer"]],
                    format="xyseb",
                    close=True,
                    dxfattribs=cut_attr,
                )
                for ik in c["inners"]:
                    msp.add_lwpolyline(
                        [(round(x - dx_o, 4), round(y - dy_o, 4), 0.0, 0.0, b) for x, y, b in ik],
                        format="xyseb",
                        close=True,
                        dxfattribs=cut_attr,
                    )
                for h in c["holes"]:
                    if abs(h.ex) > 1e-6 or abs(h.ey) > 1e-6:
                        msp.add_lwpolyline(
                            [(x, y, 0.0, 0.0, b) for x, y, b in _slot_to_lwpoly(h, dx_o, dy_o)],
                            format="xyseb",
                            close=True,
                            dxfattribs=cut_attr,
                        )
                    else:
                        msp.add_circle(
                            (round(h.x - dx_o, 4), round(h.y - dy_o, 4)),
                            round(h.d / 2.0, 4),
                            dxfattribs=cut_attr,
                        )

                # Büküm çizgileri ve markalama (MARK - Sarı)
                bends_r: list[BendLine] = (r.bend_info or {}).get("bends") or []
                if bends_r and s.bend_line != "NONE":
                    seen_segs: set[tuple[float, float, float, float]] = set()
                    for b in bends_r:
                        for (sx, sy), (ex, ey) in b.segments:
                            p1x, p1y = round(sx - dx_o, 4), round(sy - dy_o, 4)
                            p2x, p2y = round(ex - dx_o, 4), round(ey - dy_o, 4)
                            if math.hypot(p2x - p1x, p2y - p1y) <= 1e-4:
                                continue
                            key = (p1x, p1y, p2x, p2y) if (p1x, p1y) <= (p2x, p2y) else (p2x, p2y, p1x, p1y)
                            if key not in seen_segs:
                                seen_segs.add(key)
                                msp.add_line((p1x, p1y), (p2x, p2y), dxfattribs=mark_attr)

                if r.mark_info:
                    mk = r.mark_info
                    dxf_txt = mk.get("dxf_text") or mk["text"]
                    mx, my = round(mk["x"] - dx_o, 4), round(mk["y"] - dy_o, 4)
                    ang = float(mk.get("angle", 0.0))
                    mh = float(mk["height"])
                    if s.dxf_text_mode == "TEXT":
                        t_mk = msp.add_text(dxf_txt, height=mh, dxfattribs={**mark_attr, "rotation": ang})
                        t_mk.set_placement((mx, my))
                    else:
                        bounds = (round(part_x0, 4), round(part_y0, 4), round(part_x0 + c["pw"], 4), round(part_y0 + c["ph"], 4))
                        strokes = build_vector_text_strokes(dxf_txt, mx, my, mh, ang, bounds=bounds)
                        for stroke in strokes:
                            if len(stroke) == 2:
                                msp.add_line(stroke[0], stroke[1], dxfattribs=mark_attr)
                            elif len(stroke) > 2:
                                msp.add_lwpolyline(stroke, close=False, dxfattribs=mark_attr)

                # 1:1 Dış ölçüler (OLCU - Yeşil)
                _dxf_dim_linear(
                    msp,
                    (part_x0, part_y0),
                    (part_x0 + c["pw"], part_y0),
                    -c["dim_h"] * 2.2,
                    fmt_mm(c["pw"]),
                    olcu_attr,
                    c["dim_h"],
                )
                _dxf_dim_linear(
                    msp,
                    (part_x0, part_y0),
                    (part_x0, part_y0 + c["ph"]),
                    c["dim_h"] * 2.2,
                    fmt_mm(c["ph"]),
                    olcu_attr,
                    c["dim_h"],
                )

                # Bükümlü parça için sağ tarafta 1:1 yandan kesit (KESIT - Magenta, OLCU - Yeşil, ETIKET - Cyan)
                sec1 = c.get("sec1")
                if sec1:
                    div_x = part_x0 + c["pw"] + c["sec_gap"] * 0.5
                    msp.add_line(
                        (round(div_x, 3), round(cy, 3)),
                        (round(div_x, 3), round(p_hdr_y, 3)),
                        dxfattribs=pcerceve_attr,
                    )
                    sec_w = max(float(sec1["sec_w"]), 1.0)
                    sec_h = max(float(sec1["sec_h"]), 1.0)
                    sec_th = c["sec_txt_h"]
                    sec_avail_w = (cx + cw) - div_x
                    sec_avail_h = p_hdr_y - cy
                    sx_off = div_x + (sec_avail_w - sec_w) / 2.0
                    sy_off = max(cy + c["sec_pad_bot"], cy + (sec_avail_h - sec_h) / 2.0)

                    def _sp_ov(pt: tuple[float, float]) -> tuple[float, float]:
                        return (round(sx_off + pt[0], 4), round(sy_off + pt[1], 4))

                    dim_lbl = "İÇ ÖLÇÜ" if s.section_dim_mode == "INNER" else "DIŞ ÖLÇÜ"
                    t_sec = msp.add_text(
                        f"KESİT A-A (1:1 - {dim_lbl})",
                        height=round(sec_th * 0.92, 2),
                        dxfattribs=etiket_attr,
                    )
                    t_sec.set_placement(
                        (round(div_x + sec_avail_w / 2.0, 3), round(p_hdr_y - sec_th * 1.4, 3)),
                        align=TextEntityAlignment.MIDDLE_CENTER,
                    )

                    _emit_section_profile_dxf(
                        msp, sec1, _sp_ov,
                        wall_attr=kesit_attr,
                        gizli_attr=gizli_attr,
                        center_attr=isaret_attr,
                    )

                    for sg in sec1["segments"]:
                        sp1, sp2 = _sp_ov(sg["dim_p1"]), _sp_ov(sg["dim_p2"])
                        _dxf_dim_linear(
                            msp,
                            sp1,
                            sp2,
                            sg["face_sign"] * sec_th * 1.9,
                            fmt_mm(sg["length"]),
                            olcu_attr,
                            sec_th * 0.85,
                        )

                    for crn in sec1["corners"]:
                        cx_c, cy_c = _sp_ov(crn["pt"])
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
                        msp.add_text(
                            c_lbl,
                            height=round(sec_th * 0.80, 2),
                            dxfattribs=etiket_attr,
                        ).set_placement(
                            (round(cx_c + ox_c * sec_th * 3.1, 3), round(cy_c + oy_c * sec_th * 3.1, 3)),
                            align=c_align,
                        )

                cx += cw + bc["cell_gap"]
            row_top_y -= rh + bc["cell_gap"]

        cur_top_y = cat_y0 - cat_gap

    os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)
    doc.saveas(target_path)
    return target_path
