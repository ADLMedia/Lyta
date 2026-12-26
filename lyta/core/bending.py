"""
Lyta — Sac büküm matematiği (DIN 6935 / K-faktörü / kalınlık katsayısı) ve L / KA açınım çözücüsü.
"""
from __future__ import annotations

import math

from lyta.core.config import PartOverride, Settings
from lyta.core.dstv import (
    BO_RE,
    COORD_LINE_RE,
    F_CODE,
    F_HEIGHT,
    F_LENGTH,
    F_MATERIAL,
    F_PROFILE,
    F_RADIUS,
    F_TF,
    F_TW,
    F_WIDTH,
    NUM_RE,
    Nc1,
    _ak_rect,
    extract_plate_geometry,
    map_material,
    parse_contours,
    parse_data_line,
    rect_extents,
)
from lyta.core.marking import (
    _point_to_segment_dist,
    build_dashed_segments,
    build_dashed_segments_2d,
)
from lyta.core.models import BendLine, Hole
from lyta.core.utils import fmt_mm, format_angle_val
from lyta.i18n import t as tr

def din6935_k(r: float, t: float) -> float:
    """DIN 6935 düzeltme faktörü -> K-faktörü (nötr eksen oranı, 0..0.5)."""
    if t <= 0:
        return 0.5
    ratio = r / t
    if ratio <= 0:
        return 0.3
    if ratio > 5:
        return 0.5
    return max(0.0, min(0.5, (0.65 + 0.5 * math.log10(ratio)) / 2.0))


def bend_params(t: float, r_file: float, s: Settings) -> tuple[float, float, float, str]:
    """
    90° büküm için hesap parametreleri:
    Dönen: (BD mm, kullanılan iç radyüs r, nötr eksen yay boyu ba, açıklama)
    """
    r = r_file if (s.radius_from_file and r_file > 0) else s.inner_radius
    if s.bend_method == "SHARP" and s.apply_bend_deduction:
        # Radyüs yok sayılır: orta çizgi köşeye kadar düz gider (Tekla'nın keskin bükümüyle aynı), BD = t
        return t, 0.0, (math.pi / 2.0) * (r + din6935_k(r, t) * t), tr("core.bd_sharp", s.language)
    if not s.apply_bend_deduction:
        k_phys = s.k_factor if s.bend_method == "KFACTOR" else din6935_k(r, t)
        ba_phys = (math.pi / 2.0) * (r + k_phys * t)
        return 0.0, r, ba_phys, tr("core.bd_off", s.language)
    if s.bend_method == "TFACTOR":
        bd = s.t_factor * t
        ba = max(0.0, 2.0 * (r + t) - bd)
        return bd, r, ba, f"{s.t_factor:g}×t"
    if s.bend_method == "KFACTOR":
        k = s.k_factor
        label = f"K={k:g}, r={r:g}"
    else:
        k = din6935_k(r, t)
        label = f"DIN 6935 K={k:.3f}, r={r:g}"
    ba = (math.pi / 2.0) * (r + k * t)
    bd = 2.0 * (r + t) - ba
    return bd, r, ba, label


def shown_radius(r_file: float, t: float, s: Settings) -> float:
    """Kesitte çizilecek iç radyüs. Kullanıcı radyüse dayalı bir hesap seçmediyse köşe keskindir."""
    if r_file > 5.0 * t:
        return r_file       # silindirik sac: yuvarlaklık parçanın kendi biçimidir
    if not s.apply_bend_deduction or s.bend_method not in ("DIN6935", "KFACTOR"):
        return 0.0
    return r_file if s.radius_from_file else s.inner_radius


def bend_deduction(t: float, r_file: float, s: Settings) -> tuple[float, str]:
    """90° büküm için büküm düşümü (BD): Açınım = A + B - BD. Dönen: (BD mm, açıklama)."""
    bd, _, _, label = bend_params(t, r_file, s)
    return bd, label

def ka_half_deduction(t: float, angle: float, r: float) -> float:
    """Tekla'nın kendi açınımında bir büküm çizgisinin iki yanından eksilen boy (dış ölçü - açınım, tek taraf).

    Tekla nötr ekseni sacın ortasında kabul eder: köşe keskinse eksen köşeye kadar düz gider,
    KA satırında iç radyüs varsa eksen o yayı izler.
    """
    a = math.radians(min(abs(angle), 170.0))
    if r <= 0:
        return t / 2.0 * math.tan(a / 2.0)
    return (r + t) * math.tan(a / 2.0) - a / 2.0 * (r + t / 2.0)


