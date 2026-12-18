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


if __name__ == "__main__":
    unittest.main()
