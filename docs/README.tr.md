[English](../README.md) | **Türkçe**

# Lyta Nest Converter

[![CI](https://github.com/ADLMedia/Lyta/actions/workflows/ci.yml/badge.svg)](https://github.com/ADLMedia/Lyta/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/ADLMedia/Lyta)](https://github.com/ADLMedia/Lyta/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](../LICENSE)

Lyta, Tekla Structures'ın yazdığı sac dosyalarını (DSTV `.nc1`) lazer, plazma ve abkant atölyesinin doğrudan kullanabileceği dosyalara çevirir: 1:1 DXF, düzenlenmiş NC1, büküm föyü, parça listeleri ve malzeme özeti.

Windows 10/11 (64 bit) için tek bir `Lyta.exe` dosyasıdır. Kurulum, Tekla lisansı veya Python gerekmez. Arayüz, çizimler ve PDF'ler Türkçe, İngilizce ve Almancadır.

**[Son sürümü indir](https://github.com/ADLMedia/Lyta/releases/latest)**

![Ana ekran](images/ui-main.png)

## Hızlı başlangıç

1. `Lyta.exe`'yi açın, `.nc1` dosyalarının klasörünü seçin veya klasörü pencereye sürükleyin.
2. Parçaları ve adetleri kontrol edin. Çevrilmesini istemediğiniz parçanın adedini `0` yapın.
3. **Dönüştür**'e basın. Bitince **Gönderim paketi (ZIP)** kesimciye gidecek her şeyi tek dosyada toplar.

## Neler yapar?

### Revizyonları karşılaştırır, yalnız değişeni kestirir

**Karşılaştır...** düğmesi yüklü klasörü eski revizyonla karşılaştırır. Yeni, değişen, silinen ve poz adı değişen parçaları, adet farklarını listeler. Neyin değiştiğini yazar, eski ve yeni şekli üst üste çizer.

**Yalnız farkları çevir** yeni ve değişen parçaları, adedi artanlarda da yalnız aradaki farkı bırakır. Bu süzgeç açıkken ana ekranda bir şerit görünür, tek tıkla kaldırılır.

![Revizyon karşılaştırma](images/compare.png)

### Abkant için büküm föyü

Bükümlü saclar, bükümlü sac olarak modellenen `L` profiller dahil, varsayılan olarak radyüssüz ve keskin köşeli çizilir. DIN 6935 veya K-faktörü ile kendi radyüsünüzü seçerseniz çizim ve açınım boyu ona göre hesaplanır; sabit düşüm ve düşümsüz seçenekleri de vardır. Her parça için yazdırılabilir siyah-beyaz sayfa çıkar: açınım, dayama ölçüleri, Kesit A-A, üç boyutlu görünüş ve büküm tablosu. Çizimler ISO/DIN (A4) veya ASME (Letter) düzenindedir.

![Büküm föyü](images/pdf-bend-sheet.png)

### Lazer yazısı sacın dolu yerine gelir

Poz numarası, proje adı veya kendi yazınız deliklere, boşluklara, kenarlara ve büküm çizgilerine değmeyecek yere konur. Yer darsa yazı küçülür; yine sığmazsa parça uyarıyla gösterilir.

![Lazer yazısının yeri, önce ve sonra](images/laser-mark.png)

### Kesim öncesi kontrol

Kalınlığa göre küçük, kenara, birbirine veya büküme çok yakın delikler için uyarır. Pozu farklı ama şekli aynı parçaları da gösterir.

![Kesim öncesi kontrol ayarları](images/settings.png)

### Malzeme özeti

Malzeme ve kalınlığa göre adet, net alan, ağırlık, kesim boyu ve delme sayısı. Tabloyu Excel'e kopyalayabilir veya CSV dosyasını kullanabilirsiniz. Sac firesi dahil değildir; Lyta sac üzerine yerleşim (nesting) yapmaz.

![Malzeme özeti](images/summary.png)

### Tekla ile çalışır

**Ayarlar › Tekla** sayfasından bilgisayardaki bütün Tekla sürümlerine iki yardımcı kurulur (19.0'dan 2026'ya):

- **`Lyta_Plaka` makrosu:** Tekla'da plakaları seçip Applications & Components'te makroya çift tıklayın. NC1 dosyaları üretilir ve Lyta'da açılır.
- **`-- Lyta_Adet.lyta` raporu:** Seçili parçalarla çalıştırınca yalnız onların adetlerini Lyta'ya aktarır.

Yardımcılar eksik veya eskiyse üst çubukta küçük bir uyarı simgesi çıkar. Tıklayınca kurulur.

![Tekla uyarı simgesi](images/tekla-warning.png)

## Çıktı dosyaları

| Dosya | İçerik |
| --- | --- |
| `*.dxf` | Her parça için 1:1 DXF (R2000), istenirse kalınlığa göre klasörlerde |
| `*.nc1` | Profili `PL`, malzemesi `MS`, `SS` veya `AL` yapılmış NC1 |
| `tum_kesimler.dxf` | Kontrol için bütün parçalar tek çizimde |
| `abkant_bukum_foyu.pdf` | Her bükümlü parçaya bir sayfa |
| `kontrol_foyu.pdf` | Kesimden gelen parçaları ölçüp saymak için: kalınlığa göre sayfalar, dış ölçüler, poz ve adet |
| `parca_listesi.csv`, `malzeme_ozeti.csv` | Excel için listeler |
| `<proje>_<tarih>.zip` | Gönderim paketi: kesim dosyaları, büküm föyü, kontrol föyü, listeler ve resimli parça listesi |

![Kontrol föyü](images/check-sheet.png)

Dosya adları program diline göre değişir. Ayarlar `%APPDATA%\Lyta\settings.json` dosyasında, `Lyta.exe`'nin yanında `settings.json` varsa orada saklanır (taşınabilir kullanım).

<details>
<summary>DXF katmanları</summary>

| Katman | ACI Renk | Çizgi Tipi | İçerik |
| --- | --- | --- | --- |
| `CUT` | 1 (Kırmızı) | `CONTINUOUS` | 1:1 dış kontur, iç boşluklar, delik ve slotlar |
| `MARK` / `SCRIBE` / `2` | 2 (Sarı) | `CONTINUOUS` | Büküm çizgileri ve lazer markalama yazıları |
| `OLCU` | 3 (Yeşil) | `CONTINUOUS` | 1:1 dış en/boy ve kesit kol ölçülendirmeleri |
| `ETIKET` | 4 (Camgöbeği) | `CONTINUOUS` | Parça başlıkları (`POZ`, `ADET`, kalınlık) ve büküm açıları |
| `CERCEVE` | 5 (Mavi) | `CONTINUOUS` | Kategori dış çerçeveleri (`border`) |
| `KESIT` | 6 (Magenta) | `CONTINUOUS` | 1:1 kıvrılmış yandan kesit (sürekli duvar) ve 3 görünüş konturları |
| `TARAMA` | 8 (Gri) | `CONTINUOUS` | 45° `ANSI31` dolu çelik kesit taraması (delik içleri hariç) |
| `BASLIK` | 7 (Beyaz) | `CONTINUOUS` | Proje ve kategori başlıkları |
| `PARCA_CERCEVE` | 8 (Gri) | `CONTINUOUS` | Parça hücre çerçeveleri ve ayırıcı çizgiler |
| `GIZLI` | 9 (Açık Gri) | `DASHED` | Gizli delik ve kenar çizgileri |
| `EKSEN` | 30 (Turuncu) | `CENTER` | Delik ve slot eksen çizgileri |
| `KESIT_ISARET` | 30 (Turuncu) | `PHANTOM` | `A - A` kesit kesme düzlemi, okları ve harfleri |

Kesim katmanı varsayılan olarak `0`'dır; `CUT`, **Ayarlar › Çıktı** sayfasından seçilebilir.

</details>

## Geliştiriciler için

Motor arayüz olmadan da çalışır:

```python
from lyta import LytaEngine, Settings

engine = LytaEngine(Settings(output_format="DXF", export_bend_pdf=False, export_check_pdf=False))
parts = engine.analyze_directory(r"C:\Projeler\REV02\DSTV")
report = engine.convert(parts, source_dir=r"C:\Projeler\REV02\DSTV", output_dir=r"C:\Cikti")

for item in engine.compare(r"C:\Projeler\REV01\DSTV", r"C:\Projeler\REV02\DSTV"):
    print(item.status, item.piece, item.to_cut, item.reasons)
```

Çalıştırma, test ve derleme (Python 3.11+):

```powershell
python -m pip install -r requirements.txt
python lyta_app.py

$env:QT_QPA_PLATFORM = "offscreen"
python -m unittest discover -s tests -v

powershell -ExecutionPolicy Bypass -File .\build.ps1
```

[Mimari](ARCHITECTURE.md) · [Değişiklik günlüğü](CHANGELOG.md) · [Katkı](../.github/CONTRIBUTING.md) · [Güvenlik](../.github/SECURITY.md)

## Lisans

[MIT](../LICENSE). Kullanılan kütüphaneler: [üçüncü parti lisansları](THIRD_PARTY_LICENSES.md).

## ADLMedia Tekla Araçları

- [**TeklaDowngrader**](https://github.com/ADLMedia/TeklaDowngrader) — Yeni sürüm Tekla Structures modellerini (2016–2026+) Tekla Structures 19.0 biçimine dönüştüren Windows masaüstü uygulaması.
- [**FerroCore**](https://github.com/ADLMedia/FerroCore) — Tekla Structures (19.0–2026.0) için çelik metraj, stok düşümü ve 2D CAD Kesim Föyü PDF uygulaması.
- **[TeklaSteelStair](https://github.com/ADLMedia/TeklaSteelStair)** — Tekla Structures (19.0-2026+) için parametrik çelik merdiven ve korkuluk eklenti paketi (SteelStair & SteelStairPro).
- **[FerroStatik](https://github.com/ADLMedia/FerroStatik)** — Tekla Structures modellerinden (19.0-2026.0) doğrudan ön yapısal analiz ve çelik eleman/birleşim kontrolleri yapan masaüstü aracı.
