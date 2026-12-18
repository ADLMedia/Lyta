"""
Lyta Exporters — Parça listesi CSV raporu (parca_listesi.csv).
"""
from __future__ import annotations

import csv
import os

def write_part_list_csv(rows: list[dict], folder: str) -> str:
    """Kesim kontrol / takip için parca_listesi.csv dosyasını yazar."""
    os.makedirs(folder, exist_ok=True)
    csv_path = os.path.join(folder, "parca_listesi.csv")
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Poz", "Malzeme", "Kalinlik (mm)", "Adet", "Bukumler", "Dosya Adi"])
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