def _method_deduction(t: float, angle: float, r: float, s: Settings) -> float:
    """Seçili yöntemle, verilen açıdaki bir bükümün toplam düşümü (dış ölçüler köşe kesişimine göre)."""
    a = math.radians(min(abs(angle), 170.0))
    if s.bend_method in ("TFACTOR", "SHARP"):
        return (s.t_factor if s.bend_method == "TFACTOR" else 1.0) * t * math.tan(a / 2.0)
    k = s.k_factor if s.bend_method == "KFACTOR" else din6935_k(r, t)
    return 2.0 * (r + t) * math.tan(a / 2.0) - a * (r + k * t)


def unfold_l(nc: Nc1, s: Settings, ov: PartOverride | None = None) -> tuple[list[str] | None, dict | None, str]:
    """
    L bükümlü plakayı tek parça düz sac ('B') açınımına çevirir.
    Dönen: (yeni satırlar | None, büküm bilgisi, hata/uyarı mesajı)

    Açınım düzeni (Y ekseni = sac genişliği):
        y = 0 ............ u kolunun ucu
        y = b - BD/2 ..... büküm ekseni
        y = W ............ v kolunun ucu          (W = a + b - BD)
    Her AK bloğunun ilk satırındaki X bayrağından köşe/topuk referansı otomatik okunur.
    """
    ov = ov or PartOverride()
    lang = s.language
    a, b = nc.getf(F_HEIGHT), nc.getf(F_WIDTH)   # v kolu, u kolu (dış ölçü)
    t = nc.getf(F_TF) or nc.getf(F_TW)
    r_file = nc.getf(F_RADIUS)
    if a <= 0 or b <= 0 or t <= 0:
        return None, None, tr("core.err_dims", lang)

    blocks = nc.blocks()
    unsupported = sorted({tag for tag, _ in blocks if tag not in ("AK", "BO", "EN")})
    if unsupported:
        return None, None, tr("core.err_blocks", lang, blocks=", ".join(unsupported))

    rects: dict[str, tuple] = {}
    heel_flags: dict[str, str] = {}
    for tag, bl in blocks:
        if tag != "AK":
            continue
        face, first_toks = parse_data_line(bl[0]) if bl else (None, [])
        ext = rect_extents(bl)
        if face is None or ext is None:
            return None, None, tr("core.err_rect", lang)
        rects[face] = ext
        flag0 = first_toks[0][1].lower() if first_toks else ""
        if flag0 in ("u", "o"):
            heel_flags[face] = flag0
        else:
            heel_flags[face] = "u" if face == "v" else "o"

    if "v" not in rects or "u" not in rects:
        return None, None, tr("core.err_faces", lang)
    xv0, xv1 = rects["v"][0], rects["v"][1]
    xu0, xu1 = rects["u"][0], rects["u"][1]
    if abs(xv0 - xu0) > 0.01 or abs(xv1 - xu1) > 0.01:
        return None, None, tr("core.err_len", lang)

    bd_calc, r_used, ba_calc, bd_label = bend_params(t, r_file, s)
    if s.bend_method == "TFACTOR" or not s.apply_bend_deduction:
        r_draw = 0.0
    else:
        r_draw = r_used
    if ov.bd_mm is not None:
        bd = float(ov.bd_mm)
        if abs(bd) < 1e-6:
            bd = 0.0
            bd_label = tr("core.bd_off", lang)
        else:
            bd_label = tr("core.bd_manual", lang)
        bd_source = tr("core.src_part", lang)
    else:
        bd = bd_calc
        bd_source = tr("core.src_global", lang)

    w = round(a + b - bd, 2)
    y_bend = round(b - bd / 2.0, 2)

    min_clear = (r_used + 0.75 * t) if s.bend_method == "TFACTOR" else ((ba_calc / 2.0) + t)

    bo_lines: list[str] = []
    holes: list[Hole] = []
    holes_3d: list[dict] = []
    hole_clears: list[tuple[float, float]] = []  # (aktif clear, flip edilmiş karşı clear)

    for tag, bl in blocks:
        if tag != "BO":
            continue
        for l in bl:
            m = BO_RE.match(l)
            if not m:
                return None, None, tr("core.err_hole_parse", lang, line=l.strip())
            ws0, face, ws1, xs, xflag, ws2, ys, yflag, rest = m.groups()
            if face not in ("v", "u"):
                return None, None, tr("core.err_hole_face", lang, face=face)
            x, y = float(xs), float(ys)
            rest_toks = [(float(v), fl) for v, fl in NUM_RE.findall(rest)]
            d = rest_toks[0][0] if rest_toks else 0.0
            ex = ey = 0.0
            if len(rest_toks) >= 5 and rest_toks[1][1] == "l":
                ex, ey = rest_toks[2][0], rest_toks[3][0]

            leg = a if face == "v" else b
            xf = xflag.lower()
            # Tekla u yüzünün konturunu 'o' ile başlatsa da delik Y'sini iki yüzde de
            # 'u' bayrağıyla topuktan (büküm köşesinden) verir; kontur bayrağı ölçüt değildir.
            from_heel = xf != "o"

            c_heel = (y + ey / 2.0) if from_heel else (leg - y - ey / 2.0)
            c_cur = (leg - c_heel) if ov.flip else c_heel
            c_alt = c_heel if ov.flip else (leg - c_heel)

            if face == "v":
                cy_cur = (b - bd) + c_cur
                cy_alt = (b - bd) + c_alt
            else:
                cy_cur = b - c_cur
                cy_alt = b - c_alt

            ny = round(cy_cur - ey / 2.0, 2)
            clear_cur = abs(cy_cur - y_bend) - d / 2.0 - ey / 2.0
            clear_alt = abs(cy_alt - y_bend) - d / 2.0 - ey / 2.0
            hole_clears.append((clear_cur, clear_alt))

            ytxt = f"{ny:.2f}".rjust(len(ws2) + len(ys))
            bo_lines.append(f"{ws0}v{ws1}{xs}s{ytxt}{yflag}{rest}{nc.eol}")
            holes.append(Hole(x, ny, d, ex, ey))
            holes_3d.append({
                "face": face,
                "z": round(x - xv0, 3),
                "s_heel": round(c_cur, 3),
                "d": d,
                "ez": ex,
                "es": ey,
            })

    warn_indices = [i for i, (cc, _) in enumerate(hole_clears) if cc < min_clear - 1e-6]
    warnings: list[str] = []
    if warn_indices:
        alt_safe = all(ca >= min_clear - 1e-6 for _, ca in hole_clears)
        if alt_safe:
            warnings.append(tr("core.warn_hole_flip", lang))
        else:
            min_c = min(hole_clears[i][0] for i in warn_indices)
            warnings.append(tr("core.warn_hole_near", lang, mm=f"{min_c:.1f}"))

    # Başlığı düz sac olarak yeniden yaz
    nc.set(F_CODE, "  B")
    nc.set(F_LENGTH, f"{xv1 - xv0:10.2f}")
    nc.set(F_HEIGHT, f"{w:10.2f}")
    nc.set(F_WIDTH, f"{t:10.2f}")
    nc.set(F_TF, f"{t:10.2f}")
    nc.set(F_TW, f"{t:10.2f}")
    nc.set(F_RADIUS, f"{0.0:10.2f}")

    eol = nc.eol
    body = _ak_rect(xv0, xv1, w, eol)
    if bo_lines:
        body += ["BO" + eol] + bo_lines

    bend_segments: list[tuple[float, float]] = []
    if s.bend_line == "KO_DASH":
        bend_segments = build_dashed_segments(xv0, xv1, s.bend_dash_len, s.bend_gap_len)
        for sx, ex in bend_segments:
            body += [
                "KO" + eol,
                f"  v{sx:11.2f}u{y_bend:10.2f}{0.0:11.2f}{eol}",
                f"   {ex:11.2f} {y_bend:10.2f}{0.0:11.2f}{eol}",
            ]
    elif s.bend_line == "KO":
        bend_segments = [(xv0, xv1)]
        body += [
            "KO" + eol,
            f"  v{xv0:11.2f}u{y_bend:10.2f}{0.0:11.2f}{eol}",
            f"   {xv1:11.2f} {y_bend:10.2f}{0.0:11.2f}{eol}",
        ]
    elif s.bend_line == "KA":
        bend_segments = [(xv0, xv1)]
        body += [
            "KA" + eol,
            f"{xv0:11.2f}{y_bend:10.2f}{xv1:11.2f}{y_bend:11.2f}{90.0:11.2f}{r_draw:11.2f}{eol}",
        ]
    body.append("EN" + eol)
    new_lines = nc.lines[: nc.body_start] + body

    bends_2d = [
        BendLine(
            x1=round(xv0, 2),
            y1=y_bend,
            x2=round(xv1, 2),
            y2=y_bend,
            angle=90.0,
            radius=r_draw,
            segments=[((sx, y_bend), (ex, y_bend)) for sx, ex in bend_segments],
        )
    ]

    info = {
        "source": "L",
        "a": a, "b": b, "leg_v": a, "leg_u": b, "t": t,
        "r": r_draw, "bd": round(bd, 2), "bd_label": bd_label, "bd_source": bd_source,
        # Radyüssüz hesabın boyu gerçek bükümde uzun kalır; föy bunu uyarıyla gösterir
        "flat_approx": s.bend_method == "SHARP" and s.apply_bend_deduction and ov.bd_mm is None,
        "w": w, "y_bend": y_bend, "length": xv1 - xv0,
        "holes": holes, "holes_3d": holes_3d, "heel_flags": heel_flags,
        "flipped": bool(ov.flip), "warnings": warnings,
        "warn_hole_indices": warn_indices,
        "bend_segments": bend_segments,
        "bend_line_mode": s.bend_line,
        "bends": bends_2d,
    }
    return new_lines, info, ""


