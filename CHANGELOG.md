# Değişiklik Günlüğü (Changelog)

Bu proje [Anlamsal Sürümleme (Semantic Versioning)](https://semver.org/lang/tr/) ve [Keep a Changelog](https://keepachangelog.com/tr/1.1.0/) kurallarını takip eder.

## [1.1.0] - 2026-12-18

### Mimari ve Yeniden Adlandırma
- **Tam `lyta` Paket Yapısı ve Yeniden Adlandırma:** Eski `pronest_*` dosya adları, geçici ikon adları, eski ayar yolu ve üçüncü parti marka referansları tamamen kaldırıldı; proje bağımsız **`lyta`** paketi altında toplandı.
- **Katmanlı Modüler Mimari:** Kod tabanı dört net sorumluluk katmanına ayrıldı:
  - `lyta/core/` — Sıfır harici bağımlılıklı (saf Python stdlib) modeller, ayarlar, DSTV ayrıştırıcı, büküm matematiği, 3B kesit/görünüş ve markalama çekirdeği.
  - `lyta/engine/` — Arayüzden bağımsız yüksek seviye dönüştürme motoru ve Python API (`LytaEngine`, `ConversionReport`, `analyze_directory`, `convert`).
  - `lyta/exporters/` — Genişletilebilir çıktı modülleri (`dxf_part`, `dxf_overview`, `nc1`, `csv_report`, `pdf_bend_sheet`).
  - `lyta/ui/` — `LytaEngine` üzerinden çalışan modüler PySide6 arayüzü (`theme`, `widgets`, `dialogs`, `main_window`).
- **Otomatik Test Paketi:** `tests/test_engine.py` ile kendinden yeten regresyon testleri eklendi (sıfır legacy isim kontrolü, saf stdlib `core` doğrulaması, düz/L/KA büküm motor hattı, 1:1 et kalınlığı, kesit delikleri, Türkçe DXF ve A4 PDF).

## [1.0.1] - 2026-12-18

### Düzeltilenler ve İyileştirilenler
- **3 Görünüşte Gerçek 1:1 Et Kalınlığı:** Üst ve Ön görünüşlerde et kalınlığını yarım gösteren hatalı merkez eksen (`t/2`) çizgileri kaldırıldı; yalnızca gerçek fiziksel sac kalınlığı (`t`) yüzey kenarları çizilir.
- **Kesit A-A ve 3 Görünüşün Tamamında Delik/Slot Gösterimi:**
  - `A-A` kesit düzlemi parçada delik varsa otomatik olarak en merkezi delik/slot ekseninden geçirilir.
  - `KESİT A-A` içinde kesilen deliklerde sac duvarı fiziksel olarak kesilip açılır (diğer delikler kesikli gizli duvar + eksen çizgisiyle gösterilir); delikler `Üst Görünüş`, `Ön Görünüş`, A4 PDF ve program içi önizlemede de eksenleriyle görünür.
  - `L` profillerde (`BLL...`) delik konumları ve slot boyları artık büküm düşümünden etkilenmeden birebir gerçek 3B ölçülerde projekte edilir.
- **DXF Metinlerinde Tam Türkçe Karakter Desteği:** Tüm DXF başlık, görünüş, ölçü, kategori ve tablo metinleri (`ÜST GÖRÜNÜŞ`, `ÖN GÖRÜNÜŞ`, `KESİT A-A`, `BÜKÜMLÜ PLAKALAR`, `DÜZ SAC`, `TÜM KESİMLER ÖZETİ`, `DIŞ/İÇ ÖLÇÜ`, `Kalınlık`, `Kıvrılmış` vb.) AutoCAD R2000 uyumlu tam Türkçe karakterlerle (`ÇĞİÖŞÜçğıöşü`) yazılır.

## [1.0.0] - 2026-12-18

İlk kararlı sürüm (GitHub Release — tek dosya portable `Lyta.exe`).

### Eklenenler
- **Bükümlülerde Sadece 3 Görünüş + Kesit Modu:** Bükümlü parçalarda düz açınım (`CUT`) üretmeden, 1:1 ölçekli **Üst Görünüş, Ön Görünüş, Kesit A-A** ve **`A-A` kesit işaretleri** oluşturma seçeneği (hem tekil DXF'te hem `tum_kesimler.dxf` içinde).
- **Tüm Kesimler Özet DXF (`tum_kesimler.dxf`):** Tüm düz sacları kalınlıklarına göre, bükümlüleri ayrı `BUKUMLU PLAKALAR` çerçevesinde toplayan; 1:1 ebatlı, poz/adet başlıklı, dış ölçülü ve her eleman tipi ayrı layer/renkte toplu özet DXF ihracı.
- **Kalınlık ve Bükümlü Alt Klasörleme:** DXF çıktılarını kalınlığa göre (`2mm\`, `5mm\`, `8mm\`, `10mm\`, …) ve bükümlüleri ayrı `Bukumlu\` klasörüne ayırma modu.
- **1:1 Ölçekli DXF Kesitleri:** Tekil DXF ve özet DXF içindeki tüm açınım ve `KESİT A-A` çizimleri gerçek 1:1 mm ölçekli ve gerçek et kalınlıklı olarak üretilir.
- **Dönüştürmeden Adet Düzenleme:** Ana tablodaki **Adet** hücresine çift tıklayarak veya parça panelinden adet güncelleme; `0` ve altına çekilen parçaların tüm çıktılardan (DXF, NC1, PDF, CSV) otomatik hariç tutulması.
- **Esnek Büküm Açınımı ve Düşüm Kontrolü:** Tekla `L` profilleri ve `KA` bloklu bükümlü plakalar için DIN 6935 / K-faktörü / sabit düşüm hesapları ve düşümü tamamen kapatma (`BD = 0 mm`, tam dış kol toplamı) seçeneği.
- **A4 Abkant Büküm Föyü (`abkant_bukum_foyu.pdf`):** Bükümlü parçalar için dış/iç yüzey ölçülü `KESİT A-A`, büküm açısı ve abkant iç açısı tablosu içeren çok sayfalı A4 yatay PDF çıktısı.
- **DXF Dosya Adı Özelleştirme:** Dosya adında malzeme bilgisini (`MS` / `SS` / `AL`) ekleme/çıkarma seçeneği ve canlı örnek önizlemesi.
- **Lazer Markalama:** Poz numarası, proje adı, özel yazı ve kesik/düz büküm çizgisi (`MARK`, `SCRIBE`, `2` katmanları; vektör çizgi veya DXF TEXT).
- **Taşınabilir (Portable) Yapı:** Tek dosya `Lyta.exe` ve isteğe bağlı `Lyta.exe` yanında yerel `settings.json` desteği.
