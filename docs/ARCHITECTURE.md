# Lyta Mimari Dokümantasyonu (Architecture)

Bu belge, **Lyta Nest Converter** (`lyta` paketi) kod tabanının katmanlı yapısını, bağımlılık kurallarını ve modül sorumluluklarını kaynak koddan doğrulanmış biçimde özetler.

---

## 1. Katmanlı Mimari ve Bağımlılık Akışı

Kod tabanı tek yönlü, döngüsüz (acyclic) beş katmana ayrılmıştır:

```mermaid
flowchart TD
    CORE["lyta.core (Saf Python stdlib)"]
    I18N["lyta.i18n (Saf Python stdlib)"]
    EXP["lyta.exporters (ezdxf / lazy PySide6 PDF)"]
    ENG["lyta.engine (Headless LytaEngine API)"]
    UI["lyta.ui (PySide6 Masaüstü Arayüzü)"]
    APP["lyta_app.py / python -m lyta"]

    CORE --> EXP
    I18N --> EXP
    CORE --> ENG
    I18N --> ENG
    EXP --> ENG
    CORE --> UI
    I18N --> UI
    ENG --> UI
    EXP --> UI
    UI --> APP
```

### Temel Mimari Kurallar (Testlerle Korunur)
1. **`lyta.core` sıfır harici bağımlılıklıdır:** `lyta/core/` altındaki hiçbir modül `PySide6` veya `ezdxf` import etmez (`tests/test_engine.py::ArchitectureTests::test_core_is_pure_stdlib`).
2. **Başsız (Headless) Motor:** `import lyta` ve `from lyta import LytaEngine, Settings` çağrıları `PySide6` yüklemeden çalışır; PDF üreticisi (`lyta.exporters.pdf_bend_sheet`) yalnızca `settings.export_bend_pdf=True` iken çalışma zamanında geç (lazy) olarak içe aktarılır.
3. **Çoklu Dil Eşitliği:** `lyta/i18n/` altındaki `tr`, `en` ve `de` katalogları birebir aynı anahtar ve format yer tutucularına (`{...}`) sahiptir (`test_i18n_catalog_parity`).

---

## 2. `lyta.core` — Saf Python Çekirdek Katmanı

Tüm veri modelleri, DSTV ayrıştırma, büküm matematiği, 3B kesit projeksiyonu, standartlar ve birim dönüşümleri burada yer alır:

| Modül | Sorumluluk | Başlıca Semboller |
| --- | --- | --- |
| `lyta/core/utils.py` | Sıfır iç bağımlılıklı metin, sayı ve doğal sıralama yardımcıları | `fmt_mm`, `fmt_thk`, `format_angle_val`, `format_bend_label`, `detect_project_name`, `sanitize_mark_text`, `parse_qty_int`, `natural_sort_key` |
| `lyta/core/config.py` | Uygulama ve parça bazlı ayarlar (`settings.json` taşınabilir çözümleme) | `Settings`, `PartOverride`, `SETTINGS_PATH`, `_resolve_settings_path` |
| `lyta/core/models.py` | Temel veri yapıları | `KIND_PLATE`, `KIND_BENT`, `KIND_MANUAL`, `KIND_SKIP`, `KIND_ERROR`, `Hole`, `BendLine`, `PartResult`, `ConversionReport` |
| `lyta/core/dstv.py` | DSTV (`.nc1`) okuyucu, blok ayrıştırıcı, malzeme eşleyici | `Nc1`, `read_text`, `map_material`, `parse_data_line`, `parse_contours`, `parse_contours_with_bulge`, `extract_plate_geometry`, `list_nc1` |
| `lyta/core/marking.py` | Tek çizgili vektör font (`STICK_FONT`), markalama yerleşimi, `SI` bloğu | `STICK_FONT`, `build_mark_text`, `build_vector_text_strokes`, `place_mark_text`, `place_bend_angle_marks`, `inject_si_block`, `sanitize_dxf_text` |
| `lyta/core/bending.py` (KA) | Tekla açınımının düşüm payı, seçili yönteme çevirme | `ka_half_deduction`, `process_ka_plate` |
| `lyta/core/shape.py` | Yaylar dahil kesin şekil: alan, kesim boyu, iki şeklin aynılığı (dönme/aynalama), üst üste oturtma | `extract_shape`, `Shape`, `same_shape`, `best_overlay`, `flatten` |
| `lyta/core/compare.py` | Revizyon karşılaştırma ve "yalnız farkları kes" durumu | `compare_revisions`, `CompareItem`, `suggest_previous`, `apply_delta`, `clear_delta`, `folder_stamp` |
| `lyta/core/checks.py` | Kesim öncesi delik kontrolleri | `cut_warnings` |
| `lyta/core/summary.py` | Ağırlık, alan, kesim boyu özeti ve aynı şekilli parçalar | `material_summary`, `part_weight`, `duplicate_groups` |
| `lyta/core/updater.py` | Sürüm denetimi, SHA-256 doğrulamalı indirme, çalışan exe'yi değiştirme | `fetch_latest_version`, `download_update`, `swap_executable` |
| `lyta/core/bending.py` | Büküm matematiği (`SHARP` / `DIN 6935` / `KFACTOR` / `TFACTOR`) ve açınım | `din6935_k`, `bend_params`, `bend_deduction`, `unfold_l`, `parse_ka_blocks`, `process_ka_plate` |
| `lyta/core/section.py` | 1:1 kıvrılmış kesit, dolu çelik tarama dörtgenleri ve 3 ortografik görünüş | `compute_bend_section_data`, `compute_section_solid_quads`, `compute_bent_3views_data` |
| `lyta/core/standards.py` | Teknik resim standart profilleri (`ISO 128 / DIN` ve `ASME Y14.3`) | `DrawingStandardSpec`, `STANDARDS`, `PROJ_FIRST_ANGLE`, `PROJ_THIRD_ANGLE`, `resolve_standard` |
| `lyta/core/units.py` | Metrik (`mm`) ve 3. aşama Imperial (`inç`) birim dönüşüm katmanı | `UNIT_MM`, `UNIT_INCH`, `to_display`, `from_display`, `fmt_length`, `fmt_thickness`, `fmt_inch_fraction` |

