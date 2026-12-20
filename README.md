# Lyta Nest Converter

[![CI](https://github.com/ADLMedia/Lyta/actions/workflows/ci.yml/badge.svg)](https://github.com/ADLMedia/Lyta/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/ADLMedia/Lyta)](https://github.com/ADLMedia/Lyta/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](pyproject.toml)

Tekla Structures DSTV (`.nc1`) sac ve bükümlü plaka dosyalarını **CNC lazer / plazma kesim** ve **abkant (press-brake)** atölyeleri için **1:1 ölçekli DXF (R2000)**, **NC1** ve **A4 Abkant Büküm Föyü (PDF)** çıktılarına dönüştüren bağımsız masaüstü uygulaması ve Python dönüştürme motoru.

## Ekran Görüntüleri ve Örnek Çıktılar

> Arayüz ekran görüntüleri ve örnek A4 Abkant Büküm Föyü PDF görselleri [`docs/images/`](docs/images/) klasörüne eklenmek üzere hazırlanmıştır:
>
> | Ana Arayüz ve 2B Önizleme | A4 Abkant Büküm Föyü (PDF) |
> | --- | --- |
> | `docs/images/ui-main.png` *(eklenecek)* | `docs/images/pdf-bend-sheet.png` *(eklenecek)* |

## Özellikler

- **Çoklu Dil ve Teknik Resim Standartları (`TR` / `EN` / `DE`):**
  - **Türkçe, English ve Deutsch** arayüz + DXF + PDF desteği (üst çubuktan anlık geçiş).
  - **`ISO 128 / DIN` (1. Açı · A4 PDF)** ve **`ASME Y14.3 / ANSI` (3. Açı · US Letter PDF)** teknik resim standartları, standart izdüşüm sembolleri ve 45° `ANSI31` taramalı `KESİT A-A` (sürekli duvarlar + taranmamış delik boşlukları + `CENTER` eksenleri + `DASHED` gizli çizgiler).
  - **Imperial Hazır Birim Altyapısı (`lyta/core/units.py`):** Metrik (`mm`) aktif, 3. aşama Imperial (`inç`) mimarisi hazır.
- **Tek Dosya Portable Kullanım (`Lyta.exe`):** Windows 10/11 (64-bit) üzerinde kurulum veya Python gerektirmeden doğrudan çalışır. `Lyta.exe` yanına `settings.json` koyulduğunda ayarları USB/taşınabilir klasörden, aksi halde `%APPDATA%\Lyta\settings.json` üzerinden saklar.
- **Düz Sac ve Bükümlü Plaka Desteği:**
  - `PL` / `BL` (isteğe bağlı `FL`) düz sacları otomatik tanır, profil adını `PL` yapar, malzeme eşler (`MS` / `SS` / `AL`).
  - Hem Tekla `L` profillerini (`BLL...`) hem de Tekla'dan hazır açınımlı gelen `KA` bloklu bükümlü plakaları (90° dışı açılar ve çoklu bükümler dahil) destekler.
- **Esnek Büküm Modları:**
  - **Otomatik Büküm Uzama Düşümü:** DIN 6935, sabit K-faktörü veya kalınlık katsayısı (`n × t`).
  - **Düşümsüz Açınım (`BD = 0 mm`):** Hem `L` hem `KA` bükümlü plakalarda sac küçültülmeden tam dış kol toplamı olarak açınım alma.
  - **Sadece 3 Görünüş + Kesit Modu:** Bükümlü parçalarda açınım (`CUT`) üretmeden, bükümcünün kendi kalıbına göre açınım alabilmesi için **gerçek 1:1 et kalınlıklı Üst Görünüş, Ön Görünüş, delik kesikli Kesit A-A ve `A-A` kesit işaretleri** çıkarma (hem tekil DXF'te hem `tum_kesimler.dxf` içinde).
- **1:1 Ölçekli DXF Çıktıları ve Klasörleme:**
  - Tüm açınım ve kesit geometrileri gerçek **1:1 mm** ölçeğinde ve tam Türkçe karakterlerle (`ÇĞİÖŞÜçğıöşü`) çizilir.
  - **Kalınlık ve Bükümlü Alt Klasörleme:** Düz saclar `2mm\`, `5mm\`, `8mm\`, `10mm\` klasörlerine; bükümlüler ayrı `Bukumlu\` klasörüne ayrılır.
  - **Tüm Kesimler Özet DXF (`tum_kesimler.dxf`):** Tüm kesimleri kategorilere göre çerçevelenmiş, her parçası 1:1 ölçekli, poz + adet başlıklı ve dış ölçülü tek bir DXF dosyasında toplar.
  - Dosya adında malzeme (`MS` / `SS` / `AL`) ekleme/çıkarma seçeneği ve `parca_listesi.csv` desteği.
- **A4 Abkant Büküm Föyü (`abkant_bukum_foyu.pdf`):** Tüm bükümlü parçaları tek çok sayfalı A4 yatay PDF kitapçığında (açınım, dış/iç yüzey ölçülü + delikli `KESİT A-A` ve operatör büküm tablosu ile) toplar.
- **Dönüştürmeden Adet Düzenleme:** Tablodaki **Adet** sütununa çift tıklayarak veya parça panelinden adet değiştirilebilir; **`0` veya altına** çekilen parçalar için hiçbir çıktı (DXF/NC1/PDF/CSV) üretilmez.
- **Lazer Markalama:** İsteğe bağlı poz numarası, proje adı, özel yazı ve kesik/düz büküm çizgisi (`MARK` / `SCRIBE` / `2` katmanında vektör çizgi veya DXF TEXT).

## Mimari ve Klasör Yapısı

Ayrıntılı katman ve modül tasarımı için [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) belgesine bakın.

```text
Lyta/
├── lyta/
│   ├── core/          # Saf Python (stdlib) çekirdek: modeller, ayarlar, DSTV ayrıştırıcı, büküm, 3B kesit, standartlar, birimler
│   ├── i18n/          # Saf Python (stdlib) çoklu dil katalogları (TR / EN / DE)
│   ├── engine/        # Başsız (headless) dönüştürme motoru ve Python API (LytaEngine, ConversionReport)
│   ├── exporters/     # Genişletilebilir çıktı üreticileri (DXF, Özet DXF, NC1, CSV, A4/Letter PDF)
│   └── ui/            # PySide6 masaüstü arayüzü (tema, önizleme, diyaloglar, ana pencere)
├── assets/            # Uygulama ikonu (app.ico)
├── docs/              # Mimari dokümantasyon (ARCHITECTURE.md) ve görseller (images/)
├── tests/             # Otomatik regresyon testleri (unittest)
├── lyta_app.py        # Masaüstü uygulama başlatıcısı
├── pyproject.toml     # Paketleme ve test yapılandırması
└── build.ps1          # Tek dosya portable Lyta.exe derleme betiği
```

## Python Engine API Kullanımı (Başsız / Otomasyon)

`lyta.core` saf Python standart kütüphanesiyle, `lyta.engine` ise arayüz gerektirmeden (headless) çalışır:

```python
from lyta import LytaEngine, Settings

settings = Settings(
    output_format="DXF",
    dxf_group_by_thickness=True,
    dxf_export_overview=True,
    export_bend_pdf=False,
)
engine = LytaEngine(settings)
parts = engine.analyze_directory(r"C:\Projeler\DSTV_Plates")
report = engine.convert(parts, source_dir=r"C:\Projeler\DSTV_Plates", output_dir=r"C:\Cikti")
print(f"Tamamlandı: {report.ok} parça, özet DXF: {report.overview_path}")
```

## DXF Katman ve Renk Yapısı

| Katman | ACI Renk | İçerik |
| --- | --- | --- |
| `CUT` | 1 (Kırmızı) | 1:1 dış kontur, iç boşluklar, delik ve slotlar |
| `MARK` / `SCRIBE` / `2` | 2 (Sarı) | Büküm çizgileri ve lazer markalama yazıları |
| `OLCU` | 3 (Yeşil) | 1:1 dış en/boy ve kesit kol ölçülendirmeleri |
| `ETIKET` | 4 (Camgöbeği) | Parça başlıkları (`POZ`, `ADET`, kalınlık) ve büküm açıları |
| `CERCEVE` | 5 (Mavi) | Kategori dış çerçeveleri (`border`) |
| `KESIT` | 6 (Magenta) | 1:1 kıvrılmış yandan kesit (sürekli duvar) ve 3 görünüş konturları |
| `TARAMA` | 8 (Gri) | 45° `ANSI31` dolu çelik kesit taraması (delik içleri hariç) |
| `BASLIK` | 7 (Beyaz) | Proje ve kategori başlıkları |
| `PARCA_CERCEVE` | 8 (Gri) | Parça hücre çerçeveleri ve ayırıcı çizgiler |
| `GIZLI` | 9 (Açık Gri) | `DASHED` gizli delik ve kenar çizgileri |
| `EKSEN` | 30 (Turuncu) | `CENTER` delik ve slot eksen çizgileri |
| `KESIT_ISARET` | 30 (Turuncu) | `PHANTOM` `A - A` kesit kesme düzlemi, okları ve harfleri |

## İndirme ve Kullanım (Portable)

1. [GitHub Releases](https://github.com/ADLMedia/lyta/releases) sayfasından en güncel **`Lyta.exe`** dosyasını indirin.
2. Çift tıklayıp çalıştırın, Tekla DSTV (`.nc1`) klasörünü seçin, önizleme ve adetleri kontrol edip **Dönüştür** butonuna basın.

## Kaynak Koddan Çalıştırma, Test ve Derleme

```powershell
python -m pip install -r requirements.txt
python lyta_app.py
# veya modül olarak:
python -m lyta
```

Otomatik testleri çalıştırmak için:

```powershell
python -m unittest discover -s tests -v
```

Tek dosya portable `Lyta.exe` derlemek için:

```powershell
.\build.ps1
```

## Katkıda Bulunma, Güvenlik ve Lisans

- Katkı kuralları ve geliştirme akışı: [CONTRIBUTING.md](CONTRIBUTING.md)
- Güvenlik politikası ve özel bildirim: [SECURITY.md](SECURITY.md)
- Lisans: [MIT License](LICENSE) · Üçüncü parti kütüphane lisansları (PySide6 LGPLv3, ezdxf MIT vb.): [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)

## ADLMedia Tekla Araçları

- [**TeklaDowngrader**](https://github.com/ADLMedia/TeklaDowngrader) — Yeni sürüm Tekla Structures modellerini (2016–2026+) Tekla Structures 19.0 biçimine dönüştüren Windows masaüstü uygulaması.
- [**FerroCore**](https://github.com/ADLMedia/FerroCore) — Tekla Structures (19.0–2026.0) için çelik metraj, stok düşümü ve 2D CAD Kesim Föyü PDF uygulaması.
