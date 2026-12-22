"""
Lyta Exporters — Parça listesi CSV raporu (parca_listesi.csv).
"""
from __future__ import annotations

import csv
import os

from lyta.i18n import t

def write_part_list_csv(rows: list[dict], folder: str, lang: str | None = None) -> str:
    """Kesim kontrol / takip için parca_listesi.csv dosyasını yazar."""
    os.makedirs(folder, exist_ok=True)
    csv_path = os.path.join(folder, t("out.file_csv", lang))
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow([t(f"csv.{k}", lang) for k in ("pos", "material", "thickness", "qty", "bends", "file")])
        for row in rows:
            w.writerow([
                row["Poz"],
                row["Malzeme"],
                row["Kalinlik"],
                row["Adet"],
                row.get("Bukumler", ""),
                row["Dosya"],
            ])
    return csv_path
