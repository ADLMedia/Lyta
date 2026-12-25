"""
Lyta — İki revizyonu karşılaştırma ve "yalnız farkları kes" durumunun saklanması.

Adetler NC1 dosyalarındaki toplamlardır; kullanıcının geçici adet değişiklikleri karşılaştırmaya girmez.
"""
from __future__ import annotations

import hashlib
import os
import re
from collections import Counter
from dataclasses import asdict, dataclass, field, replace

from lyta.core.config import Settings, _norm_key
from lyta.core.dstv import list_nc1
from lyta.core.models import KIND_BENT, KIND_PLATE, PartResult
from lyta.core.shape import Shape, can_flip, same_shape
from lyta.core.utils import fmt_thk, natural_sort_key, parse_qty_int
from lyta.i18n import t

NEW, CHANGED, QTY, RENAMED, REMOVED, SAME = "NEW", "CHANGED", "QTY", "RENAMED", "REMOVED", "SAME"
STATUSES = (NEW, CHANGED, QTY, RENAMED, REMOVED, SAME)


@dataclass
class CompareItem:
    status: str
    piece: str
    old: PartResult | None = None
    new: PartResult | None = None
    old_shape: Shape | None = None
    new_shape: Shape | None = None
    qty_old: int = 0
    qty_new: int = 0
    reasons: list[str] = field(default_factory=list)
    copies: list[str] = field(default_factory=list)     # aynı pozun yeni klasördeki öteki dosyaları

    @property
    def to_cut(self) -> int:
        """Eski revizyon kesilmişse şimdi kesilmesi gereken adet."""
        if self.status in (NEW, CHANGED):
            return self.qty_new
        return max(0, self.qty_new - self.qty_old) if self.new else 0


def _key(piece: str) -> str:
    return re.sub(r"[\\/]", "/", piece.strip().upper())


def _index(
    results: list[PartResult], copies: dict[str, list[str]] | None = None
) -> dict[str, tuple[PartResult, Shape | None, int]]:
    """poz -> (parça, şekil, adet); aynı poz iki dosyadaysa ve şekli aynıysa adetleri toplanır."""
    out: dict[str, tuple[PartResult, Shape | None, int]] = {}
    for r in results:
        if r.kind not in (KIND_PLATE, KIND_BENT):
            continue
        key, shape, n = _key(r.piece or r.filename), Shape.from_part(r), parse_qty_int(r.qty_orig, default=1)
        if key in out:
            first, sh, m = out[key]
            if _alike(first, sh, r, shape):
                out[key] = (first, sh, m + n)
                if copies is not None:
                    copies.setdefault(first.path, []).append(r.path)
                continue
            key = f"{key} ({r.filename})"
        out[key] = (r, shape, n)
    return out


def _alike(a: PartResult, sa: Shape | None, b: PartResult, sb: Shape | None) -> bool:
    return (
        a.kind == b.kind and abs(a.thickness - b.thickness) < 0.05
        and a.material_old.strip().upper() == b.material_old.strip().upper()
        and same_shape(sa, sb, can_flip(b))
    )


def _hole_text(shape: Shape) -> str:
    groups = Counter((round(h.d, 1), round(h.d + (h.ex ** 2 + h.ey ** 2) ** 0.5, 1)) for h in shape.holes)
    return " + ".join(f"{n}×Ø{d:g}" + (f"×{ln:g}" if ln > d else "") for (d, ln), n in sorted(groups.items())) or "0"


def _reasons(a: PartResult, sa: Shape | None, b: PartResult, sb: Shape | None, lang: str) -> list[str]:
    out: list[str] = []

    def add(key: str, old: str, new: str):
        if old != new:
            out.append(f"{t(key, lang)}: {old} → {new}")

    if abs(a.thickness - b.thickness) >= 0.05:
        add("cmp.r_thickness", fmt_thk(a.thickness), fmt_thk(b.thickness))
    add("cmp.r_material", a.material_old.strip(), b.material_old.strip())
    if sa and sb and not same_shape(sa, sb, can_flip(b)):
        dims = [sorted((s.box[2] - s.box[0], s.box[3] - s.box[1]), reverse=True) for s in (sa, sb)]
        if any(abs(p - q) > 0.15 for p, q in zip(*dims)):
            add("cmp.r_size", *(f"{x:.1f}×{y:.1f}".replace(".0", "") for x, y in dims))
        add("cmp.r_holes", _hole_text(sa), _hole_text(sb))
        bends = [[round(x.angle, 1) for x in s.bends] for s in (sa, sb)]
        if sorted(bends[0]) != sorted(bends[1]):
            add("cmp.r_bends", *(", ".join(f"{v:g}°" for v in q) or "0" for q in bends))
        if not out:
            only_holes = same_shape(replace(sa, holes=[]), replace(sb, holes=[]), can_flip(b))
            out.append(t("cmp.r_hole_pos" if only_holes else "cmp.r_contour", lang))
    return out or [t("cmp.r_contour", lang)]