### Kritik Çekirdek Ayrıntıları
- **Taşınabilir (Portable) Ayar Çözümleme (`config.py`):** Frozen (`.exe`) modda `Lyta.exe` klasöründe, geliştirme modunda depo kökünde `settings.json` varsa onu kullanır; yoksa `%APPDATA%\Lyta\settings.json` yoluna yazar. `Settings.load(path=...)` ve `Settings.save(path=...)` opsiyonel yol parametresiyle test izolasyonunu destekler.
- **Kesit Tarama Geometrisi (`section.py`):** `compute_section_solid_quads(sec_g)` kesit düzleminin kestiği dolu çelik bölgelerini, kesilen delik aralıklarını hariç tutarak ayrık kapalı dörtgenler halinde üretir. Köşe gönyeleriyle (miter) çakışma oluşmaz; hem DXF `ANSI31` taraması hem PDF 45° taraması aynı geometriyi paylaşır.
- **Standart İzdüşüm (`standards.py`):** `ISO_DIN` (TR/DE varsayılanı) 1. Açı izdüşüm + A4 PDF, `ASME` (EN varsayılanı) 3. Açı izdüşüm + US Letter PDF kullanır.

---

## 3. `lyta.engine` — Başsız Dönüştürme Motoru ve Python API

Masaüstü arayüzü ile harici otomasyon/CLI betiklerinin ortak giriş katmanıdır:

- **`lyta/engine/analyzer.py`**
  - `analyze_file(path, settings) -> PartResult`: Tek `.nc1` dosyasını sınıflandırır (`PLATE` / `BENT` / `MANUAL` / `SKIP` / `ERROR`), büküm açınımını ve markalama yerleşimini hesaplar; `qty <= 0` override'ı olan parçaları `KIND_SKIP` olarak ayırır.
  - `analyze_directory(folder, settings) -> list[PartResult]`: Klasördeki tüm `.nc1` dosyalarını sıralı analiz eder.
  - `analyze_revision(folder, settings) -> list[PartResult]`: Karşılaştırma için parça ayarları ve lazer yazısı olmadan okur.
  - `preview_geometry(res) -> dict | None`: Önizleme için 2B dış/iç kontur, delikler, büküm çizgileri ve markalama verisini döner.