def parse_ka_blocks(nc: Nc1) -> list[BendLine]:
    """Düz/açınımlı NC1 içindeki Tekla KA (büküm çizgisi + açı) bloklarını okur."""
    bends: list[BendLine] = []
    for tag, bl in nc.blocks():
        if tag != "KA":
            continue
        for l in bl:
            _, toks = parse_data_line(l)
            vals = [v for v, _ in toks]
            if len(vals) < 5:
                continue
            x1, y1, x2, y2, ang = vals[0], vals[1], vals[2], vals[3], vals[4]
            rad = vals[5] if len(vals) >= 6 else 0.0
            if math.hypot(x2 - x1, y2 - y1) > 0.1:
                bends.append(BendLine(x1, y1, x2, y2, ang, rad))
    return bends

def process_ka_plate(
    nc: Nc1, s: Settings, ka_bends: list[BendLine], ov: PartOverride | None = None
) -> tuple[list[str], dict]:
    """Tekla tarafından açınımı yapılmış KA bloklu bükümlü plakayı işler."""
    ov = ov or PartOverride()
    lang = s.language
    t = nc.getf(F_TF) or nc.getf(F_WIDTH)
    length, width = nc.getf(F_LENGTH), nc.getf(F_HEIGHT)
    eol = nc.eol

    if ov.bd_mm is not None:
        bd_source = tr("core.src_part", lang)
    else:
        bd_source = tr("core.src_global", lang)

    b0 = ka_bends[0]
    axis = "X" if abs(b0.y2 - b0.y1) >= abs(b0.x2 - b0.x1) else "Y"
    if axis == "X":
        sorted_raw = sorted(ka_bends, key=lambda b: (b.x1 + b.x2) / 2.0)
        b_coords_raw = [(b.x1 + b.x2) / 2.0 for b in sorted_raw]
    else:
        sorted_raw = sorted(ka_bends, key=lambda b: (b.y1 + b.y2) / 2.0)
        b_coords_raw = [(b.y1 + b.y2) / 2.0 for b in sorted_raw]

    # Tekla'nın düştüğü pay ile istenen pay arasındaki fark, her büküm çizgisinin iki yanına eşit dağıtılır
    tekla_bd = [2.0 * ka_half_deduction(t, b.angle, b.radius) for b in sorted_raw]
    bd_auto = round(sum(tekla_bd), 2)
    r_used = [shown_radius(b.radius, t, s) for b in sorted_raw]
    if ov.bd_mm is not None:
        want = [float(ov.bd_mm) * v / max(sum(tekla_bd), 1e-9) for v in tekla_bd]
        bd_label = tr("core.bd_manual", lang)
    elif not s.apply_bend_deduction:
        want = [0.0] * len(tekla_bd)
        bd_label = tr("core.bd_off", lang)
    elif s.recalc_ka:
        r_used = [b.radius if (s.radius_from_file and b.radius > 0) else s.inner_radius for b in sorted_raw]
        # Silindire yakın geniş radyüslerde düşüm hesabı anlamsızdır; Tekla'nın yay boyu kalır
        want = [
            v if b.radius > 5.0 * t else _method_deduction(t, b.angle, r, s)
            for v, b, r in zip(tekla_bd, sorted_raw, r_used)
        ]
        r_used = [
            shown_radius(b.radius, t, s) and (b.radius if b.radius > 5.0 * t else r) for b, r in zip(sorted_raw, r_used)
        ]
        bd_label = {"SHARP": tr("core.bd_sharp", lang), "TFACTOR": f"{s.t_factor:g}×t", "KFACTOR": f"K={s.k_factor:g}"}.get(s.bend_method, "DIN 6935")
    else:
        want = list(tekla_bd)
        bd_label = tr("core.bd_tekla", lang)
    sh_list = [(v - w) / 2.0 for v, w in zip(tekla_bd, want)]

    can_expand = all(
        (abs(b.x2 - b.x1) <= 1.0 if axis == "X" else abs(b.y2 - b.y1) <= 1.0)
        for b in ka_bends
    )
    do_expand = can_expand and t > 0.0 and any(abs(sh) > 0.004 for sh in sh_list)
    blocked = not can_expand and any(abs(sh) > 0.004 for sh in sh_list)
    if blocked:      # çizgiler paralel değil: boy güvenle değiştirilemez, Tekla açınımı olduğu gibi kalır
        want, bd_label = list(tekla_bd), tr("core.bd_tekla", lang)
    bd_zero = sum(abs(w) for w in want) < 1e-6
    radius_of = {id(b): r for b, r in zip(sorted_raw, r_used)}

    def _map_coord(u: float) -> float:
        if not do_expand:
            return u
        for j, (cj, shj) in enumerate(zip(b_coords_raw, sh_list)):
            if abs(u - cj) < 0.25:
                return round(cj + sum(2.0 * sh_list[m] for m in range(j)) + shj, 2)
        shift = sum(2.0 * shj for cj, shj in zip(b_coords_raw, sh_list) if cj < u)
        return round(u + shift, 2)

    def _transform_coord_line(line: str) -> str:
        m = COORD_LINE_RE.match(line)
        if not m:
            return line
        pref, ws1, xs, xflag, ws2, ys, yflag, rest = m.groups()
        if axis == "X":
            nx = _map_coord(float(xs))
            xtxt = f"{nx:.2f}".rjust(len(ws1) + len(xs))
            if pref and not xtxt.startswith(" "):
                xtxt = " " + xtxt
            return f"{pref}{xtxt}{xflag}{ws2}{ys}{yflag}{rest}"
        ny = _map_coord(float(ys))
        ytxt = f"{ny:.2f}".rjust(len(ws2) + len(ys))
        if not ytxt.startswith(" "):
            ytxt = " " + ytxt
        return f"{pref}{ws1}{xs}{xflag}{ytxt}{yflag}{rest}"

    mapped_bends: list[BendLine] = []
    for b in ka_bends:
        if do_expand:
            if axis == "X":
                bx1, by1, bx2, by2 = _map_coord(b.x1), b.y1, _map_coord(b.x2), b.y2
            else:
                bx1, by1, bx2, by2 = b.x1, _map_coord(b.y1), b.x2, _map_coord(b.y2)
        else:
            bx1, by1, bx2, by2 = b.x1, b.y1, b.x2, b.y2
        mapped_bends.append(BendLine(bx1, by1, bx2, by2, b.angle, radius_of[id(b)]))

    bends_out: list[BendLine] = []
    ko_lines: list[str] = []
    for b in mapped_bends:
        if s.bend_line == "KO_DASH":
            segs = build_dashed_segments_2d(b.x1, b.y1, b.x2, b.y2, s.bend_dash_len, s.bend_gap_len)
        elif s.bend_line in ("KO", "KA"):
            segs = [((round(b.x1, 2), round(b.y1, 2)), (round(b.x2, 2), round(b.y2, 2)))]
        else:
            segs = []
        bends_out.append(BendLine(b.x1, b.y1, b.x2, b.y2, b.angle, b.radius, segs))
        if s.bend_line in ("KO_DASH", "KO"):
            for (sx, sy), (ex, ey) in segs:
                ko_lines += [
                    "KO" + eol,
                    f"  v{sx:11.2f}u{sy:10.2f}{0.0:11.2f}{eol}",
                    f"   {ex:11.2f} {ey:10.2f}{0.0:11.2f}{eol}",
                ]

    # NC1 gövdesini oluştur (KA korunur veya NONE ise çıkarılır; KO segmentleri eklenir)
    body_lines: list[str] = []
    skip_ka = (s.bend_line == "NONE")
    inserted_ko = False
    for tag, bl in nc.blocks():
        if tag == "KA" and skip_ka:
            continue
        if tag == "EN":
            if ko_lines and not inserted_ko:
                body_lines += ko_lines
                inserted_ko = True
            body_lines.append("EN" + eol)
            continue
        body_lines.append(tag + eol)
        if do_expand and tag in ("AK", "IK", "BO"):
            for l in bl:
                body_lines.append(_transform_coord_line(l) + eol)
        elif do_expand and tag == "KA":
            for l in bl:
                _, toks = parse_data_line(l)
                vals = [v for v, _ in toks]
                if len(vals) >= 5 and math.hypot(vals[2] - vals[0], vals[3] - vals[1]) > 0.1:
                    rx1, ry1, rx2, ry2, ang = vals[0], vals[1], vals[2], vals[3], vals[4]
                    rad = vals[5] if len(vals) >= 6 else 0.0
                    if axis == "X":
                        rx1, rx2 = _map_coord(rx1), _map_coord(rx2)
                    else:
                        ry1, ry2 = _map_coord(ry1), _map_coord(ry2)
                    body_lines.append(f"{rx1:11.2f}{ry1:10.2f}{rx2:11.2f}{ry2:11.2f}{ang:11.2f}{rad:11.2f}{eol}")
                else:
                    body_lines.append(l + eol)
        else:
            for l in bl:
                body_lines.append(l + eol)
    if ko_lines and not inserted_ko:
        body_lines += ko_lines + ["EN" + eol]

    out_lines: list[str] = list(nc.lines[:nc.body_start]) + body_lines
    outer, _, holes = extract_plate_geometry(out_lines)
    if do_expand and outer:
        xs_o = [pt[0] for pt in outer]
        ys_o = [pt[1] for pt in outer]
        length = round(max(xs_o) - min(xs_o), 2)
        width = round(max(ys_o) - min(ys_o), 2)
        nc.set(F_LENGTH, f"{length:10.2f}")
        nc.set(F_HEIGHT, f"{width:10.2f}")
        out_lines = list(nc.lines[:nc.body_start]) + body_lines

    min_clear = max(1.5 * t, 6.0)
    warn_indices: list[int] = []
    min_c_seen: float | None = None
    for idx, hl in enumerate(holes):
        pts = [(hl.x, hl.y)]
        if abs(hl.ex) > 1e-6 or abs(hl.ey) > 1e-6:
            pts.append((hl.x + hl.ex / 2.0, hl.y + hl.ey / 2.0))
            pts.append((hl.x + hl.ex, hl.y + hl.ey))
        d_min = min(
            _point_to_segment_dist(px, py, b.x1, b.y1, b.x2, b.y2) - hl.d / 2.0
            for px, py in pts
            for b in bends_out
        )
        if d_min < min_clear - 1e-6:
            warn_indices.append(idx)
            min_c_seen = d_min if min_c_seen is None else min(min_c_seen, d_min)

    warnings: list[str] = []
    if warn_indices and min_c_seen is not None:
        warnings.append(tr("core.warn_hole_line", lang, mm=f"{min_c_seen:.1f}"))
    if blocked:
        warnings.append(tr("core.warn_ka_fixed", lang))

    info = {
        "source": "KA",
        "t": t,
        "w": width,
        "length": length,
        "bd": round(sum(want), 2),
        "bd_auto": bd_auto,
        "bd_zero": bd_zero,
        "flat_approx": bd_label == tr("core.bd_sharp", lang) and any(b.radius <= 5.0 * t for b in sorted_raw),
        "bd_changed": do_expand,
        "half_bds": [w / 2.0 for w in want],     # büküm sırasıyla: dış ölçü - açınım, tek taraf
        "bd_label": bd_label,
        "bd_source": bd_source,
        "holes": holes,
        "flipped": False,
        "warnings": warnings,
        "warn_hole_indices": warn_indices,
        "bend_line_mode": s.bend_line,
        "bends": bends_out,
    }
    return out_lines, info
