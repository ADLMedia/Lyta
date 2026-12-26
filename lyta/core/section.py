"""
Lyta — Bükümlü plakalar için 1:1 kıvrılmış kesit (KESİT A-A), 3B delik projeksiyonu ve 3 görünüş hesabı.
"""
from __future__ import annotations

import math

from lyta.core.dstv import extract_plate_geometry
from lyta.core.models import BendLine, Hole, PartResult
from lyta.core.utils import fmt_mm, format_angle_val

MANY_BENDS = 8      # bundan çok bükümde (silindirik sac) çizimde yalnız büküm numarası yazılır


def _corner_arc(p_prev, p, p_next, r: float) -> list[tuple[float, float]]:
    """Köşeyi r yarıçaplı yayla yuvarlar; ortadaki nokta yayın ortasıdır. Kol yaya yetmiyorsa köşe keskin kalır."""
    ax, ay, bx, by = p_prev[0] - p[0], p_prev[1] - p[1], p_next[0] - p[0], p_next[1] - p[1]
    la, lb = math.hypot(ax, ay), math.hypot(bx, by)
    if r <= 0 or la < 1e-6 or lb < 1e-6:
        return [p]
    ax, ay, bx, by = ax / la, ay / la, bx / lb, by / lb
    turn = math.atan2(-ax * by + ay * bx, -ax * bx - ay * by)      # işaretli bükme açısı
    tan_len = r * math.tan(abs(turn) / 2.0)
    if abs(turn) < 1e-4 or tan_len > min(la, lb) * 0.999:
        return [p]
    side = math.copysign(1.0, turn)
    t0 = (p[0] + ax * tan_len, p[1] + ay * tan_len)
    cx, cy = t0[0] + side * ay * r, t0[1] - side * ax * r
    st = math.atan2(t0[1] - cy, t0[0] - cx)
    n = 2 * max(1, math.ceil(abs(math.degrees(turn)) / 15.0))
    return [
        (round(cx + r * math.cos(st + turn * i / n), 4), round(cy + r * math.sin(st + turn * i / n), 4))
        for i in range(n + 1)
    ]

def _scan_poly_span_x(poly: list[tuple[float, float]], y_q: float, fallback: tuple[float, float]) -> tuple[float, float]:
    """Kapalı dış konturun y = y_q yatay doğrusundaki (min_x, max_x) kesim aralığını döner."""
    hits: list[float] = []
    n = len(poly)
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        if (ay <= y_q < by) or (by <= y_q < ay):
            t = (y_q - ay) / (by - ay)
            hits.append(ax + t * (bx - ax))
    return (min(hits), max(hits)) if len(hits) >= 2 else fallback


def _scan_poly_span_y(poly: list[tuple[float, float]], x_q: float, fallback: tuple[float, float]) -> tuple[float, float]:
    """Kapalı dış konturun x = x_q düşey doğrusundaki (min_y, max_y) kesim aralığını döner."""
    hits: list[float] = []
    n = len(poly)
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        if (ax <= x_q < bx) or (bx <= x_q < ax):
            t = (x_q - ax) / (bx - ax)
            hits.append(ay + t * (by - ay))
    return (min(hits), max(hits)) if len(hits) >= 2 else fallback


def _offset_thick_chain(nodes: list[tuple[float, float]], ht: float) -> tuple[list[tuple[float, float]], list[tuple[float, float]], list[tuple[float, float]]]:
    """Merkez çizgi düğümlerinden çift cidarlı (et kalınlıklı) kapalı sac kesit poligonu üretir."""
    m = len(nodes) - 1
    dirs: list[tuple[float, float]] = []
    norms: list[tuple[float, float]] = []
    for k in range(m):
        dx = nodes[k + 1][0] - nodes[k][0]
        dy = nodes[k + 1][1] - nodes[k][1]
        L = max(math.hypot(dx, dy), 1e-6)
        ux, uy = dx / L, dy / L
        dirs.append((ux, uy))
        norms.append((-uy, ux))  # Sol (üst / lazer 'v') normali

    def _side_pts(sign: float) -> list[tuple[float, float]]:
        pts: list[tuple[float, float]] = [
            (nodes[0][0] + sign * ht * norms[0][0], nodes[0][1] + sign * ht * norms[0][1])
        ]
        for k in range(m - 1):
            px, py = nodes[k + 1]
            u0x, u0y = dirs[k]
            u1x, u1y = dirs[k + 1]
            p0x, p0y = px + sign * ht * norms[k][0], py + sign * ht * norms[k][1]
            p1x, p1y = px + sign * ht * norms[k + 1][0], py + sign * ht * norms[k + 1][1]
            det = u0x * u1y - u0y * u1x
            if abs(det) > 1e-3:
                dpx, dpy = p1x - p0x, p1y - p0y
                s_val = (dpx * u1y - dpy * u1x) / det
                lim = 2.8 * ht
                s_val = max(-lim, min(lim, s_val))
                pts.append((p0x + s_val * u0x, p0y + s_val * u0y))
            else:
                pts.append((p0x, p0y))
        pts.append((nodes[-1][0] + sign * ht * norms[-1][0], nodes[-1][1] + sign * ht * norms[-1][1]))
        return pts

    top_pts = _side_pts(1.0)
    bot_pts = _side_pts(-1.0)
    return top_pts, bot_pts, top_pts + list(reversed(bot_pts))


