**English** | [Türkçe](docs/README.tr.md)

# Lyta Nest Converter

[![CI](https://github.com/ADLMedia/Lyta/actions/workflows/ci.yml/badge.svg)](https://github.com/ADLMedia/Lyta/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/ADLMedia/Lyta)](https://github.com/ADLMedia/Lyta/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](pyproject.toml)

Standalone desktop application and headless Python engine that converts Tekla Structures DSTV (`.nc1`) flat and bent steel plates into **1:1 scale DXF (R2000)**, **NC1**, **CSV**, and **A4 / US Letter Press-Brake Bend Sheet PDF** outputs for CNC laser/plasma cutting and press-brake workshops.

## Screenshots & Sample Outputs

### Desktop Interface & Live 2D / Section Preview
![Lyta Main Interface](docs/images/ui-main.png)

### Press-Brake Bend Sheet (A4 / Letter PDF)
![A4 Press-Brake Bend Sheet PDF](docs/images/pdf-bend-sheet.png)

### Laser Text Avoids Holes and Cut-outs
![Laser text placement before and after](docs/images/laser-mark.png)

### One-Click Tekla Connection
If Tekla is installed but the Lyta report and macro are missing or out of date, a small warning icon appears in the header. Click it to install them.

![Tekla warning icon in the header](docs/images/tekla-warning.png)

### Settings
![Settings](docs/images/settings.png)

## Key Features

- **Multi-Language & Engineering Drawing Standards (`EN` / `TR` / `DE`):**
  - Full **English, Turkish, and German** localization for UI, DXF drawings, and PDF sheets with instant live language switching.
  - **`ISO 128 / DIN` (First-Angle Projection · A4 PDF)** and **`ASME Y14.3 / ANSI` (Third-Angle Projection · US Letter PDF)** drawing standards with standard projection symbols and **45° `ANSI31` hatched `SECTION A-A`** (continuous outer/inner plate walls, unhatched cut hole bores, `CENTER` axes, and `DASHED` hidden lines).
  - **Imperial-Ready Unit Architecture (`lyta/core/units.py`):** Metric (`mm`) active; fractional/decimal Imperial (`inch`) architecture ready.
- **Single-File Portable Executable (`Lyta.exe`):** Runs directly on Windows 10/11 (64-bit) without installation or Python. Uses a local `settings.json` beside `Lyta.exe` when present (USB-portable mode), otherwise `%APPDATA%\Lyta\settings.json`.
- **Flat & Bent Plate Support:**
  - Automatically detects `PL` / `BL` (and optional `FL`) flat plates, normalizes profile names to `PL`, and maps steel/stainless/aluminum grades (`MS` / `SS` / `AL`, supporting EN/DIN and ASTM/AISI grades).
  - Supports both Tekla `L`-profiles (`BLL...`, optional `L...`) and Tekla pre-unfolded `KA`-block bent plates (including non-90° angles and multi-bend parts).
- **Flexible Bending Modes:**
  - **Automatic Bend Deduction:** DIN 6935, fixed K-factor, or thickness multiplier (`n × t`).
  - **Zero-Deduction Flat Pattern (`BD = 0 mm`):** Unfolds both `L` and `KA` bent plates to exact outer flange sum without shrinking.
  - **3 Orthographic Views + Section A-A Only:** Skips flat cut geometry for bent plates and outputs 1:1 Front View, Top View, 45° hatched Section A-A, and `A-A` cutting-plane arrows (in both individual DXFs and `all_cuts.dxf`) so press-brake operators can apply their own tooling allowance.
- **1:1 Scale DXF Export & Organization:**
  - **Subfolder Grouping:** Sorts flat plates by thickness (`2mm\`, `5mm\`, `8mm\`, `10mm\`, …) and isolates bent plates into `Bent\`.
  - **Combined Overview DXF (`all_cuts.dxf`):** Collects all parts in 1:1 scale inside categorized bordered frames with part mark, quantity, outer dimensions, and bent cross-sections on separate layers/colors.
  - Customizable DXF filenames (optional `MS`/`SS`/`AL` material tag) and `part_list.csv` summary export.
- **Press-Brake Bend Sheet PDF (`press_brake_bend_sheet.pdf`):** Compiles all bent plates into a multi-page landscape A4 / US Letter PDF booklet with flat pattern backgauge dimensions, outer/inner dimensioned 45° hatched `SECTION A-A`, and bend schedule table.
- **Inline Quantity Editing:** Double-click the **Qty** column or use the Part panel before converting; setting quantity to **`0` or below** excludes the part from all outputs (DXF, NC1, PDF, CSV).
- **Laser Marking:** Optional part mark, project name, custom text, and dashed/solid bend lines on `MARK` / `SCRIBE` / `2` layer (single-stroke vector lines or DXF TEXT). Text is placed on solid material, clear of holes, cut-outs, edges and bend lines; it shrinks if needed, and the part is flagged when nothing fits.

## Architecture & Project Layout

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the complete layer diagram and module reference.

```text
Lyta/
├── lyta/
│   ├── core/          # Pure Python (stdlib) core: models, config, DSTV parser, bending, 3D section, standards, units
│   ├── i18n/          # Pure Python (stdlib) localization catalogs (TR / EN / DE)
│   ├── engine/        # Headless conversion engine & Python API (LytaEngine, ConversionReport)
│   ├── exporters/     # Extensible output exporters (DXF, Overview DXF, NC1, CSV, A4/Letter PDF)
│   └── ui/            # PySide6 desktop interface (theme, preview, dialogs, main window)
├── assets/            # Application icon (app.ico)
├── docs/              # Architecture guide, changelog, third-party licenses, Turkish README, screenshots
├── tests/             # Self-contained regression test suite (unittest)
├── .github/           # CI/Release workflows, issue templates, CONTRIBUTING.md, SECURITY.md
├── lyta_app.py        # Desktop application entry point
├── pyproject.toml     # Packaging & test configuration
└── build.ps1          # Single-file portable Lyta.exe build script
```

## Headless Python Engine API

`lyta.core` uses only the Python standard library, and `lyta.engine` runs completely headless (no Qt/GUI required for DXF/NC1/CSV):

```python
from lyta import LytaEngine, Settings

settings = Settings(
    output_format="DXF",
    dxf_group_by_thickness=True,
    dxf_export_overview=True,
    export_bend_pdf=False,
    language="en",
    drawing_standard="AUTO",
)
engine = LytaEngine(settings)
parts = engine.analyze_directory(r"C:\Projects\DSTV_Plates")
report = engine.convert(parts, source_dir=r"C:\Projects\DSTV_Plates", output_dir=r"C:\Output")
print(f"Done: {report.ok} parts, overview DXF: {report.overview_path}")
```

## DXF Layer & Color Specification

| Layer | ACI Color | Linetype | Contents |
| --- | --- | --- | --- |
| `CUT` | 1 (Red) | `CONTINUOUS` | 1:1 outer contours, inner cutouts, holes, and slots |
| `MARK` / `SCRIBE` / `2` | 2 (Yellow) | `CONTINUOUS` | Bend lines and laser marking text |
| `OLCU` | 3 (Green) | `CONTINUOUS` | 1:1 linear outer and section flange dimensions |
| `ETIKET` | 4 (Cyan) | `CONTINUOUS` | Part headers (`POS`, `QTY`, thickness) and bend angles |
| `CERCEVE` | 5 (Blue) | `CONTINUOUS` | Category outer border frames |
| `KESIT` | 6 (Magenta) | `CONTINUOUS` | 1:1 formed cross-section (continuous walls) & 3-view contours |
| `TARAMA` | 8 (Gray) | `CONTINUOUS` | 45° `ANSI31` solid steel section hatch (excluding cut holes) |
| `BASLIK` | 7 (White) | `CONTINUOUS` | Project and category titles |
| `PARCA_CERCEVE` | 8 (Gray) | `CONTINUOUS` | Part cell frames and divider lines |
| `GIZLI` | 9 (Light Gray) | `DASHED` | Hidden hole walls and hidden plate edges |
| `EKSEN` | 30 (Orange) | `CENTER` | Hole and slot centerlines |
| `KESIT_ISARET` | 30 (Orange) | `PHANTOM` | `A - A` cutting plane, arrows, and section labels |

## Download & Usage (Portable)

1. Download the latest **`Lyta.exe`** from [GitHub Releases](https://github.com/ADLMedia/Lyta/releases/latest).
2. Double-click to run, select your Tekla DSTV (`.nc1`) folder, review previews and quantities, and click **Convert**.
3. Optional: click the warning icon in the header, or in **Settings › Tekla** install the `-- Lyta_Adet.lyta` report to your Tekla versions. Running it in Tekla updates the part quantities in the open Lyta window. The same button installs the `Lyta_Plaka` macro: select plates in Tekla, double-click the macro in Applications & Components, and the DSTV files are created and opened in Lyta.

## Run from Source, Test & Build

```powershell
python -m pip install -r requirements.txt
python lyta_app.py
# or as a module:
python -m lyta
```

Run the automated test suite:

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
python -m unittest discover -s tests -v
```

Build the standalone portable `Lyta.exe`:

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

## Contributing, Security & License

- Contribution guide: [.github/CONTRIBUTING.md](.github/CONTRIBUTING.md)
- Security policy: [.github/SECURITY.md](.github/SECURITY.md)
- Changelog: [docs/CHANGELOG.md](docs/CHANGELOG.md)
- License: [MIT License](LICENSE) · Third-party library licenses (PySide6 LGPLv3, ezdxf MIT, etc.): [docs/THIRD_PARTY_LICENSES.md](docs/THIRD_PARTY_LICENSES.md)

## ADLMedia Tekla Tools

- [**TeklaDowngrader**](https://github.com/ADLMedia/TeklaDowngrader) — Windows desktop tool to downgrade newer Tekla Structures models (2016–2026+) to Tekla Structures 19.0 format.
- [**FerroCore**](https://github.com/ADLMedia/FerroCore) — Steel quantity takeoff, stock deduction, and 2D CAD Cutting Sheet PDF application for Tekla Structures (19.0–2026.0).
- **[TeklaSteelStair](https://github.com/ADLMedia/TeklaSteelStair)** — Parametric steel stair & railing plugin suite (SteelStair & SteelStairPro) for Tekla Structures (19.0-2026+).