def compare_revisions(old: list[PartResult], new: list[PartResult], lang: str = "tr") -> list[CompareItem]:
    """Pozları eşler; pozu değişmiş aynı şekli "yeniden adlandırılmış" sayar."""
    copies: dict[str, list[str]] = {}
    a, b = _index(old), _index(new, copies)
    items: list[CompareItem] = []
    gone = {k: v for k, v in a.items() if k not in b}
    for key, (r, shape, n) in b.items():
        item = CompareItem(NEW, r.piece or r.filename, new=r, new_shape=shape, qty_new=n, copies=copies.get(r.path, []))
        if key in a:
            item.old, item.old_shape, item.qty_old = a[key]
            if _alike(item.old, item.old_shape, r, shape):
                item.status = SAME if item.qty_old == n else QTY
            else:
                item.status = CHANGED
                item.reasons = _reasons(item.old, item.old_shape, r, shape, lang)
                was = next((r0 for r0, s0, _ in a.values() if _alike(r0, s0, r, shape)), None)
                if was:
                    item.reasons.append(t("cmp.r_was", lang, old=was.piece))
        else:
            twin = next((k for k, (r0, s0, _) in gone.items() if _alike(r0, s0, r, shape)), None)
            if twin:
                item.old, item.old_shape, item.qty_old = gone.pop(twin)
                item.status = RENAMED
                item.reasons = [t("cmp.r_renamed", lang, old=item.old.piece)]
        items.append(item)
    for r, shape, n in gone.values():
        items.append(CompareItem(REMOVED, r.piece or r.filename, old=r, old_shape=shape, qty_old=n))
    return sorted(items, key=lambda i: (STATUSES.index(i.status), natural_sort_key(i.piece)))


_REV_RE = re.compile(r"(?i)(?:^|[ ._-]+)REV[ ._-]*(\d*)(?:[_.-](\d+))?(?=$|[ _-])")


def _revision(name: str) -> tuple[str, tuple[int, int]]:
    """'Hangar REV11_2' -> ('hangar', (11, 2)); numarasız 'REV' 0, revizyon yazmıyorsa -1."""
    m = _REV_RE.search(name)
    if not m:
        return name.strip().lower(), (-1, 0)
    return (name[:m.start()] + name[m.end():]).strip(" _-").lower(), (int(m.group(1) or 0), int(m.group(2) or 0))


def suggest_previous(folder: str) -> str:
    """Aynı projenin bir önceki revizyonundaki eş klasör; bulunamazsa boş."""
    cur, tail = os.path.normpath(os.path.abspath(folder)), ""
    for _ in range(4):
        parent, name = os.path.split(cur)
        if not name:
            break
        stem, rev = _revision(name)
        if rev[0] >= 0:
            found = []
            try:
                siblings = os.listdir(parent)
            except OSError:
                return ""
            for other in siblings:
                stem2, rev2 = _revision(other)
                path = os.path.join(parent, other, tail) if tail else os.path.join(parent, other)
                if stem2 == stem and rev2 < rev and list_nc1(path):
                    found.append((rev2, path))
            return max(found)[1] if found else ""
        cur, tail = parent, os.path.join(name, tail) if tail else name
    return ""


# --------------------------------------------------------------------------- "yalnız farkları kes"
def folder_stamp(folder: str) -> str:
    """Klasördeki NC1 dosyalarının parmak izi; Tekla yeniden yazdıysa değişir."""
    h = hashlib.sha1()
    for p in list_nc1(folder):
        st = os.stat(p)
        h.update(f"{os.path.basename(p)}|{st.st_mtime_ns}|{st.st_size}\n".encode("utf-8"))
    return h.hexdigest()


def apply_delta(s: Settings, folder: str, base: str, items: list[CompareItem], results: list[PartResult]) -> int:
    """Yalnız kesilmesi gereken parçaları ve adetleri bırakır; önceki parça ayarları geri alınabilir."""
    clear_delta(s, folder)
    cut: dict[str, CompareItem | None] = {}
    for i in items:
        if i.new:
            cut[_norm_key(i.new.path)] = i
            cut.update(dict.fromkeys(map(_norm_key, i.copies)))     # adetleri ilk dosyada toplandı
    saved: dict[str, dict] = {}
    kept = 0
    for r in results:
        key = _norm_key(r.path)
        if key not in cut:
            continue
        item, ov = cut[key], s.get_override(r.path)
        saved[key] = {"include": ov.include, "qty": ov.qty}
        n = item.to_cut if item else 0
        if n and ov.qty is not None and item.status in (NEW, CHANGED) and not item.copies:
            n = max(0, ov.qty)      # kullanıcının elle verdiği adet geçerli kalır
        include = ov.include and n > 0
        qty = None if not include or n == parse_qty_int(r.qty_orig, default=1) else n
        s.set_override(r.path, replace(ov, include=include, qty=qty))
        kept += include
    s.deltas[_norm_key(folder)] = {"base": base, "stamp": folder_stamp(folder), "saved": saved}
    return kept


def clear_delta(s: Settings, folder: str) -> bool:
    delta = s.deltas.pop(_norm_key(folder), None)
    if not delta:
        return False
    for key, old in (delta.get("saved") or {}).items():
        ov = replace(s.get_override(key), include=bool(old.get("include", True)), qty=old.get("qty"))
        s.overrides.pop(key, None)
        if not ov.is_default():
            s.overrides[key] = asdict(ov)
    return True


def active_delta(s: Settings, folder: str) -> dict | None:
    return s.deltas.get(_norm_key(folder)) if folder else None


__all__ = [
    "CHANGED", "NEW", "QTY", "REMOVED", "RENAMED", "SAME", "STATUSES", "CompareItem",
    "active_delta", "apply_delta", "clear_delta", "compare_revisions", "folder_stamp", "suggest_previous",
]
