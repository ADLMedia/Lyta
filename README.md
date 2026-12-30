**English** | [Türkçe](docs/README.tr.md)

# Lyta Nest Converter

[![CI](https://github.com/ADLMedia/Lyta/actions/workflows/ci.yml/badge.svg)](https://github.com/ADLMedia/Lyta/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/ADLMedia/Lyta)](https://github.com/ADLMedia/Lyta/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Lyta turns the plate files Tekla Structures writes (DSTV `.nc1`) into files a laser, plasma or press-brake shop can use right away: 1:1 DXF, cleaned NC1, bend sheets, part lists and a material summary.

It is a single `Lyta.exe` for Windows 10/11 (64-bit). No installation, no Tekla licence and no Python needed. The interface, drawings and PDFs are available in English, Turkish and German.

**[Download the latest version](https://github.com/ADLMedia/Lyta/releases/latest)**

![Main window](docs/images/ui-main.png)

## Quick start

1. Run `Lyta.exe` and choose the folder with your `.nc1` files, or drop the folder on the window.
2. Check the parts and quantities. Set a quantity to `0` to leave a part out.
3. Press **Convert**. When it finishes, **Delivery package (ZIP)** puts everything for the cutter into one file.

## What it does

### Compare revisions and cut only what changed

Press **Compare...** to check the loaded folder against an older revision. Lyta lists new, changed, removed and renamed parts and quantity differences, says what changed and draws the old and new shape on top of each other.

**Convert only the differences** keeps new and changed parts, and only the extra pieces where a quantity went up. A bar on the main screen shows that this filter is on, and one click removes it.

![Revision comparison](docs/images/compare.png)

### Bend sheets for the press brake

Bent plates, including `L` profiles modelled as bent plate, are drawn with a sharp corner and no bend radius by default. Choose DIN 6935 or a fixed K-factor with your own radius and both the drawing and the flat length follow it; a fixed deduction or no deduction is also possible. Each one gets a printable black-and-white sheet with the flat pattern, backgauge dimensions, section A-A, a 3D view and a bend table. Drawings follow ISO/DIN (A4) or ASME (Letter).

![Bend sheet](docs/images/pdf-bend-sheet.png)

### Laser text that stays on the plate

Part mark, project name or your own text is placed on solid material, clear of holes, cut-outs, edges and bend lines. If there is no room the text shrinks; if it still does not fit, the part is flagged.

![Laser text placement before and after](docs/images/laser-mark.png)

### Pre-cut check

Lyta warns about holes that are small for the plate thickness, too close to an edge or to each other, or too close to a bend. It also points out parts with different marks but the same shape.

![Settings with the pre-cut check](docs/images/settings.png)

### Material summary

Quantity, net area, weight, cut length and number of pierces for each material and thickness. Copy the table to Excel or use the CSV file. Sheet scrap is not included; Lyta does not nest parts.

![Material summary](docs/images/summary.png)

### Works with Tekla

In **Settings › Tekla** you can install two helpers into every Tekla version on the computer (tested with 19.0 to 2026):

- **`Lyta_Plaka` macro:** select plates in Tekla and double-click the macro in Applications & Components. The NC1 files are created and opened in Lyta.
- **`-- Lyta_Adet.lyta` report:** run it on selected parts to load only their quantities into Lyta.

If the helpers are missing or out of date, a small warning icon appears in the header. Click it to install them.

![Tekla warning icon](docs/images/tekla-warning.png)

## Output files

| File | Contents |
| --- | --- |
| `*.dxf` | One 1:1 DXF (R2000) per part, optionally sorted into folders by thickness |
| `*.nc1` | NC1 with the profile set to `PL` and the material mapped to `MS`, `SS` or `AL` |
| `all_cuts.dxf` | All parts in one drawing, for checking |
| `press_brake_bend_sheet.pdf` | One page per bent plate |
| `check_sheet.pdf` | Parts grouped by thickness with outer dimensions, mark and quantity, for checking and counting what comes back from cutting |
| `part_list.csv`, `material_summary.csv` | Lists for Excel |
| `<project>_<date>.zip` | Delivery package: cutting files, bend sheets, check sheet, lists and an illustrated part list |

![Check sheet](docs/images/check-sheet.png)

File names follow the program language. Settings are kept in `%APPDATA%\Lyta\settings.json`, or beside `Lyta.exe` if a `settings.json` is there (portable use).

<details>
<summary>DXF layers</summary>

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

The cut layer is `0` by default; `CUT` can be chosen in **Settings › Output**.

</details>

## For developers

The engine runs without the interface:

```python
from lyta import LytaEngine, Settings

engine = LytaEngine(Settings(output_format="DXF", export_bend_pdf=False, export_check_pdf=False, language="en"))
parts = engine.analyze_directory(r"C:\Projects\REV02\DSTV")
report = engine.convert(parts, source_dir=r"C:\Projects\REV02\DSTV", output_dir=r"C:\Output")

for item in engine.compare(r"C:\Projects\REV01\DSTV", r"C:\Projects\REV02\DSTV"):
    print(item.status, item.piece, item.to_cut, item.reasons)
```

Run, test and build (Python 3.11+):

```powershell
python -m pip install -r requirements.txt
python lyta_app.py

$env:QT_QPA_PLATFORM = "offscreen"
python -m unittest discover -s tests -v

powershell -ExecutionPolicy Bypass -File .\build.ps1
```

[Architecture](docs/ARCHITECTURE.md) · [Changelog](docs/CHANGELOG.md) · [Contributing](.github/CONTRIBUTING.md) · [Security](.github/SECURITY.md)

## License

[MIT](LICENSE). Libraries used: [third-party licenses](docs/THIRD_PARTY_LICENSES.md).

## ADLMedia Tekla Tools

- [**TeklaDowngrader**](https://github.com/ADLMedia/TeklaDowngrader) — Windows desktop tool to downgrade newer Tekla Structures models (2016–2026+) to Tekla Structures 19.0 format.
- [**FerroCore**](https://github.com/ADLMedia/FerroCore) — Steel quantity takeoff, stock deduction, and 2D CAD Cutting Sheet PDF application for Tekla Structures (19.0–2026.0).
- **[TeklaSteelStair](https://github.com/ADLMedia/TeklaSteelStair)** — Parametric steel stair & railing plugin suite (SteelStair & SteelStairPro) for Tekla Structures (19.0-2026+).
- **[FerroStatik](https://github.com/ADLMedia/FerroStatik)** — Preliminary structural analysis and steel member/connection checking tool reading Tekla Structures models (19.0-2026.0).
