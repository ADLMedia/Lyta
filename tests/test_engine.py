"""
Lyta — Otomatik regresyon ve mimari doğrulama testleri.

Tamamen kendinden yeten sentetik DSTV (.nc1) fikstürleri kullanır; kullanıcının
gerçek ayar dosyalarına (%APPDATA%\\Lyta\\settings.json) veya yerel projelerine dokunmaz.
"""
from __future__ import annotations

import ast
import os
import pathlib
import tempfile
import unittest

import ezdxf

from lyta import (
    KIND_BENT,
    KIND_PLATE,
    KIND_SKIP,
    LytaEngine,
    PartOverride,
    Settings,
)
from lyta.core.section import compute_bent_3views_data
from lyta.engine import analyze_file

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]

# --------------------------------------------------------------------------- #
# Sentetik DSTV (.nc1) fikstürleri
# --------------------------------------------------------------------------- #
FLAT_PLATE_NC1 = """\
ST
** Sentetik düz sac
  TEST_PROJ
  1
  PL1
  PL1
  S275JR
  4
  PL10*150
  B
     200.00
     150.00
      10.00
      10.00
      10.00
       0.00
       0.00
       0.00
       0.00
       0.00
       0.00
       0.00




AK
  v       0.00u      0.00       0.00       0.00       0.00       0.00       0.00
        200.00       0.00       0.00       0.00       0.00       0.00       0.00
        200.00     150.00       0.00       0.00       0.00       0.00       0.00
          0.00     150.00       0.00       0.00       0.00       0.00       0.00
          0.00       0.00       0.00       0.00       0.00       0.00       0.00
BO
  v      50.00u     75.00      18.00       0.00
  v     150.00u     75.00      18.00       0.00
EN
"""

L_BENT_PLATE_NC1 = """\
ST
** Sentetik delikli ve slotlu L-büküm (8mm)
  TEST_PROJ
  1
  BPLK_1
  BPLK_1
  S275JR
  2
  BLL8*80*120
  L
     170.00
      80.00
     120.00
       8.00
       8.00
       8.00
       0.00
       0.00
       0.00
       0.00
       0.00
       0.00




AK
  v       0.00u      0.00       0.00       0.00       0.00       0.00       0.00
        170.00       0.00       0.00       0.00       0.00       0.00       0.00
        170.00      80.00       0.00       0.00       0.00       0.00       0.00
          0.00      80.00       0.00       0.00       0.00       0.00       0.00
          0.00       0.00       0.00       0.00       0.00       0.00       0.00
AK
  u       0.00u      0.00       0.00       0.00       0.00       0.00       0.00
        170.00       0.00       0.00       0.00       0.00       0.00       0.00
        170.00     120.00       0.00       0.00       0.00       0.00       0.00
          0.00     120.00       0.00       0.00       0.00       0.00       0.00
          0.00       0.00       0.00       0.00       0.00       0.00       0.00
BO
  v      50.00u     40.00      14.00l     10.00       0.00       0.00
  v     120.00u     40.00      14.00l     10.00       0.00       0.00
  u      50.00u     70.00      16.00       0.00
  u     120.00u     70.00      16.00       0.00
EN
"""

KA_BENT_PLATE_NC1 = """\
ST
** Sentetik KA bloklu 135 derece bükümlü plaka (6mm)
  TEST_PROJ
  1
  B_KA1
  B_KA1
  S275JR
  3
  PL6*180
  B
     300.00
     180.00
       6.00
       6.00
       6.00
       6.00
       0.00
       0.00
       0.00
       0.00
       0.00
       0.00




AK
  v       0.00u      0.00       0.00       0.00       0.00       0.00       0.00
        300.00       0.00       0.00       0.00       0.00       0.00       0.00
        300.00     180.00       0.00       0.00       0.00       0.00       0.00
          0.00     180.00       0.00       0.00       0.00       0.00       0.00
          0.00       0.00       0.00       0.00       0.00       0.00       0.00
BO
  v     150.00u     45.00      18.00       0.00
  v     150.00u    135.00      18.00       0.00
KA
       0.00     90.00    300.00     90.00     45.00      6.00
EN
"""