- **`lyta/engine/pipeline.py`**
  - `write_outputs(res, settings, out_dir, used_dxf_names=None) -> list[str]`: `DXF` / `NC1` / `BOTH` formatı, kalınlık + `Bukumlu\` alt klasörleme ve `bend_section_only` kurallarını uygular.
  - `LytaEngine`:
    - `analyze_file(path)`, `analyze_directory(folder)`, `preview_geometry(res)`
    - `compare(old_dir, new_dir) -> list[CompareItem]`, `build_package(report, results, source_dir) -> str`
    - `resolve_output_dir(source_dir) -> str | None`
    - `convert(results, source_dir, output_dir=None, *, on_progress=None, on_log=None) -> ConversionReport`: Parça döngüsü, `tum_kesimler.dxf`, `parca_listesi.csv` ve (etkinse lazy import ile) `abkant_bukum_foyu.pdf` üretimini tek merkezden yürütür.

---

## 4. `lyta.exporters` — Genişletilebilir Çıktı Katmanı

Her çıktı biçimi ayrı bir modülde bulunur:

| Modül | Çıktı | Bağımlılık |
| --- | --- | --- |
| `lyta/exporters/dxf_common.py` | Ortak DXF R2000 katman/çizgi tipi kurulumu (`setup_dxf_layers`), 45° `ANSI31` taramalı kesit profili (`_emit_section_profile_dxf`), 1./3. Açı 3 görünüş (`_emit_bent_3views_to_msp`), izdüşüm sembolü ve dosya/klasör adlandırma | `ezdxf` |
| `lyta/exporters/dxf_part.py` | Tekil parça 1:1 DXF (`export_dxf`) — düz açınım + `KESİT A-A` veya `bend_section_only` 3 görünüş | `ezdxf` |
| `lyta/exporters/dxf_overview.py` | Kategorilere göre çerçeveli toplu 1:1 özet DXF (`tum_kesimler.dxf` — `export_overview_dxf`) | `ezdxf` |
| `lyta/exporters/nc1.py` | DSTV `.nc1` çıktı yazıcısı ve `.bak` yedekleme (`write_nc1`) | stdlib |
| `lyta/exporters/csv_report.py` | UTF-8 BOM'lu `parca_listesi.csv` ve `malzeme_ozeti.csv` (`write_part_list_csv`, `write_summary_csv`) | stdlib |
| `lyta/exporters/pdf_part_list.py` | Resimli parça listesi PDF (`export_part_list_pdf`) | `PySide6.QtGui` |
| `lyta/exporters/package.py` | Gönderim paketi ZIP (`build_package`) | stdlib + lazy PDF |
| `lyta/exporters/pdf_check_sheet.py` | Kalınlığa göre sayfalanan kontrol föyü PDF (`export_check_pdf`): dış ölçü, poz, adet | `PySide6.QtGui` |
| `lyta/exporters/pdf_bend_sheet.py` | 300-DPI A4 / US Letter yatay Abkant Büküm Föyü PDF (`export_bend_pdf`) ve 2B `QPainter` kesit çizici (`draw_folded_section`) | `PySide6.QtGui` |

---

## 5. `lyta.ui` ve `lyta.i18n`

- **`lyta/i18n/` (`__init__.py`, `tr.py`, `en.py`, `de.py`):** `t(key, lang=None, **kwargs)` ile tüm arayüz, DXF, PDF ve diyalog metinlerini yerelleştirir.
- **`lyta/ui/`:**
  - `theme.py`: Açık tema renk paleti (`C`), QSS, `assets/app.ico` kaynak çözümleyicisi (`resource_path`).
  - `widgets.py`: `PartPreview`, `StatChip`, `NumItem`, `QtyDelegate`, kart yardımcıları.
  - `dialogs.py`: `LytaDialog`, `ConvertSummaryDialog`, bilgi/uyarı/onay pencereleri.
  - `compare_dialog.py`: `CompareDialog`, `OverlayView`, `SummaryDialog`.
  - `pages.py`: `TeklaPage`, `AboutPage` (güncelleme).
  - `main_window.py`: `MainWindow` (`LytaEngine` üzerinden çalışır; konu listeli Ayarlar, tek `StatChip` filtre şeridi, anlık `_retranslate_ui()`).

---

## 6. Paketleme ve CI/CD

- **Giriş Noktaları:** `lyta_app.py` (PyInstaller hedefi), `python -m lyta` (`lyta/__main__.py`) ve `pyproject.toml` içindeki `lyta` GUI komutu.
- **Yerel Derleme:** `build.ps1` (`pyinstaller --onefile --windowed --collect-submodules lyta` + `assets/app.ico`).
- **Otomasyon:**
  - `.github/workflows/ci.yml`: Push ve PR'larda Windows üzerinde Python 3.11 & 3.13 matrisiyle `compileall` + `unittest`.
  - `.github/workflows/release.yml`: `v*` etiketi atıldığında testleri koşar, `build.ps1` ile `dist/Lyta.exe` derler, `Lyta.exe.sha256` üretir ve GitHub Release'e ekler.
