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
from lyta.core.section import compute_bend_section_data, compute_bent_3views_data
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
    _emit_section_profile_dxf,
    _lwpoly_bbox,
    _slot_to_lwpoly,
    extract_plate_dxf_geometry,
)

def export_dxf(res: PartResult, s: Settings, target_path: str) -> str:
    """Parçayı 1:1 ölçekli DXF R2000 (mm) dosyasına aktarır."""
    if not res.output_lines:
        raise ValueError("DXF için çıktı verisi yok")

    # Bükümlü parçalarda 'Sadece 3 görünüş + kesit' modu açıksa düz açınım (CUT) yerine 1:1 3 görünüş çizilir
    if res.kind == KIND_BENT and s.bend_section_only:
        v3 = compute_bent_3views_data(res, dim_mode=s.section_dim_mode)
        if v3:
            doc = ezdxf.new("R2000")
            doc.header["$INSUNITS"] = 4
            doc.header["$MEASUREMENT"] = 1
            if "LYTA_ARIAL" not in doc.styles:
                doc.styles.add("LYTA_ARIAL", font="arial.ttf")
            for lname, lcol in (
                ("KESIT", 6),
                ("KESIT_ISARET", 30),
                ("GIZLI", 9),
                ("OLCU", 3),
                ("ETIKET", 4),
                ("CERCEVE", 5),
                ("BASLIK", 7),
            ):
                if lname in doc.layers:
                    lyr = doc.layers.get(lname)
                    lyr.color = lcol
                    lyr.dxf.linetype = "CONTINUOUS"
                else:
                    doc.layers.add(lname, color=lcol, linetype="CONTINUOUS")
            msp = doc.modelspace()
            kesit_attr = {"layer": "KESIT", "color": 6, "linetype": "CONTINUOUS"}
            isaret_attr = {"layer": "KESIT_ISARET", "color": 30, "linetype": "CONTINUOUS"}
            isaret_text_attr = {"layer": "KESIT_ISARET", "color": 30, "linetype": "CONTINUOUS", "style": "LYTA_ARIAL"}
            gizli_attr = {"layer": "GIZLI", "color": 9, "linetype": "CONTINUOUS"}
            olcu_attr = {"layer": "OLCU", "color": 3, "linetype": "CONTINUOUS", "style": "LYTA_ARIAL"}
            etiket_attr = {"layer": "ETIKET", "color": 4, "linetype": "CONTINUOUS", "style": "LYTA_ARIAL"}
            cerceve_attr = {"layer": "CERCEVE", "color": 5, "linetype": "CONTINUOUS"}
            baslik_attr = {"layer": "BASLIK", "color": 7, "linetype": "CONTINUOUS", "style": "LYTA_ARIAL"}

            pad = max(v3["th"] * 2.5, 30.0)
            hdr_h = max(v3["th"] * 3.8, 42.0)
            t_main = hdr_h * 0.32
            t_sub = hdr_h * 0.23
            poz_lbl = _clean_dxf_tr_text(res.piece or os.path.splitext(res.filename)[0]) or "PARÇA"
            mat_lbl = _clean_dxf_tr_text(res.material_new or res.material_old or "MS") or "MS"
            hdr_txt1 = f"POZ: {poz_lbl}  |  ADET: {res.qty or '1'}  |  SADECE 3 GÖRÜNÜŞ KESİT (1:1 - AÇINIM YOK)"
            hdr_txt2 = f"Malzeme: {mat_lbl}  |  Kalınlık t={fmt_thk(v3['t'])} mm  |  Boy: {fmt_mm(v3['bend_len'])} mm  |  Kıvrılmış Zarf: {fmt_mm(v3['sec_w'])} × {fmt_mm(v3['sec_h'])} mm"
            min_hdr_w = max(len(hdr_txt1) * t_main * 0.68, len(hdr_txt2) * t_sub * 0.66) + pad * 2.0
            box_w = max(v3["total_w"] + 2.0 * pad, min_hdr_w)
            box_h = v3["total_h"] + 2.0 * pad + hdr_h

            msp.add_lwpolyline(
                [(0.0, 0.0), (round(box_w, 3), 0.0), (round(box_w, 3), round(box_h, 3)), (0.0, round(box_h, 3))],
                close=True,
                dxfattribs=cerceve_attr,
            )
            div_y = box_h - hdr_h
            msp.add_line((0.0, round(div_y, 3)), (round(box_w, 3), round(div_y, 3)), dxfattribs=cerceve_attr)
            msp.add_text(
                hdr_txt1,
                height=round(t_main, 2),
                dxfattribs=baslik_attr,
            ).set_placement((round(pad * 0.7, 2), round(box_h - hdr_h * 0.34, 2)), align=TextEntityAlignment.MIDDLE_LEFT)
            msp.add_text(
                hdr_txt2,
                height=round(t_sub, 2),
                dxfattribs=etiket_attr,
            ).set_placement((round(pad * 0.7, 2), round(div_y + hdr_h * 0.25, 2)), align=TextEntityAlignment.MIDDLE_LEFT)

            _emit_bent_3views_to_msp(
                msp, v3, pad, pad,
                kesit_attr=kesit_attr,
                isaret_attr=isaret_attr,
                isaret_text_attr=isaret_text_attr,
                gizli_attr=gizli_attr,
                olcu_attr=olcu_attr,
                etiket_attr=etiket_attr,
            )
            os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)
            doc.saveas(target_path)
            return target_path

    outer, inners, holes = extract_plate_dxf_geometry(res.output_lines)
    if len(outer) < 3:
        raise ValueError("DXF için geçerli dış kontur (AK) bulunamadı")

    min_x, min_y, max_x, max_y = _lwpoly_bbox(outer)
    dx, dy = min_x, min_y

    doc = ezdxf.new("R2000")
    doc.header["$INSUNITS"] = 4       # Milimetre
    doc.header["$MEASUREMENT"] = 1    # Metrik
    if "LYTA_ARIAL" not in doc.styles:
        doc.styles.add("LYTA_ARIAL", font="arial.ttf")

    mark_layer = s.dxf_mark_layer if s.dxf_mark_layer in ("MARK", "SCRIBE", "2") else "MARK"
    for lname, lcol in (("CUT", 1), (mark_layer, 2), ("DISPLAY", 7)):
        if lname in doc.layers:
            lyr = doc.layers.get(lname)
            lyr.color = lcol
            lyr.dxf.linetype = "CONTINUOUS"
        else:
            doc.layers.add(lname, color=lcol, linetype="CONTINUOUS")

    msp = doc.modelspace()
    cut_attr = {"layer": "CUT", "color": 1, "linetype": "CONTINUOUS"}
    mark_attr = {"layer": mark_layer, "color": 2, "linetype": "CONTINUOUS"}
    disp_attr = {"layer": "DISPLAY", "color": 7, "linetype": "CONTINUOUS", "style": "LYTA_ARIAL"}
    disp_line_attr = {"layer": "DISPLAY", "color": 7, "linetype": "CONTINUOUS"}

    msp.add_lwpolyline(
        [(round(x - dx, 4), round(y - dy, 4), 0.0, 0.0, b) for x, y, b in outer],
        format="xyseb",
        close=True,
        dxfattribs=cut_attr,
    )
    for ik in inners:
        msp.add_lwpolyline(
            [(round(x - dx, 4), round(y - dy, 4), 0.0, 0.0, b) for x, y, b in ik],
            format="xyseb",
            close=True,
            dxfattribs=cut_attr,
        )
    for h in holes:
        if abs(h.ex) > 1e-6 or abs(h.ey) > 1e-6:
            msp.add_lwpolyline(
                [(x, y, 0.0, 0.0, b) for x, y, b in _slot_to_lwpoly(h, dx, dy)],
                format="xyseb",
                close=True,
                dxfattribs=cut_attr,
            )
        else:
            msp.add_circle(
                (round(h.x - dx, 4), round(h.y - dy, 4)),
                round(h.d / 2.0, 4),
                dxfattribs=cut_attr,
            )

    bends: list[BendLine] = (res.bend_info or {}).get("bends") or []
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

        # 1. Açınım büküm çizgileri üzerinde bükme + abkant iç açısı notları
        for idx, b in enumerate(bends, 1):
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
            dir_w = "YUKARI" if b.angle >= 0 else "AŞAĞI"
            pref = f"B{idx}: " if len(bends) > 1 else ""
            lbl = f"{pref}{dir_w} {b_val}° (İÇ {i_val}°)"
            t_on = msp.add_text(lbl, height=round(dh, 2), dxfattribs={**disp_attr, "rotation": round(ang, 2)})
            t_on.set_placement((round(bmx + nx * off, 3), round(bmy + ny * off, 3)), align=TextEntityAlignment.MIDDLE_CENTER)

        # 2. Açınım kenar-büküm dayama ölçü zincirleri (tam mm, gereksiz çift sıra yok)
        if sec:
            p_ch = sec["primary_chain"]
            s_ch = sec["secondary_chain"]
            if sec["axis"] == "X":
                pts_top = [v - dx for v in ([p_ch["start"]] + p_ch["cuts"] + [p_ch["end"]])]
                for i in range(len(pts_top) - 1):
                    seg_v = pts_top[i + 1] - pts_top[i]
                    if seg_v > 0.5:
                        _dxf_dim_linear(msp, (pts_top[i], ph), (pts_top[i + 1], ph), dh * 1.9, fmt_mm(seg_v), disp_attr, dh * 0.95)
                if s_ch:
                    _dxf_dim_linear(msp, (0.0, ph), (pw, ph), dh * 4.1, f"TOPLAM EN {fmt_mm(pw)}", disp_attr, dh * 0.95)
                    pts_bot = [v - dx for v in ([s_ch["start"]] + s_ch["cuts"] + [s_ch["end"]])]
                    for i in range(len(pts_bot) - 1):
                        seg_v = pts_bot[i + 1] - pts_bot[i]
                        if seg_v > 0.5:
                            _dxf_dim_linear(msp, (pts_bot[i], 0.0), (pts_bot[i + 1], 0.0), -dh * 2.1, fmt_mm(seg_v), disp_attr, dh * 0.95)
                else:
                    _dxf_dim_linear(msp, (0.0, 0.0), (pw, 0.0), -dh * 2.1, f"TOPLAM EN {fmt_mm(pw)}", disp_attr, dh * 0.95)
                _dxf_dim_linear(msp, (0.0, 0.0), (0.0, ph), dh * 2.2, f"BÜKÜM BOYU {fmt_mm(ph)}", disp_attr, dh * 0.95)
            else:
                pts_r = [v - dy for v in ([p_ch["start"]] + p_ch["cuts"] + [p_ch["end"]])]
                for i in range(len(pts_r) - 1):
                    seg_v = pts_r[i + 1] - pts_r[i]
                    if seg_v > 0.5:
                        _dxf_dim_linear(msp, (pw, pts_r[i]), (pw, pts_r[i + 1]), -dh * 1.9, fmt_mm(seg_v), disp_attr, dh * 0.95)
                if s_ch:
                    _dxf_dim_linear(msp, (pw, 0.0), (pw, ph), -dh * 4.1, f"TOPLAM {fmt_mm(ph)}", disp_attr, dh * 0.95)
                    pts_l = [v - dy for v in ([s_ch["start"]] + s_ch["cuts"] + [s_ch["end"]])]
                    for i in range(len(pts_l) - 1):
                        seg_v = pts_l[i + 1] - pts_l[i]
                        if seg_v > 0.5:
                            _dxf_dim_linear(msp, (0.0, pts_l[i]), (0.0, pts_l[i + 1]), dh * 2.1, fmt_mm(seg_v), disp_attr, dh * 0.95)
                else:
                    _dxf_dim_linear(msp, (0.0, 0.0), (0.0, ph), dh * 2.1, f"TOPLAM {fmt_mm(ph)}", disp_attr, dh * 0.95)
                _dxf_dim_linear(msp, (0.0, 0.0), (pw, 0.0), -dh * 2.1, f"BÜKÜM BOYU {fmt_mm(pw)}", disp_attr, dh * 0.95)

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
            mode_lbl = "İÇ YÜZEY ÖLÇÜLERİ" if sec.get("dim_mode") == "INNER" else "DIŞ YÜZEY ÖLÇÜLERİ"
            msp.add_text(
                f"KESİT A-A (1:1 ÖLÇEK - {mode_lbl})",
                height=round(title_h, 2),
                dxfattribs=disp_attr,
            ).set_placement((round(bx0 + 12.0, 2), round(by0 + box_h - row_h * 0.9, 2)))
            poz_lbl = _clean_dxf_tr_text(res.piece or os.path.splitext(res.filename)[0])
            mat_lbl = _clean_dxf_tr_text(res.material_new or res.material_old)
            bd0_tag = "  |  DÜŞÜMSÜZ AÇINIM (BD=0)" if sec.get("bd_zero") else ""
            msp.add_text(
                f"POZ: {poz_lbl}  |  {mat_lbl}  t={fmt_thk(sec['t'])} mm  |  Adet: {res.qty or '1'}  |  Boy: {fmt_mm(sec['bend_len'])} mm{bd0_tag}",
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
                wall_attr=disp_line_attr,
                gizli_attr={"layer": "DISPLAY", "color": 8, "linetype": "CONTINUOUS"},
                center_attr={"layer": "DISPLAY", "color": 30, "linetype": "CONTINUOUS"},
            )

            # Kol boyları — seçili dış/iç yüzey köşelerinden 1:1 CAD ölçü çizgisi
            for sg in sec_g["segments"]:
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
                dw = "YUK" if crn["dir_up"] else "AŞG"
                c_lbl = f"{tag}{dw} {format_angle_val(crn['bend_angle'])}° (İÇ {format_angle_val(crn['inner_angle'])}°)"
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
                f"ABKANT BÜKÜM TABLOSU ({sec['primary_chain']['label']})",
                height=round(sub_h * 0.95, 2),
                dxfattribs=disp_attr,
            ).set_placement((round(bx0 + 12.0, 2), round(ty_cur, 2)))
            ty_cur -= row_h
            for row in sec["schedule"]:
                dw_full = "YUKARI" if row["dir_up"] else "AŞAĞI"
                alt_txt = f" | Diğer kenar: {fmt_mm(row['alt_from_start'])} / {fmt_mm(row['alt_from_end'])}" if row["alt_from_start"] is not None else ""
                r_txt = (
                    f"B{row['index']}: Kenardan {fmt_mm(row['from_start'])} / Karşı {fmt_mm(row['from_end'])} mm"
                    f"  |  {dw_full} {format_angle_val(row['bend_angle'])}°"
                    f" (İç: {format_angle_val(row['inner_angle'])}°){alt_txt}"
                )
                msp.add_text(r_txt, height=round(sub_h * 0.88, 2), dxfattribs=disp_attr).set_placement(
                    (round(bx0 + 12.0, 2), round(ty_cur, 2))
                )
                ty_cur -= row_h

    os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)
    doc.saveas(target_path)
    return target_path