class ArchitectureTests(unittest.TestCase):
    def test_no_legacy_pronest_references(self) -> None:
        """Kaynak kodda, derleme betiğinde ve README'de eski marka/dosya adları kalmamış olmalı."""
        forbidden = ("pronest", "hypertherm", "um.lyta")
        targets = (
            list((REPO_ROOT / "lyta").rglob("*.py"))
            + [REPO_ROOT / "lyta_app.py", REPO_ROOT / "build.ps1", REPO_ROOT / "README.md"]
        )
        for p in targets:
            text = p.read_text(encoding="utf-8").lower()
            for token in forbidden:
                self.assertNotIn(token, text, f"Yasaklı ifade '{token}' bulundu: {p}")

    def test_core_is_pure_stdlib(self) -> None:
        """lyta/core modülleri PySide6 veya ezdxf import etmemeli."""
        forbidden_pkgs = {"PySide6", "ezdxf"}
        for p in (REPO_ROOT / "lyta" / "core").rglob("*.py"):
            tree = ast.parse(p.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        self.assertNotIn(top, forbidden_pkgs, f"{p} içinde yasaklı import: {alias.name}")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    top = node.module.split(".")[0]
                    self.assertNotIn(top, forbidden_pkgs, f"{p} içinde yasaklı from-import: {node.module}")


class EnginePipelineTests(unittest.TestCase):
    def _write_fixtures(self, src_dir: pathlib.Path) -> dict[str, pathlib.Path]:
        files = {
            "flat": src_dir / "PL1.nc1",
            "l_bent": src_dir / "BPLK_1.nc1",
            "ka_bent": src_dir / "B_KA1.nc1",
        }
        files["flat"].write_text(FLAT_PLATE_NC1, encoding="utf-8")
        files["l_bent"].write_text(L_BENT_PLATE_NC1, encoding="utf-8")
        files["ka_bent"].write_text(KA_BENT_PLATE_NC1, encoding="utf-8")
        return files

    def test_flat_l_ka_pipeline_and_3views(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src_dir = pathlib.Path(td) / "DSTV_Plates"
            out_dir = pathlib.Path(td) / "Out"
            src_dir.mkdir()
            self._write_fixtures(src_dir)

            s = Settings(
                output_format="DXF",
                dxf_group_by_thickness=True,
                dxf_export_overview=True,
                dxf_export_csv=True,
                bend_section_only=True,
                export_bend_pdf=False,
            )
            engine = LytaEngine(s)
            parts = engine.analyze_directory(str(src_dir))
            by_piece = {p.piece: p for p in parts}

            self.assertEqual(by_piece["PL1"].kind, KIND_PLATE)
            self.assertEqual(by_piece["BPLK_1"].kind, KIND_BENT)
            self.assertEqual(by_piece["B_KA1"].kind, KIND_BENT)

            # 3 görünüş verisinde gerçek 1:1 et kalınlığı (8.0 mm, t/2=4.0 yok) ve delikler
            v3 = compute_bent_3views_data(by_piece["BPLK_1"], dim_mode="OUTER")
            self.assertIsNotNone(v3)
            self.assertEqual(len(v3["top_holes"]) + len(v3["front_holes"]), 4)
            self.assertTrue(len(v3["sec"]["section"]["sec_holes"]) >= 2)
            # İç duvar yüzü tam 8.0 mm olmalı (4.0 mm olmamalı)
            front_vs = sorted({round(v, 2) for v in (v3["front_vis_v"] + v3["front_hid_v"])})
            self.assertIn(8.0, front_vs)
            self.assertNotIn(4.0, front_vs)

            report = engine.convert(parts, source_dir=str(src_dir), output_dir=str(out_dir))
            self.assertEqual(report.ok, 3)
            self.assertEqual(report.err, 0)
            self.assertTrue(report.overview_path and os.path.isfile(report.overview_path))
            self.assertTrue(report.csv_path and os.path.isfile(report.csv_path))

            # Klasörleme: düz sac 10mm\, bükümlüler Bukumlu\
            self.assertTrue((out_dir / "10mm").is_dir())
            self.assertTrue((out_dir / "Bukumlu").is_dir())
            bent_dxfs = list((out_dir / "Bukumlu").glob("*.dxf"))
            self.assertEqual(len(bent_dxfs), 2)

            # DXF içinde tam Türkçe başlıkların varlığını doğrula (R2000 \U+XXXX çözülerek)
            import re as _re
            bplk_dxf = next(p for p in bent_dxfs if "BPLK_1" in p.name)
            doc = ezdxf.readfile(str(bplk_dxf))
            raw_texts = " | ".join(e.dxf.text for e in doc.modelspace().query("TEXT"))
            texts = _re.sub(r"\\U\+([0-9A-Fa-f]{4})", lambda m: chr(int(m.group(1), 16)), raw_texts)
            self.assertIn("ÜST GÖRÜNÜŞ", texts)
            self.assertIn("ÖN GÖRÜNÜŞ", texts)
            self.assertIn("KESİT A-A", texts)

    def test_bend_deduction_toggle_and_zero_qty_skip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src_dir = pathlib.Path(td) / "DSTV"
            out_dir = pathlib.Path(td) / "Out"
            src_dir.mkdir()
            files = self._write_fixtures(src_dir)

            # BD açık vs kapalı (L-büküm genişliği değişmeli)
            s_bd_on = Settings(apply_bend_deduction=True, export_bend_pdf=False)
            s_bd_off = Settings(apply_bend_deduction=False, export_bend_pdf=False)
            r_on = LytaEngine(s_bd_on).analyze_file(str(files["l_bent"]))
            r_off = LytaEngine(s_bd_off).analyze_file(str(files["l_bent"]))
            self.assertGreater(r_off.width, r_on.width)
            self.assertAlmostEqual(r_off.width, 200.0, places=1)  # 80 + 120, BD=0

            # Adet = 0 override => SKIP ve çıktı üretilmez
            s_bd_off.set_override(str(files["flat"]), PartOverride(qty=0))
            engine = LytaEngine(s_bd_off)
            parts = engine.analyze_directory(str(src_dir))
            by_piece = {p.piece: p for p in parts}
            self.assertEqual(by_piece["PL1"].kind, KIND_SKIP)

            report = engine.convert(parts, source_dir=str(src_dir), output_dir=str(out_dir))
            self.assertEqual(report.ok, 2)
            self.assertNotIn(str(files["flat"]), report.written)

    def test_outputs_follow_selected_language(self) -> None:
        """EN / DE çıktılarında Türkçe kalmamalı; TR dosya adları değişmemeli."""
        import csv
        import re as _re

        names = {
            "tr": ("tum_kesimler.dxf", "parca_listesi.csv", "Bukumlu", "Poz"),
            "en": ("all_cuts.dxf", "part_list.csv", "Bent", "Part mark"),
            "de": ("alle_zuschnitte.dxf", "stueckliste.csv", "Kantteile", "Position"),
        }
        turkish = _re.compile(
            r"[ğĞışŞİçÇ]|YUKARI|ASAGI|TOPLAM|Kenardan|ADET|POZ\\b|parça|yazıldı|Tamamland|kaynak"
        )
        for lang, (overview, part_list, bent_dir, first_col) in names.items():
            for section_only in (False, True):
                with self.subTest(lang=lang, section_only=section_only), tempfile.TemporaryDirectory() as td:
                    src_dir = pathlib.Path(td) / "DSTV"
                    out_dir = pathlib.Path(td) / "Out"
                    src_dir.mkdir()
                    self._write_fixtures(src_dir)
                    s = Settings(
                        language=lang,
                        output_format="DXF",
                        dxf_group_by_thickness=True,
                        dxf_export_overview=True,
                        dxf_export_csv=True,
                        export_bend_pdf=False,
                        bend_section_only=section_only,
                        mark_enabled=True,
                        bend_mark_angle=True,
                    )
                    engine = LytaEngine(s)
                    parts = engine.analyze_directory(str(src_dir))
                    log: list[str] = []
                    report = engine.convert(parts, str(src_dir), str(out_dir), on_log=log.append)
                    self.assertEqual(report.err, 0)
                    self.assertEqual(os.path.basename(report.overview_path), overview)
                    self.assertEqual(os.path.basename(report.csv_path), part_list)
                    self.assertTrue((out_dir / bent_dir).is_dir())
                    with open(report.csv_path, encoding="utf-8-sig", newline="") as f:
                        rows = list(csv.reader(f))
                    self.assertEqual(rows[0][0], first_col)

                    texts = [cell for row in rows for cell in row]
                    texts += [line.replace(td, "") for line in log]
                    for dxf in out_dir.rglob("*.dxf"):
                        for e in ezdxf.readfile(str(dxf)).modelspace().query("TEXT"):
                            texts.append(
                                _re.sub(r"\\U\+([0-9A-Fa-f]{4})", lambda m: chr(int(m.group(1), 16)), e.dxf.text)
                            )
                    leftovers = sorted({x for x in texts if turkish.search(x)})
                    if lang == "tr":
                        self.assertTrue(leftovers)
                    else:
                        self.assertEqual(leftovers, [])

    def test_bend_pdf_export_offscreen(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance() or QApplication([])
        self.assertIsNotNone(app)

        with tempfile.TemporaryDirectory() as td:
            src_dir = pathlib.Path(td) / "DSTV"
            out_dir = pathlib.Path(td) / "Out"
            src_dir.mkdir()
            self._write_fixtures(src_dir)

            s = Settings(output_format="DXF", export_bend_pdf=True, dxf_export_overview=False)
            engine = LytaEngine(s)
            parts = engine.analyze_directory(str(src_dir))
            report = engine.convert(parts, source_dir=str(src_dir), output_dir=str(out_dir))

            self.assertTrue(report.pdf_path and os.path.isfile(report.pdf_path))
            self.assertEqual(report.pdf_pages, 2)
            self.assertGreater(os.path.getsize(report.pdf_path), 1000)


class StandardsI18nAndHatchTests(unittest.TestCase):
    def test_i18n_catalog_parity(self) -> None:
        """TR, EN ve DE dil katalogları birebir aynı anahtar ve format yer tutucularına sahip olmalı."""
        import re as _re
        from lyta.i18n import CATALOGS

        ref_keys = set(CATALOGS["tr"].keys())
        ph_re = _re.compile(r"\{([a-zA-Z0-9_]+)\}")
        for lang in ("en", "de"):
            keys = set(CATALOGS[lang].keys())
            self.assertEqual(keys, ref_keys, f"{lang} kataloğunda eksik/fazla anahtar var")
            for k in ref_keys:
                self.assertEqual(
                    set(ph_re.findall(CATALOGS[lang][k])),
                    set(ph_re.findall(CATALOGS["tr"][k])),
                    f"{lang}.{k} format placeholder uyumsuz",
                )

    def test_standards_and_units(self) -> None:
        from lyta.core.standards import PROJ_FIRST_ANGLE, PROJ_THIRD_ANGLE, resolve_standard
        from lyta.core.units import UNIT_INCH, UNIT_MM, fmt_inch_fraction, fmt_length, to_display

        self.assertEqual(resolve_standard("AUTO", "tr").projection, PROJ_FIRST_ANGLE)
        self.assertEqual(resolve_standard("AUTO", "de").projection, PROJ_FIRST_ANGLE)
        self.assertEqual(resolve_standard("AUTO", "en").projection, PROJ_THIRD_ANGLE)
        self.assertEqual(resolve_standard("AUTO", "tr").paper_size, "A4")
        self.assertEqual(resolve_standard("AUTO", "en").paper_size, "LETTER")
        self.assertAlmostEqual(to_display(25.4, UNIT_INCH), 1.0, places=5)
        self.assertEqual(fmt_length(100.0, UNIT_MM), "100")
        self.assertEqual(fmt_inch_fraction(25.4), '1"')
        self.assertEqual(fmt_inch_fraction(12.7), '1/2"')

    def test_section_hatch_continuous_walls_and_multilang(self) -> None:
        """Kesit A-A içinde 45° ANSI31 tarama, sürekli kapalı profil, EKSEN/GIZLI katmanları ve TR/EN/DE çıktıları."""
        import re as _re

        with tempfile.TemporaryDirectory() as td:
            src_dir = pathlib.Path(td) / "DSTV"
            src_dir.mkdir()
            (src_dir / "BPLK_1.nc1").write_text(L_BENT_PLATE_NC1, encoding="utf-8")

            for lang, expected_view, expected_sec in (
                ("tr", "ÜST GÖRÜNÜŞ", "KESİT A-A"),
                ("en", "TOP VIEW", "SECTION A-A"),
                ("de", "DRAUFSICHT", "SCHNITT A-A"),
            ):
                out_dir = pathlib.Path(td) / f"Out_{lang}"
                s = Settings(
                    output_format="DXF",
                    bend_section_only=True,
                    dxf_export_overview=False,
                    export_bend_pdf=False,
                    language=lang,
                    drawing_standard="AUTO",
                )
                eng = LytaEngine(s)
                parts = eng.analyze_directory(str(src_dir))
                rep = eng.convert(parts, source_dir=str(src_dir), output_dir=str(out_dir))
                self.assertEqual(rep.ok, 1)
                dxf_path = next(out_dir.glob("*.dxf"))
                doc = ezdxf.readfile(str(dxf_path))
                msp = doc.modelspace()

                # 1. TARAMA katmanında ANSI31 45° HATCH var ve kesilen delikler hariç birden fazla dolu alt-dörtgen var
                hatches = [e for e in msp.query("HATCH") if e.dxf.layer == "TARAMA"]
                self.assertGreaterEqual(len(hatches), 1)
                self.assertEqual(hatches[0].dxf.pattern_name, "ANSI31")
                self.assertGreaterEqual(len(hatches[0].paths), 3)

                # 2. KESIT katmanında kapalı sürekli LWPOLYLINE profili var (yarık gibi kopuk değil)
                closed_kesit = [e for e in msp.query("LWPOLYLINE") if e.dxf.layer == "KESIT" and e.closed]
                self.assertGreaterEqual(len(closed_kesit), 3)

                # 3. EKSEN ve GIZLI katmanları doğru çizgi tipleriyle tanımlı
                self.assertEqual(doc.layers.get("EKSEN").dxf.linetype, "CENTER")
                self.assertEqual(doc.layers.get("GIZLI").dxf.linetype, "DASHED")

                # 4. Aktif dilde teknik resim başlıkları
                raw_t = " | ".join(e.dxf.text for e in msp.query("TEXT"))
                dec_t = _re.sub(r"\\U\+([0-9A-Fa-f]{4})", lambda m: chr(int(m.group(1), 16)), raw_t)
                self.assertIn(expected_view, dec_t)
                self.assertIn(expected_sec, dec_t)

    def test_ui_live_language_switch(self) -> None:
        """MainWindow canlı dil değişimi (TR -> EN -> DE -> TR) hatasız çalışmalı."""
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from lyta.ui import MainWindow

        app = QApplication.instance() or QApplication([])
        self.assertIsNotNone(app)
        with tempfile.TemporaryDirectory() as tmp_app:
            orig = os.environ.get("APPDATA")
            os.environ["APPDATA"] = tmp_app
            try:
                w = MainWindow()
                w._switch_language("en")
                self.assertEqual(w.btn_settings.text(), "Settings")
                self.assertEqual(w.nav.item(6).text(), "About")
                w._switch_language("de")
                self.assertEqual(w.btn_settings.text(), "Einstellungen")
                w._switch_language("tr")
                self.assertEqual(w.btn_settings.text(), "Ayarlar")
                w.close()
            finally:
                if orig is not None:
                    os.environ["APPDATA"] = orig

    def test_dxf_line_arc_and_clean_layer_zero(self) -> None:
        """Varsayılan kesim DXF'i LWPOLYLINE içermemeli (yalnızca LINE+ARC+CIRCLE), katman 0 ve boş katman olmadan üretilmeli."""
        with tempfile.TemporaryDirectory() as td:
            src_dir = pathlib.Path(td) / "DSTV"
            out_def = pathlib.Path(td) / "OutDefault"
            out_poly = pathlib.Path(td) / "OutPoly"
            src_dir.mkdir()
            # Düz sac (4 kenar + 2 dairesel delik) ve gerçek 7-token DSTV oval slotlu düz sac
            slot_plate = FLAT_PLATE_NC1.replace("PL1\n  PL1", "SL1\n  SL1").replace(
                "  v      50.00u     75.00      18.00       0.00\n  v     150.00u     75.00      18.00       0.00",
                "  v      50.00u     75.00      14.00       0.00l     12.00       0.00       0.00\n"
                "  v     140.00u     75.00      14.00       0.00l     12.00       0.00       0.00",
            )
            (src_dir / "PL1.nc1").write_text(FLAT_PLATE_NC1, encoding="utf-8")
            (src_dir / "SL1.nc1").write_text(slot_plate, encoding="utf-8")

            # 1. Varsayılan: LINE_ARC + katman 0 + display kapalı => sıfır LWPOLYLINE, sıfır boş katman
            s_def = Settings(
                output_format="DXF",
                dxf_include_display=False,
                dxf_export_overview=False,
                export_bend_pdf=False,
                bend_line="NONE",
            )
            eng_def = LytaEngine(s_def)
            parts = eng_def.analyze_directory(str(src_dir))
            rep = eng_def.convert(parts, source_dir=str(src_dir), output_dir=str(out_def))
            self.assertEqual(rep.ok, 2)

            pl_dxf = next(p for p in out_def.glob("*.dxf") if "PL1" in p.name)
            doc_pl = ezdxf.readfile(str(pl_dxf))
            msp_pl = doc_pl.modelspace()
            self.assertEqual(len(list(msp_pl.query("LWPOLYLINE"))), 0)
            self.assertEqual(len(list(msp_pl.query("LINE"))), 4)
            self.assertEqual(len(list(msp_pl.query("CIRCLE"))), 2)
            self.assertTrue(all(e.dxf.layer == "0" for e in msp_pl))
            # Düz sacta kullanılmayan teknik resim katmanları olmamalı
            lyr_names = {l.dxf.name for l in doc_pl.layers}
            self.assertNotIn("KESIT", lyr_names)
            self.assertNotIn("TARAMA", lyr_names)

            # Slotlu parçada her slot 2 LINE + 2 ARC olarak patlatılmalı (0 LWPOLYLINE)
            sl_dxf = next(p for p in out_def.glob("*.dxf") if "SL1" in p.name)
            doc_b = ezdxf.readfile(str(sl_dxf))
            msp_b = doc_b.modelspace()
            self.assertEqual(len(list(msp_b.query("LWPOLYLINE"))), 0)
            self.assertEqual(len(list(msp_b.query("ARC"))), 4)   # 2 slot × 2 yarım daire yay
            self.assertEqual(len(list(msp_b.query("LINE"))), 8)  # 4 dış kenar + 2 slot × 2 düz kenar

            # 2. Opsiyonel: LWPOLYLINE + CUT katmanı seçildiğinde çalışmalı
            s_poly = Settings(
                output_format="DXF",
                dxf_geometry_mode="LWPOLYLINE",
                dxf_cut_layer="CUT",
                dxf_include_display=False,
                dxf_export_overview=False,
                export_bend_pdf=False,
                bend_line="NONE",
            )
            eng_poly = LytaEngine(s_poly)
            parts2 = eng_poly.analyze_directory(str(src_dir))
            eng_poly.convert(parts2, source_dir=str(src_dir), output_dir=str(out_poly))
            pl_poly = next(p for p in out_poly.glob("*.dxf") if "PL1" in p.name)
            doc_p = ezdxf.readfile(str(pl_poly))
            polys = list(doc_p.modelspace().query("LWPOLYLINE"))
            self.assertEqual(len(polys), 1)
            self.assertEqual(polys[0].dxf.layer, "CUT")


class TestLProfileOption(unittest.TestCase):
    def test_l_profile_matches_bll_when_enabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            bll = pathlib.Path(tmp) / "bll.nc1"
            ang = pathlib.Path(tmp) / "l.nc1"
            bll.write_text(L_BENT_PLATE_NC1, encoding="utf-8")
            ang.write_text(L_BENT_PLATE_NC1.replace("BLL8*80*120", "L120*80*8"), encoding="utf-8")
            self.assertEqual(analyze_file(str(ang), Settings()).kind, "SKIP")
            on = Settings(convert_l=True)
            r_l, r_b = analyze_file(str(ang), on), analyze_file(str(bll), on)
            self.assertEqual(r_l.kind, "BENT")
            self.assertEqual(r_l.output_lines, r_b.output_lines)

    def test_u_leg_holes_measured_from_heel_with_tekla_o_contour(self):
        """Tekla: u konturu 'o', delikler 'u' bayraklı; iki kolda da Y topuktan ölçülür."""
        nc = L_BENT_PLATE_NC1.replace("  u       0.00u ", "  u       0.00o ")
        self.assertNotEqual(nc, L_BENT_PLATE_NC1)
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp) / "u.nc1"
            p.write_text(nc, encoding="utf-8")
            info = analyze_file(str(p), Settings()).bend_info
            self.assertEqual({h["s_heel"] for h in info["holes_3d"] if h["face"] == "u"}, {70.0})


class TestQtyReport(unittest.TestCase):
    def _read(self, text, marks):
        from lyta.core.qty_report import read_qty_report
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp) / "r.xsr"
            p.write_bytes(text.encode("cp1254"))
            return read_qty_report(str(p), marks)

    def test_cut_list_sums_split_rows(self):
        rep = self._read(
            "KESİM           ADET      MAL. CİNSİ        (mm)\n"
            "YPL/20             1      PL20*140          636\n"
            "Toplam    1 parça        PL20*140 Kesilecek 636mm\n"
            "YPL/20             1      PL20*140          635\n"
            "YPL/16            27      L190*80*5         140\n", {"YPL/20", "YPL/16"})
        self.assertEqual(rep.quantities, {"YPL/20": 2, "YPL/16": 27})

    def test_lyta_report_counts_physical_parts(self):
        rep = self._read(
            "LYTA|1|END\nP|YPL/16   |L190*80*5  |END\nP|YPL/16   |L190*80*5  |END\n"
            "P|YPL/17(?)|L200*80*5  |END\nP|X/1      |HEA100     |END\n", {"YPL/16", "YPL/17"})
        self.assertEqual(rep.quantities, {"YPL/16": 2, "YPL/17": 1})
        self.assertEqual(rep.stale, {"YPL/17"})

    def test_tekla_part_list_and_assembly_list(self):
        rep = self._read(
            "PARTS LIST FOR CONTRACT NO:   1        Page: 1\n"
            "    PartPos    Profile      No.   Material     Length\n"
            "    PL/6      PL3*113       792   S235JR           53\n", {"PL/6"})
        self.assertEqual(rep.quantities, {"PL/6": 792})
        rep = self._read("    Assembly   Part        No.    Profile\n               PL/6       2       PL3\n", {"PL/6"})
        self.assertEqual(rep.error, "assembly")


class TestTeklaInstall(unittest.TestCase):
    def test_finds_old_and_new_layouts_and_installs(self):
        from lyta.tekla_install import TEMPLATE_NAME, find_tekla_versions
        with tempfile.TemporaryDirectory() as tmp:
            new, old = pathlib.Path(tmp) / "Trimble", pathlib.Path(tmp) / "Tekla"
            (new / "2026.0/Environments/default/Steel/Detailing/ReportsAndTemplates").mkdir(parents=True)
            (new / "2026.0/Environments/common/system").mkdir(parents=True)
            (old / "19.0/Environments/default/system").mkdir(parents=True)
            macros = old / "19.0/Environments/Common/macros/modeling"
            macros.mkdir(parents=True)
            vers = find_tekla_versions([new, old])
            self.assertEqual([(v.name, len(v.folders), v.state) for v in vers], [("2026.0", 1, "none"), ("19.0", 1, "none")])
            for v in vers:
                v.install()
                self.assertEqual(v.state, "ok")
            self.assertEqual({p.name for p in macros.iterdir()}, {"Lyta_Plaka.cs", "Lyta_Plaka.bmp", "Lyta_Plaka_big.bmp"})
            self.assertIn(b"CreateNCFilesFromSelected", (macros / "Lyta_Plaka.cs").read_bytes())
            for v in vers:      # Tekla 2025 `outputencoding` satırı olan şablonu yükleyemiyor
                txt = (v.folders[0] / TEMPLATE_NAME).read_text("ascii")
                self.assertIn("version = 3.21;", txt)
                self.assertNotIn("outputencoding", txt)
                self.assertNotIn("usepagebreaks", txt)
            (vers[0].folders[0] / TEMPLATE_NAME).write_text("x")
            self.assertEqual(vers[0].state, "old")
            vers[0].remove()
            self.assertEqual(vers[0].state, "none")

    def test_folder_link(self):
        from lyta.core.qty_report import is_folder_link
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp) / "Lyta.lyta"
            p.write_text("LYTA|FOLDER|END\n")
            self.assertTrue(is_folder_link(str(p)))
            p.write_text("LYTA|1|END\n")
            self.assertFalse(is_folder_link(str(p)))

    def test_version_compare(self):
        from lyta.core.updater import is_newer
        self.assertTrue(is_newer("v1.10.0", "1.9.9"))
        self.assertFalse(is_newer("1.2.3", "1.2.3"))
        self.assertFalse(is_newer("", "1.2.3"))

    def test_rotated_view_is_never_mirrored(self) -> None:
        """90° döndürülen çizimde köşe sırası korunmalı; ters dönerse büküm yönü yanlış okunur."""
        from lyta.exporters.pdf_bend_sheet import turn90
        box = (10.0, 5.0, 210.0, 1505.0)
        for clockwise in (True, False):
            (ax, ay), (bx, by), (cx, cy) = (
                turn90(x, y, box, clockwise) for x, y in ((10.0, 5.0), (210.0, 5.0), (10.0, 1505.0))
            )
            self.assertAlmostEqual((bx - ax) * (cy - ay) - (cx - ax) * (by - ay), 200.0 * 1500.0)
            self.assertTrue(min(ax, ay, bx, by, cx, cy) >= 0.0)

    def test_ui_natural_order_and_hole_text(self) -> None:
        """Pozlar doğal sırayla dizilmeli; delikler çap ve sayıya göre özetlenmeli."""
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from lyta.core.models import Hole
        from lyta.ui.main_window import MainWindow
        from lyta.ui.widgets import natural_key
        self.assertEqual(
            sorted(["PL/278", "PL/28", "K10", "PL/29"], key=natural_key), ["K10", "PL/28", "PL/29", "PL/278"]
        )
        holes = [Hole(0, 0, 18), Hole(5, 0, 18), Hole(0, 9, 14, ey=8)]
        self.assertEqual(MainWindow._hole_text(holes), "<b>1 × Ø14×22</b> · <b>2 × Ø18</b>")


    def test_mark_stays_on_solid_material(self) -> None:
        """Yazı iç boşluğa, çentiğe veya deliğe gelmemeli; yer yoksa hiç konmamalı."""
        from lyta.core.marking import place_mark_text
        from lyta.core.models import Hole
        # Ortasında büyük boşluk olan çerçeve: yazı yalnız kenar bandına sığar
        outer = [(0.0, 0.0), (300.0, 0.0), (300.0, 200.0), (0.0, 200.0)]
        window = [(40.0, 40.0), (260.0, 40.0), (260.0, 160.0), (40.0, 160.0)]
        x0, y0, x1, y1 = place_mark_text(outer, [], "PLK-1", 10, inner=[window])["rect"]
        self.assertTrue(x1 <= 40 or x0 >= 260 or y1 <= 40 or y0 >= 160)
        self.assertTrue(x0 >= 0 and y0 >= 0 and x1 <= 300 and y1 <= 200)
        # L biçimli sac: dış ölçü kutusunun ortası parçanın dışındadır
        ell = [(0.0, 0.0), (300.0, 0.0), (300.0, 60.0), (60.0, 60.0), (60.0, 300.0), (0.0, 300.0)]
        x0, y0, x1, y1 = place_mark_text(ell, [], "PLK-1", 10)["rect"]
        self.assertTrue(x1 <= 60 or y1 <= 60)
        # Ortası delik küçük pul: okunur boyda yer yok
        square = [(0.0, 0.0), (40.0, 0.0), (40.0, 40.0), (0.0, 40.0)]
        self.assertIsNone(place_mark_text(square, [Hole(20.0, 20.0, 26.0)], "PLK-10", 10))

    def test_ui_tekla_warning(self) -> None:
        """Eksik bağlantı uyarı simgesini açmalı, tıklama kurmalı; bilerek kapatılan sürüm uyarmamalı."""
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from unittest import mock
        from PySide6.QtWidgets import QApplication
        from lyta import tekla_install as ti
        from lyta.ui import main_window as mw
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            ver = ti.TeklaVersion("2026.0", [pathlib.Path(tmp)])
            with (
                mock.patch.object(ti, "find_tekla_versions", return_value=[ver]),
                mock.patch.object(ti, "register_file_association"),
                mock.patch.object(ti, "registered_command", return_value=""),
                mock.patch.object(ti, "_open_command", return_value="x"),
                mock.patch.object(mw.core.Settings, "load", return_value=Settings()),
                mock.patch.object(mw.core.Settings, "save"),
                mock.patch.object(mw, "show_info"),
            ):
                w = mw.MainWindow()
                app.processEvents()
                w.tekla_page.refresh()
                self.assertFalse(w.btn_tekla.isHidden())
                w.btn_tekla.click()
                self.assertEqual(ver.state, "ok")
                self.assertTrue(w.btn_tekla.isHidden())
                w.tekla_page._remove(ver)
                self.assertEqual(ver.state, "none")
                self.assertTrue(w.btn_tekla.isHidden())
                self.assertEqual(w.s.tekla_skip, ["2026.0"])



