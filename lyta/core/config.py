r"""
Lyta — Uygulama ve parça bazlı ayarlar (Settings, PartOverride).

Taşınabilir (USB) modda çalıştırılabilir dosya (veya proje kökü) yanındaki
settings.json dosyasını, yoksa %APPDATA%\Lyta\settings.json yolunu kullanır.
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field


def _resolve_settings_path() -> str:
    r"""Taşınabilir (USB) modda exe yanındaki settings.json'u, yoksa %APPDATA%\Lyta\settings.json'u kullanır."""
    if getattr(sys, "frozen", False):
        base_dir = os.path.dirname(sys.executable)
    else:
        # lyta/core/config.py -> repo kökü
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    portable = os.path.join(base_dir, "settings.json")
    if os.path.exists(portable):
        return portable
    return os.path.join(
        os.environ.get("APPDATA", os.path.expanduser("~")), "Lyta", "settings.json"
    )


SETTINGS_PATH = _resolve_settings_path()


def _norm_key(path: str) -> str:
    return os.path.normcase(os.path.abspath(path))


@dataclass
class PartOverride:
    include: bool = True
    flip: bool = False
    bd_mm: float | None = None
    material: str | None = None
    mark_text: str | None = None
    qty: int | None = None

    def is_default(self) -> bool:
        return (
            self.include
            and (not self.flip)
            and (self.bd_mm is None)
            and (self.material is None)
            and (self.mark_text is None)
            and (self.qty is None)
        )


@dataclass
class Settings:
    material_mode: str = "AUTO"        # AUTO | MS | SS | AL | NONE
    convert_fl: bool = False
    convert_l: bool = False            # L profillerini (L190*80*5) BLL gibi bükümlü sac say
    unfold_l: bool = True
    apply_bend_deduction: bool = True  # Büküm uzama düşümünü uygula (False => BD = 0)
    bend_section_only: bool = False    # Bükümlülerde açınım yerine sadece 3 görünüş + kesit çıkar
    bend_method: str = "SHARP"         # SHARP (radyüssüz, keskin köşe) | DIN6935 | KFACTOR | TFACTOR
    radius_from_file: bool = True
    inner_radius: float = 8.0          # mm (dosyadan alınmıyorsa)
    k_factor: float = 0.33
    t_factor: float = 2.0              # Büküm düşümü = n x t
    recalc_ka: bool = False            # Tekla'nın açtığı (KA) parçalarda da düşümü seçili yöntemle hesapla
    bend_line: str = "KO_DASH"         # NONE | KO_DASH | KO | KA
    bend_dash_len: float = 12.0
    bend_gap_len: float = 8.0
    bend_mark_angle: bool = False      # Büküm açısını markalama katmanına yaz (SI / MARK)
    mark_enabled: bool = False
    mark_include_piece: bool = True
    mark_include_project: bool = False
    mark_project_name: str = ""
    mark_custom_text: str = ""
    mark_height: float = 10.0
    output_format: str = "DXF"         # DXF | NC1 | BOTH
    dxf_geometry_mode: str = "LINE_ARC"  # LINE_ARC (evrensel CAM) | LWPOLYLINE
    dxf_cut_layer: str = "0"           # 0 (evrensel) | CUT (ACI 1)
    dxf_mark_layer: str = "MARK"       # MARK | SCRIBE | 2
    dxf_text_mode: str = "VECTOR"      # VECTOR | TEXT
    dxf_name_mode: str = "DETAILED"    # DETAILED | SIMPLE
    dxf_name_include_material: bool = False  # Dosya adında MS/SS/AL yazılsın mı
    dxf_group_by_thickness: bool = False     # DXF dosyalarını kalınlığa ve bükümlülere göre alt klasörlere ayır
    dxf_export_overview: bool = True         # Tüm kesimleri tek özet DXF dosyasında topla (tum_kesimler.dxf)
    dxf_export_csv: bool = True
    dxf_include_display: bool = True
    export_bend_pdf: bool = True
    export_check_pdf: bool = True      # Gelen parçaları ölçüp saymak için kontrol föyü
    section_dim_mode: str = "OUTER"    # OUTER (Dış yüzey) | INNER (İç yüzey)
    language: str = "tr"               # tr | en | de
    drawing_standard: str = "AUTO"     # AUTO | ISO_DIN | ASME
    unit_system: str = "MM"            # MM | INCH (3. aşama Imperial hazır)
    settings_version: int = 220
    separate_output: bool = True
    output_dir: str = ""               # boşsa: <kaynak>\Lyta_DXF / Lyta_NC1 / Lyta_Cikti
    backup: bool = True
    last_source_dir: str = ""
    window_geometry: str = ""          # pencere konumu ve boyutu (base64)
    split_sizes: list[int] = field(default_factory=list)
    tekla_skip: list[str] = field(default_factory=list)  # kullanıcının bağlantıyı bilerek kaldırdığı Tekla sürümleri
    check_cut: bool = True             # kesim öncesi kontrol
    check_hole_ratio: float = 1.0      # en küçük delik çapı = oran × kalınlık
    check_edge_ratio: float = 0.5      # delik çevresinde kalan en az malzeme = oran × kalınlık
    overrides: dict[str, dict] = field(default_factory=dict)
    deltas: dict[str, dict] = field(default_factory=dict)   # klasör -> "yalnız farkları kes" durumu

    @classmethod
    def load(cls, path: str | None = None) -> "Settings":
        src_path = path or _resolve_settings_path()
        try:
            with open(src_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            ver = int(data.get("settings_version", 0) or 0)
            known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
            if not isinstance(known.get("overrides"), dict):
                known["overrides"] = {}
            if not isinstance(known.get("deltas"), dict):
                known["deltas"] = {}
            if ver < 36:
                known["dxf_include_display"] = True
                known["export_bend_pdf"] = True
                known["settings_version"] = 36
            if ver < 40:
                known.setdefault("dxf_export_overview", True)
                known["settings_version"] = 40
            if ver < 121:
                known.setdefault("dxf_geometry_mode", "LINE_ARC")
                known.setdefault("dxf_cut_layer", "0")
                known["settings_version"] = 121
            if ver < 220:
                # Yalnız üç görünüş verenlerde kesim boyu yoktur: çizim radyüssüz varsayılana geçer.
                # Açınım verenlerin hesabı ve kesim boyu kendiliğinden değişmez.
                known["bend_method"] = "SHARP" if known.get("bend_section_only") else known.get("bend_method", "DIN6935")
                known["settings_version"] = 220
            return cls(**known)
        except Exception:
            return cls()

    def save(self, path: str | None = None) -> None:
        dst_path = path or _resolve_settings_path()
        try:
            os.makedirs(os.path.dirname(dst_path), exist_ok=True)
            with open(dst_path, "w", encoding="utf-8") as f:
                json.dump(asdict(self), f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def get_override(self, path: str) -> PartOverride:
        raw = self.overrides.get(_norm_key(path))
        if isinstance(raw, dict):
            known = {k: v for k, v in raw.items() if k in PartOverride.__dataclass_fields__}
            return PartOverride(**known)
        return PartOverride()

    def set_override(self, path: str, ov: PartOverride) -> None:
        key = _norm_key(path)
        if ov.is_default():
            self.overrides.pop(key, None)
        else:
            self.overrides[key] = asdict(ov)