def compute_bend_section_data(res: PartResult, dim_mode: str = "OUTER") -> dict | None:
    """Abkant operatörü için büküm dayama ölçü zincirlerini ve 2B kıvrılmış sac kesitini hesaplar."""
    if not res.bend_info or not res.output_lines:
        return None
    bends_raw: list[BendLine] = res.bend_info.get("bends") or []
    if not bends_raw:
        return None
    outer_pts, _, _ = extract_plate_geometry(res.output_lines)
    if len(outer_pts) < 3:
        return None

    mode = "INNER" if dim_mode == "INNER" else "OUTER"
    xs = [pt[0] for pt in outer_pts]
    ys = [pt[1] for pt in outer_pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    pw, ph = max(x1 - x0, 1e-3), max(y1 - y0, 1e-3)
    t = max(float(res.thickness or 0.0), 1.0)

    b0 = bends_raw[0]
    if abs(b0.y2 - b0.y1) >= abs(b0.x2 - b0.x1):
        axis = "X"
        bend_len = round(ph, 2)
        sorted_bends = sorted(bends_raw, key=lambda b: (b.x1 + b.x2) / 2.0)
        b_coords = [round((b.x1 + b.x2) / 2.0, 2) for b in sorted_bends]
        eps = min(0.05, ph * 0.01)
        span_a = _scan_poly_span_x(outer_pts, y0 + eps, (x0, x1))  # Alt kenar
        span_b = _scan_poly_span_x(outer_pts, y1 - eps, (x0, x1))  # Üst kenar
        name_a, name_b = "Alt kenar", "Üst kenar"
        key_a, key_b = "bot", "top"
    else:
        axis = "Y"
        bend_len = round(pw, 2)
        sorted_bends = sorted(bends_raw, key=lambda b: (b.y1 + b.y2) / 2.0)
        b_coords = [round((b.y1 + b.y2) / 2.0, 2) for b in sorted_bends]
        eps = min(0.05, pw * 0.01)
        span_a = _scan_poly_span_y(outer_pts, x0 + eps, (y0, y1))  # Sol kenar
        span_b = _scan_poly_span_y(outer_pts, x1 - eps, (y0, y1))  # Sağ kenar
        name_a, name_b = "Sol kenar", "Sağ kenar"
        key_a, key_b = "left", "right"

    is_tapered = (abs(span_a[0] - span_b[0]) > 0.5) or (abs(span_a[1] - span_b[1]) > 0.5)

    def _make_chain(lo: float, hi: float, coords: list[float], lbl: str, ekey: str) -> dict:
        pts = [lo] + coords + [hi]
        segs = [round(max(0.0, pts[i + 1] - pts[i]), 2) for i in range(len(pts) - 1)]
        return {
            "label": lbl,
            "edge_key": ekey,
            "start": round(lo, 2),
            "end": round(hi, 2),
            "total": round(hi - lo, 2),
            "cuts": list(coords),
            "segments": segs,
        }

    chain_a = _make_chain(span_a[0], span_a[1], b_coords, name_a, key_a)
    chain_b = _make_chain(span_b[0], span_b[1], b_coords, name_b, key_b)
    if chain_b["total"] >= chain_a["total"]:
        primary_chain, secondary_chain = chain_b, (chain_a if is_tapered else None)
    else:
        primary_chain, secondary_chain = chain_a, (chain_b if is_tapered else None)

    schedule: list[dict] = []
    for idx, (b, bc) in enumerate(zip(sorted_bends, b_coords), 1):
        schedule.append({
            "index": idx,
            "coord": bc,
            "from_start": round(bc - primary_chain["start"], 2),
            "from_end": round(primary_chain["end"] - bc, 2),
            "alt_from_start": round(bc - secondary_chain["start"], 2) if secondary_chain else None,
            "alt_from_end": round(secondary_chain["end"] - bc, 2) if secondary_chain else None,
            "dir_up": b.angle >= 0,
            "raw_angle": round(b.angle, 2),
            "bend_angle": round(abs(b.angle), 2),
            "inner_angle": round(max(0.0, 180.0 - abs(b.angle)), 2),
            "radius": round(b.radius, 2),
            "bend_len": bend_len,
        })

    # Kıvrılmış 2B kesit geometrisi (gerçek merkez ekseni -> dış/iç yüzey teğet kaymalı ölçülendirme)
    bi = res.bend_info
    ht_true = t / 2.0
    if bi.get("source") == "L" and bi.get("leg_u") and bi.get("leg_v"):
        sh0 = ht_true * math.tan(math.radians(abs(sorted_bends[0].angle)) / 2.0)
        center_lens = [max(4.0, float(bi["leg_u"]) - sh0), max(4.0, float(bi["leg_v"]) - sh0)]
    else:
        # Kol dış boyu = açınımdaki boy + iki ucundaki düşüm payı; merkez çizgisi köşede t/2·tan(a/2) kısadır
        ends = [
            hb - ht_true * math.tan(math.radians(min(abs(b.angle), 170.0)) / 2.0)
            for hb, b in zip(bi.get("half_bds") or [0.0] * len(sorted_bends), sorted_bends)
        ]
        center_lens = [
            max(4.0, float(sv) + sum(ends[max(0, k - 1):k + 1]))
            for k, sv in enumerate(primary_chain["segments"])
        ]

    nodes_raw: list[tuple[float, float]] = [(0.0, 0.0)]
    seg_angles: list[float] = []
    cur_ang = 0.0
    for k, sl in enumerate(center_lens):
        seg_angles.append(cur_ang)
        nodes_raw.append((
            nodes_raw[-1][0] + sl * math.cos(cur_ang),
            nodes_raw[-1][1] + sl * math.sin(cur_ang),
        ))
        if k < len(sorted_bends):
            cur_ang += math.radians(sorted_bends[k].angle)

    base_idx = max(range(len(center_lens)), key=lambda i: center_lens[i])
    rot = -seg_angles[base_idx]
    cr, sr = math.cos(rot), math.sin(rot)
    nodes_rot = [(px * cr - py * sr, px * sr + py * cr) for px, py in nodes_raw]

    _, _, true_poly_env = _offset_thick_chain(nodes_rot, ht_true)
    env_w = round(max(pt[0] for pt in true_poly_env) - min(pt[0] for pt in true_poly_env), 2)
    env_h = round(max(pt[1] for pt in true_poly_env) - min(pt[1] for pt in true_poly_env), 2)

    m_seg = len(center_lens)

    def _build_section_geom(ht_use: float) -> dict:
        top_pts, bot_pts, thick_raw = _offset_thick_chain(nodes_rot, ht_use)
        s_min_x = min(pt[0] for pt in thick_raw)
        s_min_y = min(pt[1] for pt in thick_raw)

        nodes = [(round(px - s_min_x, 4), round(py - s_min_y, 4)) for px, py in nodes_rot]
        top_s = [(round(px - s_min_x, 4), round(py - s_min_y, 4)) for px, py in top_pts]
        bot_s = [(round(px - s_min_x, 4), round(py - s_min_y, 4)) for px, py in bot_pts]
        thick_poly = [(round(px - s_min_x, 4), round(py - s_min_y, 4)) for px, py in thick_raw]

        sec_w = max(pt[0] for pt in thick_poly)
        sec_h = max(pt[1] for pt in thick_poly)

        corners: list[dict] = []
        for k, b in enumerate(sorted_bends):
            p_prev, p_cur, p_next = nodes[k], nodes[k + 1], nodes[k + 2]
            v1x, v1y = p_prev[0] - p_cur[0], p_prev[1] - p_cur[1]
            v2x, v2y = p_next[0] - p_cur[0], p_next[1] - p_cur[1]
            l1 = max(math.hypot(v1x, v1y), 1e-6)
            l2 = max(math.hypot(v2x, v2y), 1e-6)
            bx, by = -(v1x / l1 + v2x / l2), -(v1y / l1 + v2y / l2)
            blen = math.hypot(bx, by)
            if blen < 1e-4:
                bx, by = 0.0, 1.0 if b.angle < 0 else -1.0
            else:
                bx, by = bx / blen, by / blen
            corners.append({
                "index": k + 1,
                "pt": p_cur,
                "out_dir": (round(bx, 4), round(by, 4)),
                "dir_up": b.angle >= 0,
                "bend_angle": round(abs(b.angle), 2),
                "inner_angle": round(max(0.0, 180.0 - abs(b.angle)), 2),
                "radius": round(b.radius, 2),
            })

        segments_info: list[dict] = []
        for k, sl in enumerate(center_lens):
            ax, ay = nodes[k]
            bx, by = nodes[k + 1]
            dx_s, dy_s = bx - ax, by - ay
            L_s = max(math.hypot(dx_s, dy_s), 1e-6)
            ux, uy = dx_s / L_s, dy_s / L_s
            nx_s, ny_s = -uy, ux

            ang_L = sorted_bends[k - 1].angle if k > 0 else None
            ang_R = sorted_bends[k].angle if k < m_seg - 1 else None
            dL = ht_true * math.tan(math.radians(abs(ang_L)) / 2.0) if ang_L is not None else 0.0
            dR = ht_true * math.tan(math.radians(abs(ang_R)) / 2.0) if ang_R is not None else 0.0
            outer_len = round(sl + dL + dR, 2)
            inner_len = round(max(0.0, sl - dL - dR), 2)

            dL_v = ht_use * math.tan(math.radians(abs(ang_L)) / 2.0) if ang_L is not None else 0.0
            dR_v = ht_use * math.tan(math.radians(abs(ang_R)) / 2.0) if ang_R is not None else 0.0
            ref_ang = ang_L if ang_L is not None else (ang_R if ang_R is not None else -90.0)
            outer_face_sign = -1.0 if ref_ang >= 0 else 1.0
            face_sign = outer_face_sign if mode == "OUTER" else -outer_face_sign

            if mode == "OUTER":
                s0_v, s1_v, seg_val = -dL_v, L_s + dR_v, outer_len
            else:
                s0_v = dL_v
                s1_v = max(s0_v + 1.0, L_s - dR_v)
                seg_val = inner_len

            dim_p1 = (
                round(ax + face_sign * ht_use * nx_s + s0_v * ux, 4),
                round(ay + face_sign * ht_use * ny_s + s0_v * uy, 4),
            )
            dim_p2 = (
                round(ax + face_sign * ht_use * nx_s + s1_v * ux, 4),
                round(ay + face_sign * ht_use * ny_s + s1_v * uy, 4),
            )
            segments_info.append({
                "mid": (round((ax + bx) / 2.0, 4), round((ay + by) / 2.0, 4)),
                "top_mid": (round((top_s[k][0] + top_s[k + 1][0]) / 2.0, 4), round((top_s[k][1] + top_s[k + 1][1]) / 2.0, 4)),
                "bot_mid": (round((bot_s[k][0] + bot_s[k + 1][0]) / 2.0, 4), round((bot_s[k][1] + bot_s[k + 1][1]) / 2.0, 4)),
                "normal": (round(nx_s, 4), round(ny_s, 4)),
                "face_sign": face_sign,
                "dim_p1": dim_p1,
                "dim_p2": dim_p2,
                "dim_normal": (round(face_sign * nx_s, 4), round(face_sign * ny_s, 4)),
                "length": seg_val,
                "outer_length": outer_len,
                "inner_length": inner_len,
                "is_base": k == base_idx,
            })

        anchor_frac = 0.72 if segments_info[base_idx]["face_sign"] > 0 else 0.5
        p_t0, p_t1 = top_s[base_idx], top_s[base_idx + 1]
        base_top_mid = (
            round(p_t0[0] + (p_t1[0] - p_t0[0]) * anchor_frac, 4),
            round(p_t0[1] + (p_t1[1] - p_t0[1]) * anchor_frac, 4),
        )
        # Gerçek radyüslü kenar: bükümün iç yüzünde r, dış yüzünde r + t
        top_arcs, bot_arcs = [], []
        for k, b in enumerate(sorted_bends):
            r_in = b.radius
            r_top, r_bot = (r_in, r_in + 2.0 * ht_use) if b.angle >= 0 else (r_in + 2.0 * ht_use, r_in)
            ta = _corner_arc(*top_s[k:k + 3], r_top if r_in > 0 else 0.0)
            ba = _corner_arc(*bot_s[k:k + 3], r_bot if r_in > 0 else 0.0)
            if len(ta) == 1 or len(ba) == 1:
                ta, ba = [top_s[k + 1]], [bot_s[k + 1]]
            top_arcs.append(ta)
            bot_arcs.append(ba)
        # Kısa kolda iki yay üst üste binerse ikisi de keskin bırakılır
        for k in range(1, len(sorted_bends)):
            for face, arcs in ((top_s, top_arcs), (bot_s, bot_arcs)):
                (x0_a, y0_a), (x1_a, y1_a) = face[k], face[k + 1]
                need = math.dist(face[k], arcs[k - 1][-1]) + math.dist(face[k + 1], arcs[k][0])
                if need > math.hypot(x1_a - x0_a, y1_a - y0_a) + 0.6:
                    top_arcs[k - 1], bot_arcs[k - 1] = [top_s[k]], [bot_s[k]]
                    top_arcs[k], bot_arcs[k] = [top_s[k + 1]], [bot_s[k + 1]]
        outline = [top_s[0], *(q for arc in top_arcs for q in arc), top_s[-1]]
        outline += [bot_s[-1], *(q for arc in reversed(bot_arcs) for q in reversed(arc)), bot_s[0]]

        return {
            "outline": outline,
            "top_arcs": top_arcs,
            "bot_arcs": bot_arcs,
            "many": len(sorted_bends) > MANY_BENDS,
            "nodes": nodes,
            "top_s": top_s,
            "bot_s": bot_s,
            "thick_poly": thick_poly,
            "ht": ht_use,
            "sec_w": round(sec_w, 4),
            "sec_h": round(sec_h, 4),
            "env_w": env_w,
            "env_h": env_h,
            "base_idx": base_idx,
            "top_face_anchor": base_top_mid,
            "corners": corners,
            "segments": segments_info,
        }

    ht_vis = max(ht_true, max(center_lens) * 0.006)
    section_1to1 = _build_section_geom(ht_true)
    section_vis = _build_section_geom(ht_vis)

    out_sec = {
        "axis": axis,
        "dim_mode": mode,
        "flat_approx": bool(bi.get("flat_approx")),
        "bd_zero": bool(bi.get("bd_zero") or (bi.get("source") == "L" and abs(float(bi.get("bd", 0.0))) < 1e-6)),
        "plate_x0": x0, "plate_y0": y0, "plate_x1": x1, "plate_y1": y1,
        "plate_w": round(pw, 2), "plate_h": round(ph, 2),
        "bend_len": bend_len,
        "t": t,
        "is_tapered": is_tapered,
        "primary_chain": primary_chain,
        "secondary_chain": secondary_chain,
        "schedule": schedule,
        "section": section_vis,
        "section_1to1": section_1to1,
    }
    holes_3d_info = _compute_section_holes_3d(res, out_sec)
    out_sec["holes_3d"] = holes_3d_info["holes"]
    out_sec["cut_z"] = holes_3d_info["cut_z"]
    out_sec["hole_summary"] = holes_3d_info["summary"]
    section_1to1["sec_holes"] = _project_holes_to_section_walls(section_1to1, holes_3d_info["holes"], holes_3d_info["cut_z"])
    section_vis["sec_holes"] = _project_holes_to_section_walls(section_vis, holes_3d_info["holes"], holes_3d_info["cut_z"])
    return out_sec

def _compute_section_holes_3d(res: PartResult, sec: dict) -> dict:
    """Bükümlü parçadaki tüm delik/slotları büküm düşümü bozulması olmadan gerçek 3B kol koordinatlarına çevirir."""
    bi = res.bend_info or {}
    sec1 = sec.get("section_1to1") or sec["section"]
    nodes: list[tuple[float, float]] = sec1["nodes"]
    m_seg = len(nodes) - 1
    L_b = max(float(sec["bend_len"]), 1.0)
    ht_true = max(float(sec["t"]), 1.0) / 2.0
    axis = sec["axis"]
    p_ch = sec["primary_chain"]
    cuts_rel = [c - p_ch["start"] for c in p_ch["cuts"]]
    seg_bounds = [0.0] + cuts_rel + [max(float(p_ch["total"]), 1.0)]
    x0, y0 = sec["plate_x0"], sec["plate_y0"]

    seg_lens = [
        max(math.hypot(nodes[k + 1][0] - nodes[k][0], nodes[k + 1][1] - nodes[k][1]), 1e-6)
        for k in range(m_seg)
    ]

    holes_out: list[dict] = []
    if bi.get("source") == "L" and bi.get("holes_3d"):
        leg_u = float(bi.get("leg_u", 0.0))
        for h3 in bi["holes_3d"]:
            d = float(h3["d"])
            r = d / 2.0
            ez = float(h3.get("ez", 0.0))
            es = float(h3.get("es", 0.0))
            is_slot = (abs(ez) > 1e-4 or abs(es) > 1e-4)
            z1 = float(h3["z"])
            z2 = z1 + ez
            s_heel = float(h3["s_heel"])
            if h3["face"] == "u":
                k = 0
                s_c = max(0.0, min(seg_lens[0], leg_u - s_heel))
            else:
                k = min(1, m_seg - 1)
                s_c = max(0.0, min(seg_lens[k], s_heel - ht_true))
            s1 = s_c - es / 2.0
            s2 = s_c + es / 2.0
            holes_out.append({
                "seg": k,
                "z1": z1, "z2": z2,
                "z_lo": min(z1, z2) - r, "z_hi": max(z1, z2) + r,
                "s1": s1, "s2": s2,
                "s_lo": min(s1, s2) - r, "s_hi": max(s1, s2) + r,
                "d": d, "is_slot": is_slot,
                "slot_len": round(math.hypot(ez, es) + d, 1) if is_slot else 0.0,
            })
    else:
        _, _, raw_holes = extract_plate_geometry(res.output_lines or [])
        half_bds = bi.get("half_bds") or []
        bends_raw = sorted(
            (bi.get("bends") or []),
            key=lambda b: ((b.x1 + b.x2) / 2.0 if axis == "X" else (b.y1 + b.y2) / 2.0),
        )
        for hl in raw_holes:
            r = hl.d / 2.0
            is_slot = (abs(hl.ex) > 1e-4 or abs(hl.ey) > 1e-4)
            if axis == "X":
                s_start, z1 = hl.x - p_ch["start"], hl.y - y0
                ds, dz = hl.ex, hl.ey
            else:
                s_start, z1 = hl.y - p_ch["start"], hl.x - x0
                ds, dz = hl.ey, hl.ex
            z2 = z1 + dz
            s_mid = s_start + ds / 2.0
            k = 0
            for j, cut_v in enumerate(cuts_rel):
                if s_mid >= cut_v:
                    k = j + 1
            k = max(0, min(k, m_seg - 1))
            dL = (
                half_bds[k - 1] - ht_true * math.tan(math.radians(min(abs(bends_raw[k - 1].angle), 170.0)) / 2.0)
                if 0 < k <= len(half_bds)
                else 0.0
            )
            s1 = (s_start - seg_bounds[k]) + dL
            s2 = s1 + ds
            holes_out.append({
                "seg": k,
                "z1": z1, "z2": z2,
                "z_lo": min(z1, z2) - r, "z_hi": max(z1, z2) + r,
                "s1": s1, "s2": s2,
                "s_lo": min(s1, s2) - r, "s_hi": max(s1, s2) + r,
                "d": hl.d, "is_slot": is_slot,
                "slot_len": round(math.hypot(dz, ds) + hl.d, 1) if is_slot else 0.0,
            })

    # A-A kesit düzlemi (cut_z): delik varsa L_b/2'ye en yakın delik merkezinden geçir!
    if holes_out:
        best_h = min(holes_out, key=lambda h: abs(((h["z1"] + h["z2"]) / 2.0) - L_b * 0.5))
        cut_z = round((best_h["z1"] + best_h["z2"]) / 2.0, 3)
    else:
        cut_z = round(L_b * 0.5, 3)

    # Delik özet etiketi (örn. "4× SLOT 14×24", "6× Ø18")
    summary_parts: list[str] = []
    if holes_out:
        groups: dict[str, int] = {}
        for h in holes_out:
            if h["is_slot"]:
                lbl = f"SLOT {fmt_mm(h['d'])}×{fmt_mm(h['slot_len'])}"
            else:
                lbl = f"Ø{fmt_mm(h['d'])}"
            groups[lbl] = groups.get(lbl, 0) + 1
        for lbl, cnt in groups.items():
            summary_parts.append(f"{cnt}× {lbl}")

    return {"holes": holes_out, "cut_z": cut_z, "summary": ", ".join(summary_parts)}


def _project_holes_to_section_walls(sec_g: dict, holes_3d: list[dict], cut_z: float) -> list[dict]:
    """Kesit profilindeki her kol (segment) için et kalınlığı içinden geçen delik duvarlarını hesaplar."""
    if not holes_3d:
        return []
    nodes = sec_g["nodes"]
    ht = float(sec_g.get("ht", 4.0))
    m_seg = len(nodes) - 1

    # Aynı koldaki aynı (s_lo, s_hi) deliklerini tekilleştir; biri bile kesiliyorsa is_cut=True
    merged: dict[tuple[int, float, float], dict] = {}
    for h in holes_3d:
        k = h["seg"]
        if not (0 <= k < m_seg):
            continue
        ax, ay = nodes[k]
        bx, by = nodes[k + 1]
        L_k = max(math.hypot(bx - ax, by - ay), 1e-6)
        s_lo = max(1.0, min(L_k - 1.0, h["s_lo"]))
        s_hi = max(1.0, min(L_k - 1.0, h["s_hi"]))
        if s_hi - s_lo < 1.0:
            continue
        is_cut = (h["z_lo"] - 0.5 <= cut_z <= h["z_hi"] + 0.5)
        key = (k, round(s_lo, 1), round(s_hi, 1))
        if key in merged:
            merged[key]["is_cut"] = merged[key]["is_cut"] or is_cut
        else:
            ux, uy = (bx - ax) / L_k, (by - ay) / L_k
            nx, ny = -uy, ux
            s_mid = (s_lo + s_hi) / 2.0
            ext_c = max(ht * 0.9, 3.5)
            merged[key] = {
                "seg": k,
                "s_lo": s_lo,
                "s_hi": s_hi,
                "is_cut": is_cut,
                "label": f"SLOT {fmt_mm(h['d'])}×{fmt_mm(h['slot_len'])}" if h["is_slot"] else f"Ø{fmt_mm(h['d'])}",
                "lo_top": (round(ax + s_lo * ux + ht * nx, 4), round(ay + s_lo * uy + ht * ny, 4)),
                "lo_bot": (round(ax + s_lo * ux - ht * nx, 4), round(ay + s_lo * uy - ht * ny, 4)),
                "hi_top": (round(ax + s_hi * ux + ht * nx, 4), round(ay + s_hi * uy + ht * ny, 4)),
                "hi_bot": (round(ax + s_hi * ux - ht * nx, 4), round(ay + s_hi * uy - ht * ny, 4)),
                "cl_top": (round(ax + s_mid * ux + (ht + ext_c) * nx, 4), round(ay + s_mid * uy + (ht + ext_c) * ny, 4)),
                "cl_bot": (round(ax + s_mid * ux - (ht + ext_c) * nx, 4), round(ay + s_mid * uy - (ht + ext_c) * ny, 4)),
            }
    return list(merged.values())


def compute_section_solid_quads(sec_g: dict) -> list[list[tuple[float, float]]]:
    """Kesit A-A içindeki dolu çelik bölgelerini (kesilen delikler hariç) ayrık kapalı dörtgenler olarak döner.

    Hem DXF 45° ANSI31 HATCH taramasında hem de PDF/önizleme 45° tarama çiziminde kullanılır.
    Köşe gönyeleriyle (miter) çakışma veya boşluk oluşmaz.
    """
    nodes = sec_g.get("nodes") or []
    top_s = sec_g.get("top_s") or []
    bot_s = sec_g.get("bot_s") or []
    m_seg = len(nodes) - 1
    if m_seg < 1 or len(top_s) < m_seg + 1 or len(bot_s) < m_seg + 1:
        tp = sec_g.get("thick_poly") or []
        return [tp] if len(tp) >= 3 else []

    sec_holes: list[dict] = sec_g.get("sec_holes") or []
    cut_by_seg: dict[int, list[tuple[float, float]]] = {}
    for sh in sec_holes:
        if sh.get("is_cut"):
            cut_by_seg.setdefault(int(sh["seg"]), []).append((float(sh["s_lo"]), float(sh["s_hi"])))

    top_arcs, bot_arcs = sec_g.get("top_arcs") or [], sec_g.get("bot_arcs") or []

    def _rounded(quad: list, k: int) -> list:
        """Kolun köşe noktalarını, köşe yayının bu kola düşen yarısıyla değiştirir."""
        out: list[tuple[float, float]] = []
        for q in quad:
            for face, arcs, rev in ((bot_s, bot_arcs, False), (top_s, top_arcs, True)):
                if k > 0 and k - 1 < len(arcs) and q == face[k]:
                    half = arcs[k - 1][len(arcs[k - 1]) // 2:]
                elif k < len(arcs) and q == face[k + 1]:
                    half = arcs[k][:len(arcs[k]) // 2 + 1]
                else:
                    continue
                out += reversed(half) if rev else half
                break
            else:
                out.append(q)
        return out

    quads: list[list[tuple[float, float]]] = []
    for k in range(m_seg):
        ax, ay = nodes[k]
        bx, by = nodes[k + 1]
        L_k = max(math.hypot(bx - ax, by - ay), 1e-6)
        ux, uy = (bx - ax) / L_k, (by - ay) / L_k
        nx, ny = -uy, ux

        raw_cuts = sorted(cut_by_seg.get(k, []))
        if not raw_cuts:
            quads.append(_rounded([bot_s[k], bot_s[k + 1], top_s[k + 1], top_s[k]], k))
            continue

        # Kesilen delik aralıklarını birleştir
        merged_iv: list[tuple[float, float]] = []
        for lo, hi in raw_cuts:
            if merged_iv and lo <= merged_iv[-1][1] + 0.4:
                merged_iv[-1] = (merged_iv[-1][0], max(merged_iv[-1][1], hi))
            else:
                merged_iv.append((lo, hi))

        t0_top = (top_s[k][0] - ax) * ux + (top_s[k][1] - ay) * uy
        t1_top = (top_s[k + 1][0] - ax) * ux + (top_s[k + 1][1] - ay) * uy
        t0_bot = (bot_s[k][0] - ax) * ux + (bot_s[k][1] - ay) * uy
        t1_bot = (bot_s[k + 1][0] - ax) * ux + (bot_s[k + 1][1] - ay) * uy
        safe_lo = max(t0_top, t0_bot) + 0.15
        safe_hi = min(t1_top, t1_bot) - 0.15

        clamped: list[tuple[float, float]] = []
        for lo, hi in merged_iv:
            c_lo = max(safe_lo, min(safe_hi, lo))
            c_hi = max(c_lo, min(safe_hi, hi))
            if c_hi > c_lo + 0.2:
                clamped.append((c_lo, c_hi))

        if not clamped:
            quads.append(_rounded([bot_s[k], bot_s[k + 1], top_s[k + 1], top_s[k]], k))
            continue

        ht_top = abs((top_s[k][0] - ax) * nx + (top_s[k][1] - ay) * ny)
        ht_bot = abs((bot_s[k][0] - ax) * nx + (bot_s[k][1] - ay) * ny)
        ht_k = (ht_top + ht_bot) / 2.0

        def _pt_top(sv: float) -> tuple[float, float]:
            return (round(ax + sv * ux + ht_k * nx, 4), round(ay + sv * uy + ht_k * ny, 4))

        def _pt_bot(sv: float) -> tuple[float, float]:
            return (round(ax + sv * ux - ht_k * nx, 4), round(ay + sv * uy - ht_k * ny, 4))

        cur_bot, cur_top = bot_s[k], top_s[k]
        for c_lo, c_hi in clamped:
            lo_bot, lo_top = _pt_bot(c_lo), _pt_top(c_lo)
            if math.hypot(lo_bot[0] - cur_bot[0], lo_bot[1] - cur_bot[1]) > 0.2 or math.hypot(
                lo_top[0] - cur_top[0], lo_top[1] - cur_top[1]
            ) > 0.2:
                quads.append(_rounded([cur_bot, lo_bot, lo_top, cur_top], k))
            cur_bot, cur_top = _pt_bot(c_hi), _pt_top(c_hi)

        if math.hypot(bot_s[k + 1][0] - cur_bot[0], bot_s[k + 1][1] - cur_bot[1]) > 0.2 or math.hypot(
            top_s[k + 1][0] - cur_top[0], top_s[k + 1][1] - cur_top[1]
        ) > 0.2:
            quads.append(_rounded([cur_bot, bot_s[k + 1], top_s[k + 1], cur_top], k))

    return quads


def compute_bent_3views_data(
    res: PartResult, dim_mode: str = "OUTER", projection: str = "FIRST_ANGLE"
) -> dict | None:
    """Bükümlü parça için 1:1 ölçekli 3 ortografik görünüş (Üst, Ön, Kesit A-A), gerçek et kalınlığı ve delik verisini hesaplar."""
    sec = compute_bend_section_data(res, dim_mode=dim_mode)
    if not sec or not res.output_lines:
        return None
    sec1 = sec.get("section_1to1") or sec["section"]
    sec_w = max(float(sec1["sec_w"]), 1.0)
    sec_h = max(float(sec1["sec_h"]), 1.0)
    L_b = max(float(sec["bend_len"]), 1.0)
    t = max(float(sec["t"]), 1.0)
    ht_true = t / 2.0
    nodes: list[tuple[float, float]] = sec1["nodes"]
    thick_poly: list[tuple[float, float]] = sec1["thick_poly"]
    m_seg = len(nodes) - 1

    seg_dirs: list[tuple[float, float]] = []
    for k in range(m_seg):
        dx_k = nodes[k + 1][0] - nodes[k][0]
        dy_k = nodes[k + 1][1] - nodes[k][1]
        lk = max(math.hypot(dx_k, dy_k), 1e-6)
        seg_dirs.append((dx_k / lk, dy_k / lk))

    p_ch = sec["primary_chain"]
    cuts_rel = [c - p_ch["start"] for c in p_ch["cuts"]]
    seg_bounds = [0.0] + cuts_rel + [max(float(p_ch["total"]), 1.0)]

    def _map_flat_s_to_u(s_val: float) -> float:
        k = 0
        for j, cut_v in enumerate(cuts_rel):
            if s_val >= cut_v:
                k = j + 1
        k = max(0, min(k, m_seg - 1))
        lo_k, hi_k = seg_bounds[k], seg_bounds[k + 1]
        frac = (s_val - lo_k) / max(hi_k - lo_k, 1e-6)
        u = nodes[k][0] + frac * (nodes[k + 1][0] - nodes[k][0])
        return max(0.0, min(sec_w, u))

    # Üst görünüş (L_b x sec_w) dış konturu
    if sec["is_tapered"] and sec["secondary_chain"]:
        s_ch = sec["secondary_chain"]
        p_is_end = (p_ch["edge_key"] in ("top", "right"))
        lo_a = s_ch["start"] - p_ch["start"]
        hi_a = s_ch["end"] - p_ch["start"]
        u_a0, u_a1 = _map_flat_s_to_u(lo_a), _map_flat_s_to_u(hi_a)
        u_lo_s, u_hi_s = min(u_a0, u_a1), max(u_a0, u_a1)
        if p_is_end:
            top_outline = [(0.0, u_lo_s), (L_b, 0.0), (L_b, sec_w), (0.0, u_hi_s)]
        else:
            top_outline = [(0.0, 0.0), (L_b, u_lo_s), (L_b, u_hi_s), (0.0, sec_w)]
    else:
        top_outline = [(0.0, 0.0), (L_b, 0.0), (L_b, sec_w), (0.0, sec_w)]

    front_outline = [(0.0, 0.0), (L_b, 0.0), (L_b, sec_h), (0.0, sec_h)]

    # YALNIZCA gerçek fiziksel thick_poly yüzey köşeleri (ASLA t/2 merkez çizgisi değil!)
    def _classify_proj_edges(axis_idx: int, bound_hi: float) -> tuple[list[float], list[float]]:
        """axis_idx=0 -> Üst Görünüş (u kenarları, v yüksekliği görünürlük); axis_idx=1 -> Ön Görünüş (v kenarları)."""
        other_idx = 1 - axis_idx
        max_other = max(pt[other_idx] for pt in thick_poly)
        # Her fiziksel köşe koordinatını grupla
        groups: list[list[tuple[float, float]]] = []
        for pt in sorted(thick_poly, key=lambda p: p[axis_idx]):
            val = pt[axis_idx]
            if val <= 0.8 or val >= bound_hi - 0.8:
                continue
            if not groups or abs(val - groups[-1][0][axis_idx]) > 0.8:
                groups.append([pt])
            else:
                groups[-1].append(pt)
        vis_edges: list[float] = []
        hid_edges: list[float] = []
        for grp in groups:
            c_val = round(sum(p[axis_idx] for p in grp) / len(grp), 3)
            # Üst yüzeydeki / en yüksek köşe görünür, alttaki gizli
            if max(p[other_idx] for p in grp) >= max_other - 0.8:
                vis_edges.append(c_val)
            else:
                hid_edges.append(c_val)
        return vis_edges, hid_edges

    top_vis_u, top_hid_u = _classify_proj_edges(0, sec_w)
    front_vis_v, front_hid_v = _classify_proj_edges(1, sec_h)

    # Bozulmasız 3B delik/slotları Üst ve Ön görünüşlere projekte et
    top_holes: list[dict] = []       # Üst görünüşte yüzeye dik (gerçek daire/slot)
    top_wall_holes: list[dict] = []  # Üst görünüşte flanş kalınlığından geçen (gizli çizgi)
    front_holes: list[dict] = []     # Ön görünüşte yüzeye dik (gerçek daire/slot)
    front_wall_holes: list[dict] = []  # Ön görünüşte yatay sac kalınlığından geçen (gizli çizgi)

    for h in sec.get("holes_3d") or []:
        k = h["seg"]
        if not (0 <= k < m_seg):
            continue
        ax, ay = nodes[k]
        ux_k, uy_k = seg_dirs[k]
        u1, v1 = ax + h["s1"] * ux_k, ay + h["s1"] * uy_k
        u2, v2 = ax + h["s2"] * ux_k, ay + h["s2"] * uy_k
        z1, z2 = h["z1"], h["z2"]
        r = h["d"] / 2.0

        if abs(ux_k) >= 0.35:
            top_holes.append({
                "x": z1, "y": u1, "d": h["d"],
                "ex": (z2 - z1) if h["is_slot"] else 0.0,
                "ey": (u2 - u1) if h["is_slot"] else 0.0,
            })
            # Aynı delik Ön Görünüşte o kolun et kalınlığı (v - ht .. v + ht) boyunca gizli çizgi olarak görünür!
            v_mid = (v1 + v2) / 2.0
            front_wall_holes.append({
                "z_lo": min(z1, z2) - r,
                "z_hi": max(z1, z2) + r,
                "z_mid": (z1 + z2) / 2.0,
                "w_lo": max(0.0, v_mid - ht_true),
                "w_hi": min(sec_h, v_mid + ht_true),
            })
        else:
            u_mid = (u1 + u2) / 2.0
            top_wall_holes.append({
                "z_lo": min(z1, z2) - r,
                "z_hi": max(z1, z2) + r,
                "z_mid": (z1 + z2) / 2.0,
                "w_lo": max(0.0, u_mid - ht_true),
                "w_hi": min(sec_w, u_mid + ht_true),
            })

        if abs(uy_k) >= 0.35:
            front_holes.append({
                "x": z1, "y": v1, "d": h["d"],
                "ex": (z2 - z1) if h["is_slot"] else 0.0,
                "ey": (v2 - v1) if h["is_slot"] else 0.0,
            })

    # 1:1 görünüş yerleşim ölçüleri
    th = max(6.0, min(26.0, max(L_b, sec_w, sec_h) * 0.022))
    sec_th = max(5.0, min(18.0, max(sec_w, sec_h) * 0.045))
    left_m = th * 4.8 + 14.0
    bot_m = th * 4.6 + 14.0
    v_gap = max(th * 6.5, 45.0)
    h_gap = max(th * 6.0, sec_th * 17.5, 95.0)
    ext_cut = max(th * 2.0, 18.0)
    top_m = ext_cut + th * 3.8 + 14.0
    right_m = max(sec_th * 19.0, 95.0)

    views_h = sec_h + v_gap + sec_w
    sec_block_h = sec_h + max(sec_th * 12.0, 72.0)
    total_w = left_m + L_b + h_gap + sec_w + right_m
    total_h = bot_m + max(views_h, sec_block_h) + top_m

    return {
        "sec": sec,
        "sec1": sec1,
        "bend_len": L_b,
        "sec_w": sec_w,
        "sec_h": sec_h,
        "t": t,
        "dim_mode": sec["dim_mode"],
        "projection": projection,
        "cut_z": sec["cut_z"],
        "hole_summary": sec.get("hole_summary", ""),
        "top_outline": top_outline,
        "front_outline": front_outline,
        "top_vis_u": top_vis_u,
        "top_hid_u": top_hid_u,
        "front_vis_v": front_vis_v,
        "front_hid_v": front_hid_v,
        "top_holes": top_holes,
        "top_wall_holes": top_wall_holes,
        "front_holes": front_holes,
        "front_wall_holes": front_wall_holes,
        "th": th,
        "sec_th": sec_th,
        "left_m": left_m,
        "bot_m": bot_m,
        "v_gap": v_gap,
        "h_gap": h_gap,
        "top_m": top_m,
        "right_m": right_m,
        "total_w": total_w,
        "total_h": total_h,
    }