def _plate(piece: str, qty: int, thk: float, pts, holes=(), material: str = "S235JR") -> str:
    """Basit düz sac NC1 metni."""
    w, h = max(p[0] for p in pts), max(p[1] for p in pts)
    head = ["ST", "  1", f"  {piece}", "  1", f"  {piece}", f"  {material}", f"  {qty}", f"  PL{thk:g}", "  B"]
    head += [f"{v:11.2f}" for v in (w, h, thk, thk, thk, 0, 0, 0, 0, 0, 0, 0)] + [""] * 4 + ["AK"]
    ring = [*pts, pts[0]]
    head += [f"  v{x:11.2f}u{y:10.2f}       0.00" if not i else f"   {x:11.2f} {y:10.2f}       0.00" for i, (x, y) in enumerate(ring)]
    if holes:
        head += ["BO"] + [f"  v{x:11.2f}u{y:10.2f}{d:11.2f}" for x, y, d in holes]
    return "\n".join(head + ["EN", ""])


def _rect(w: float, h: float):
    return [(0, 0), (w, 0), (w, h), (0, h)]


class RevisionTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.old = pathlib.Path(tmp.name) / "Job REV01" / "DSTV"
        self.new = pathlib.Path(tmp.name) / "Job REV02" / "DSTV"
        holes = [(30, 30, 18), (30, 70, 18)]
        for folder, parts in (
            (self.old, [("A", 10, 8, _rect(200, 100), holes), ("B", 5, 8, _rect(150, 90)), ("C", 4, 8, _rect(90, 90)),
                        ("D", 7, 6, _rect(300, 50)), ("E", 9, 8, _rect(120, 80), [(20, 20, 14)])]),
            (self.new, [("A", 12, 8, _rect(200, 100), holes), ("B", 5, 10, _rect(150, 90)), ("X", 4, 8, _rect(90, 90)),
                        ("E", 9, 8, _rect(80, 120), [(60, 20, 14)]), ("F", 2, 8, _rect(400, 40))]),
        ):
            folder.mkdir(parents=True)
            for p in parts:
                (folder / f"{p[0]}.nc1").write_text(_plate(*p))
        self.s = Settings()

    def test_compare_revisions(self) -> None:
        items = {i.piece: i for i in LytaEngine(self.s).compare(str(self.old), str(self.new))}
        self.assertEqual(
            {k: (i.status, i.to_cut) for k, i in items.items()},
            {"A": ("QTY", 2), "B": ("CHANGED", 5), "X": ("RENAMED", 0), "D": ("REMOVED", 0),
             "E": ("SAME", 0), "F": ("NEW", 2)},      # E yalnız 90° dönmüş
        )
        self.assertIn("8 → 10", items["B"].reasons[0])

    def test_small_shift_is_a_change(self) -> None:
        (self.new / "A.nc1").write_text(_plate("A", 10, 8, _rect(200, 100), [(30.5, 30, 18), (30, 70, 18)]))
        items = {i.piece: i for i in LytaEngine(self.s).compare(str(self.old), str(self.new))}
        self.assertEqual((items["A"].status, items["A"].to_cut), ("CHANGED", 10))

    def test_delta_is_applied_and_fully_undone(self) -> None:
        from lyta.core.compare import active_delta, apply_delta, clear_delta, folder_stamp
        eng = LytaEngine(self.s)
        self.s.set_override(str(self.new / "F.nc1"), PartOverride(include=False))     # kullanıcı çıkarmıştı
        self.s.set_override(str(self.new / "B.nc1"), PartOverride(material="SS"))
        before = dict(self.s.overrides)
        items = eng.compare(str(self.old), str(self.new))
        apply_delta(self.s, str(self.new), str(self.old), items, eng.analyze_directory(str(self.new)))
        got = {r.piece: r.qty for r in eng.analyze_directory(str(self.new)) if r.kind == "PLATE"}
        self.assertEqual(got, {"A": "2", "B": "5"})
        self.assertEqual(active_delta(self.s, str(self.new))["stamp"], folder_stamp(str(self.new)))
        (self.new / "A.nc1").write_text(_plate("A", 99, 8, _rect(200, 100)))
        self.assertNotEqual(active_delta(self.s, str(self.new))["stamp"], folder_stamp(str(self.new)))
        self.assertTrue(clear_delta(self.s, str(self.new)))
        self.assertEqual(self.s.overrides, before)
        self.assertEqual(self.s.deltas, {})

    def test_suggest_previous(self) -> None:
        from lyta.core.compare import suggest_previous
        self.assertEqual(suggest_previous(str(self.new)), str(self.old))
        self.assertEqual(suggest_previous(str(self.old)), "")

    def test_area_and_cut_length_with_arcs(self) -> None:
        import math
        from lyta.core.shape import Shape
        from lyta.core.models import Hole
        # 100×60 sac, bir köşesi R20 yuvarlak; bir Ø10 delik ve bir 10×30 oval
        q = math.tan(math.pi / 8)
        sh = Shape([(0, 0, 0), (80, 0, q), (100, 20, 0), (100, 60, 0), (0, 60, 0)], [], [Hole(20, 20, 10), Hole(50, 30, 10, 20, 0)])
        self.assertAlmostEqual(sh.area, 6000 - 400 * (1 - math.pi / 4) - 25 * math.pi - (200 + 25 * math.pi), places=3)
        self.assertAlmostEqual(sh.cut_length, 320 - 40 + 10 * math.pi + 10 * math.pi + (10 * math.pi + 40), places=3)

    def test_cut_warnings(self) -> None:
        def warn(holes, thk=10):
            p = self.new / "W.nc1"
            p.write_text(_plate("W", 1, thk, _rect(200, 100), holes))
            return analyze_file(str(p), Settings(language="en")).warnings
        self.assertEqual(warn([(50, 50, 12), (100, 50, 12)]), [])
        self.assertIn("small", warn([(50, 50, 8)])[0])
        self.assertIn("edge", warn([(9, 50, 12)])[0])
        self.assertIn("cuts through", warn([(4, 50, 12)])[0])
        self.assertIn("Two holes", warn([(50, 50, 12), (65, 50, 12)])[0])

    def test_package_contents(self) -> None:
        import zipfile
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        _app = QApplication.instance() or QApplication([])
        eng = LytaEngine(Settings(output_format="DXF"))
        parts = eng.analyze_directory(str(self.new))
        rep = eng.convert(parts, str(self.new), str(self.new / "out"))
        names = zipfile.ZipFile(eng.build_package(rep, parts, str(self.new))).namelist()
        self.assertEqual(sum(n.startswith("DXF/") for n in names), 5)
        self.assertTrue({"tum_kesimler.dxf", "kontrol_foyu.pdf", "parca_listesi.csv", "malzeme_ozeti.csv", "resimli_parca_listesi.pdf"} <= set(names))

    def test_check_sheet_pages_by_thickness(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtPdf import QPdfDocument
        from PySide6.QtWidgets import QApplication
        from lyta.exporters.pdf_check_sheet import export_check_pdf
        _app = QApplication.instance() or QApplication([])
        parts = []
        for i in range(17):        # 16 parça 10 mm (iki sayfa), 1 parça 20 mm
            p = self.new / f"C{i}.nc1"
            p.write_text(_plate(f"C{i}", 2, 20 if i == 16 else 10, _rect(200 + i, 100), [(50, 50, 22)]))
            parts.append(analyze_file(str(p), Settings()))
        out = str(self.new / "kontrol.pdf")
        export_check_pdf(parts, out, "Demo")
        doc = QPdfDocument()
        doc.load(out)
        self.addCleanup(doc.close)
        self.assertEqual(doc.pageCount(), 3)      # çevrimdışı ekranda yazı tipi yok: metin okunamaz

    def test_update_is_verified_and_reversible(self) -> None:
        import hashlib
        import io
        from unittest import mock
        from lyta.core import updater
        exe = self.new / "Lyta.exe"
        exe.write_bytes(b"old")

        def fake(good):
            def _open(url, timeout):
                body = b"new" if url.endswith(".exe") else hashlib.sha256(b"new" if good else b"x").hexdigest().encode()
                resp = io.BytesIO(body)
                resp.headers = {"Content-Length": str(len(body))}
                return resp
            return _open

        with mock.patch.object(updater, "_open", fake(False)), self.assertRaises(ValueError):
            updater.download_update("9.0.0", str(exe) + ".new")
        self.assertFalse(pathlib.Path(str(exe) + ".new").exists())
        with mock.patch.object(updater, "_open", fake(True)):
            new = updater.download_update("9.0.0", str(exe) + ".new")
        updater.swap_executable(new, str(exe))
        self.assertEqual(exe.read_bytes(), b"new")
        with self.assertRaises(OSError):      # yeni dosya yoksa eskisi yerinde kalmalı
            updater.swap_executable(str(exe) + ".yok", str(exe))
        self.assertEqual(exe.read_bytes(), b"new")
        with self.assertRaises(ValueError):
            updater.download_update("9.0.0/../x", str(exe) + ".new")



class TeklaBendTests(unittest.TestCase):
    """Tekla'nın açtığı (KA) parçalar: 140 × 60 dış ölçülü, 6 mm, iç radyüs 6."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = pathlib.Path(tmp.name) / "K.nc1"
        self._write(90.0, 135.07, 190.14, 6.0)

    def _write(self, angle: float, x: float, length: float, radius: float) -> None:
        txt = _plate("K", 1, 6, _rect(length, 110), [(30, 25, 17.5)])
        ka = f"KA\n{x:11.2f}{0:10.2f}{x:11.2f}{110:11.2f}{angle:11.2f}{radius:11.2f}\nEN\n"
        self.path.write_text(txt.replace("EN\n", ka))

    def _legs(self, s: Settings) -> tuple[list[float], float]:
        from lyta.core.section import compute_bend_section_data
        res = analyze_file(str(self.path), s)
        segs = compute_bend_section_data(res)["section_1to1"]["segments"]
        return [g["outer_length"] for g in segs], res.length

    def test_outer_dimensions_survive_every_deduction_mode(self) -> None:
        manual = Settings()
        manual.set_override(str(self.path), PartOverride(bd_mm=5.0))
        for s, flat in (
            (Settings(), 190.14),
            (Settings(apply_bend_deduction=False), 200.0),
            (Settings(recalc_ka=True), 194.0),
            (Settings(recalc_ka=True, bend_method="DIN6935"), 188.49),
            (Settings(recalc_ka=True, bend_method="TFACTOR", t_factor=2.0), 188.0),
            (manual, 195.0),
        ):
            legs, length = self._legs(s)
            self.assertAlmostEqual(length, flat, delta=0.03)
            self.assertAlmostEqual(legs[0], 140.0, delta=0.03)
            self.assertAlmostEqual(legs[1], 60.0, delta=0.03)

    def test_sharp_fold_follows_centre_line(self) -> None:
        self._write(-90.0, 137.0, 194.0, 0.0)
        legs, length = self._legs(Settings())
        self.assertEqual((legs, length), ([140.0, 60.0], 194.0))

    def test_rounded_section_area(self) -> None:
        import math
        from lyta.core.section import compute_bend_section_data, compute_section_solid_quads
        from lyta.core.shape import ring_area
        g = compute_bend_section_data(analyze_file(str(self.path), Settings(bend_method="DIN6935")))["section_1to1"]
        area = ring_area([(x, y, 0.0) for x, y in g["outline"]])
        exact = 6.0 * (128.0 + 48.0) + math.pi / 4.0 * (12.0**2 - 6.0**2)
        self.assertAlmostEqual(area, exact, delta=0.01 * exact)
        quads = sum(ring_area([(x, y, 0.0) for x, y in q]) for q in compute_section_solid_quads({**g, "sec_holes": []}))
        self.assertAlmostEqual(quads, area, places=2)

    def test_radius_is_drawn_only_when_chosen(self) -> None:
        from lyta.core.section import compute_bend_section_data
        for s, radius in (
            (Settings(), 0.0),
            (Settings(bend_method="TFACTOR"), 0.0),
            (Settings(bend_method="DIN6935"), 6.0),
            (Settings(bend_method="KFACTOR", radius_from_file=False, inner_radius=3.0), 3.0),
        ):
            for only in (False, True):
                s.bend_section_only = only
                res = analyze_file(str(self.path), s)
                g = compute_bend_section_data(res)["section_1to1"]
                self.assertEqual(res.bend_info["bends"][0].radius, radius)
                self.assertEqual(len(g["outline"]) == 6, radius == 0.0)

    def test_flat_size_is_marked_approximate_only_without_radius(self) -> None:
        from lyta.core.section import compute_bend_section_data
        for s, approx in (
            (Settings(), False),                    # Tekla'nın kendi açınımı
            (Settings(recalc_ka=True), True),
            (Settings(recalc_ka=True, bend_method="DIN6935"), False),
            (Settings(recalc_ka=True, apply_bend_deduction=False), False),
        ):
            self.assertEqual(compute_bend_section_data(analyze_file(str(self.path), s))["flat_approx"], approx)

    def test_old_settings_keep_their_cut_size(self) -> None:
        import json
        f = self.path.with_suffix(".json")
        for only, method in ((False, "DIN6935"), (True, "SHARP")):
            f.write_text(json.dumps({"settings_version": 121, "bend_method": "DIN6935", "bend_section_only": only}))
            self.assertEqual(Settings.load(str(f)).bend_method, method)
        f.write_text(json.dumps({"settings_version": 220, "bend_method": "DIN6935", "bend_section_only": True}))
        self.assertEqual(Settings.load(str(f)).bend_method, "DIN6935")

    def test_dxf_text_is_readable(self) -> None:
        from lyta.exporters import export_dxf
        s = Settings(language="tr")
        out = str(self.path) + ".dxf"
        export_dxf(analyze_file(str(self.path), s), s, out)
        raw = pathlib.Path(out).read_bytes()
        self.assertNotIn(b"\\U+", raw)
        self.assertIn("KESİT A-A".encode("cp1254"), raw)
        self.assertIn(b"ANSI_1254", raw)

    def test_fmt_mm(self) -> None:
        from lyta.core.utils import fmt_mm
        self.assertEqual([fmt_mm(v) for v in (17.5, 74.84, 190.0, 8.02, 0.05, -0.01, -2.25)],
                         ["17.5", "74.8", "190", "8", "0.1", "0", "-2.3"])


if __name__ == "__main__":
    unittest.main()
