# Değişiklik Günlüğü (Changelog)

Bu proje [Anlamsal Sürümleme (Semantic Versioning)](https://semver.org/lang/tr/) ve [Keep a Changelog](https://keepachangelog.com/tr/1.1.0/) kurallarını takip eder.

## [2.3.0] - 2026-12-30

- **Kontrol föyü (PDF):** Kesimden gelen parçaları metreyle ölçüp saymak için yeni çıktı. Her kalınlık kendi sayfasında başlar; başlıkta proje ve mm, her parçada şekil, dış ölçüler, poz, adet ve işaret kutusu bulunur. Bükümlü parçalar büküldükten sonraki dış ölçüleriyle gösterilir.
- Föy dönüştürmeyle birlikte kendiliğinden oluşur ve gönderim paketine (ZIP) eklenir. Ayarlar › Çıktı bölümünden kapatılabilir.

## [2.2.1] - 2026-12-26

- **Büküm föyünde açınım uyarısı:** Radyüssüz hesapta açınım ölçüsü "≈" ile yazılır ve altta, kesmeden önce boyun büküm radyüsüne göre ayarlanması gerektiği belirtilir. DIN 6935, K-faktörü, sabit düşüm, elle girilen düşüm ve Tekla'nın kendi açınımında uyarı çıkmaz.

## [2.2.0] - 2026-12-26

- **Bükümler varsayılan olarak radyüssüz:** Föyde, DXF'te ve önizlemede sac keskin köşeyle döner. Açınım boyu orta çizgiden hesaplanır (90° bükümde düşüm = sac kalınlığı).
- **Radyüsü siz seçerseniz çizim ona uyar:** Hesap yöntemi DIN 6935 veya K-faktörü yapılınca kesit ve genel görünüş seçilen radyüsle çizilir. Bu seçenek artık "yalnız üç görünüş ve kesit" modunda da var.
- Açınım veren mevcut kullanıcıların hesap yöntemi ve kesim boyları değişmez; yalnız üç görünüş verenler yeni varsayılana geçer.
- Gönderim paketine (ZIP) `tum_kesimler.dxf` de eklenir.

## [2.1.0] - 2026-12-26

### Büküm hesabı
- **Bükülmüş dış ölçüler düzeltildi:** Tekla'nın açtığı ve iç radyüsü olan parçalarda föydeki ve DXF kesitindeki kol boyları birkaç mm kısa yazılıyordu (6 mm sacda 140×60 yerine 138×58). Artık Tekla'nın nötr eksen hesabı radyüsle birlikte dikkate alınır. Varsayılan ayarda kesim boyları değişmedi.
- "Açınım, düşümsüz" ayarı bu parçalarda artık gerçek dış ölçülerin toplamını verir.
- **Yeni ayar:** "Tekla'nın açtığı parçalarda da bu hesabı kullan". Açılırsa bu parçaların düşümü de seçili yöntemle (DIN 6935, K-faktörü, sabit düşüm) hesaplanır. Varsayılan kapalıdır.
- Elle girilen büküm düşümü bu parçalarda da uygulanır; önceden yalnız 0 değeri işe yarıyordu.
- Büküm çizgileri paralel olmadığı için düşüm değiştirilemeyen parça uyarıyla gösterilir.

### Gösterim
- Kesitte büküm köşeleri gerçek iç ve dış radyüsle çizilir.
- Ölçüler her yerde 0,1 mm hassasiyetle yazılır; Ø17,5 delik artık Ø18 görünmez.
- DXF yazılarında Türkçe harfler bazı programlarda `\U+0130` gibi kodlarla görünüyordu, düzeltildi.
- DXF'teki büküm notları deliklerin üstüne yazılmaz.
- Silindirik (8'den çok bükümlü) saclarda föy ve DXF sadeleşti: çizimde büküm numaraları, ayrıntılar tabloda.
- Listedeki ebat, kesilecek konturdan ölçülür; NC1 başlığındaki boy farklıysa yanıltmaz.

## [2.0.0] - 2026-12-25

### Revizyon karşılaştırma
- **Yeni "Karşılaştır..." düğmesi:** Yüklü klasörü eski revizyonla karşılaştırır; yeni, değişen, adedi değişen, poz adı değişen, silinen ve aynı kalan parçaları ayırır. Klasör adında REV yazıyorsa önceki revizyonu kendisi bulur.
- Değişen parçada ne değiştiği yazar (ebat, kalınlık, malzeme, delik, büküm); eski ve yeni şekil üst üste çizilir.
- **Yalnız farkları çevir:** Yeni ve değişen parçalar tam adetle, adedi artanlar yalnız fark kadar çevrilir. Bu durum ana ekranda şeritle gösterilir ve tek tıkla kaldırılır. NC1 dosyaları değişirse süzgeç kendiliğinden kalkar.
- Döndürülmüş parça ve ters çevrilmiş düz sac aynı parça sayılır. Fark listesi CSV olarak kaydedilebilir.

### Kesim öncesi kontrol
- Kalınlığa göre küçük, kenara veya birbirine çok yakın, kenarı kesen ve üst üste gelen delikler listede uyarıyla gösterilir. Sınırlar Ayarlar › Genel'den değiştirilir.
- Pozu farklı, şekli aynı parçalar parça panelinde ve malzeme özetinde yazar.

### Malzeme özeti ve gönderim paketi
- **Malzeme özeti:** Malzeme ve kalınlığa göre adet, net alan, ağırlık, kesim boyu ve delme sayısı. Tablo Excel'e kopyalanabilir; dönüştürmede `malzeme_ozeti.csv` olarak da yazılır.
- **Gönderim paketi (ZIP):** Dönüştürme bitince kesim dosyaları, büküm föyü, listeler ve resimli parça listesi (PDF) tek dosyada toplanır.

### Güncelleme
- Hakkında sayfasındaki "Güncelle ve yeniden başlat" yeni sürümü indirir, SHA-256 ile doğrular ve programı yeniler. Bir sorun çıkarsa eski sürüm yerinde kalır.

## [1.8.0] - 2026-12-25

### Lazer yazısı
- **Yazı artık deliğe, boşluğa veya parça dışına gelmez:** Yer, parçanın gerçek dış konturuna, iç boşluklarına, deliklerine ve büküm çizgilerine bakılarak seçilir. Eskiden yalnız dış ölçü kutusu ile delikler hesaba katılıyordu.
- İstenen boyda yer yoksa yazı küçülür (en az 4 mm). Yine sığmıyorsa yazı konmaz ve parça listede uyarıyla gösterilir.
- Büküm açısı yazıları da aynı kurala uyar, parça yazısının üstüne binmez.

### Arayüz
- **Tekla uyarı simgesi:** Bilgisayarda Tekla olup Lyta bağlantısı kurulu değilse veya eskiyse ana ekranın üstünde küçük sarı bir simge çıkar. Tıklayınca rapor ve makro kurulur, simge kaybolur. Ayarlardan bilerek kapatılan sürüm için uyarılmaz.
- **Ayarlar baştan düzenlendi:** Konu simgeleri, satır satır ayarlar, açma/kapama anahtarları ve daha kısa adlar. Lazer yazısının sac üzerindeki örneği görünür.
- "Varsayılanlara dön" önce onay ister. Sayfa kaydırılırken üzerinden geçilen kutunun değeri değişmez.

## [1.7.0] - 2026-12-25

### Büküm föyü
- **Föy baştan tasarlandı:** Siyah-beyaz yazıcıya uygun beyaz zemin, siyah çizgi ve büyük yazı. Büküm yönü renkle değil ok, yazı ve çizgi türüyle belirtilir.
- **Bükülmüş parçanın üç boyutlu görünüşü** delikleriyle birlikte sayfadadır.
- Tabloda her bükümün yönü, abkant iç açısı, dayama ölçüsü, boyu ve iç radyüsü vardır. Dayama sütunları çizimdeki yöne göre "Soldan / Sağdan" veya "Alttan / Üstten" yazar.
- Föydeki ölçüler 0,1 mm hassasiyetle yazılır; eskiden tam sayıya yuvarlanıyordu.
- Uzun ince parçalarda açınım sayfayı boydan boya kullanır.

### Düzeltmeler
- **Aynalı açınım:** Döndürülerek ("90° yatay yerleşim") gösterilen uzun parçalarda föy ve program içi önizleme açınımı aynalı çiziyordu; delikler ve büküm yönü eldeki sacla uyuşmuyordu. DXF ve NC1 kesim dosyaları bu hatadan etkilenmemiştir.
- Kenarları paralel olmayan parçada dayama ölçüleri yanlış kenarın yanında gösterilebiliyordu.

## [1.6.0] - 2026-12-25

### Arayüz
- **Listede parça şekilleri:** Her satırın başında parçanın küçük şekli vardır; uyarı, özel ayar ve yazıldı işaretleri şeklin köşesinde görünür.
- Poz numaraları doğal sırayla dizilir (PL/28, PL/29, PL/278).
- Listenin altında parça sayısı ve toplam adet yazar; süzünce veya birden çok parça seçince ona göre değişir.
- **Önizlemede yakınlaştırma:** Tekerlek yakınlaştırır, sürükleme kaydırır, çift tık sığdırır. Parçanın delikleri çap ve sayısıyla yazılır.
- "Genel ayar" seçenekleri o parçada uygulanan malzemeyi, büküm düşümünü ve lazer yazısını da gösterir.
- Sağ tık menüsünden seçili parçalar çıktıdan çıkarılabilir, geri alınabilir veya ayarları sıfırlanabilir.
- Bilgi ve sonuç pencereleri sadeleşti; hata olursa hangi dosyada olduğu yazar, oluşan DXF / PDF / CSV dosyaları doğrudan açılır.
- Pencere boyutu, konumu ve bölme oranı hatırlanır. Kısayollar: `F5` yenile, `Ctrl+O` klasör seç, `Ctrl+F` ara, `Ctrl+Enter` dönüştür.

## [1.5.0] - 2026-12-25

### Arayüz
- **Ana pencere sadeleşti:** Solda parça listesi, sağda seçili parça, altta tek satır çıktı ayarı kaldı. Yalnızca işe yarayan alanlar görünür: büküm ayarları sadece bükümlü parçada, not sütunu sadece not varsa, süzgeçler sadece listeyi daraltıyorsa çıkar.
- **Ayarlar ayrı pencerede:** Tekla bağlantısı, işlem kaydı ve Hakkında da buradadır. Kapalı bir özelliğin alt ayarları gizlenir.
- "Kaynak NC1 dosyalarının üzerine yaz" seçeneği `Ayarlar › Çıktı` altına taşındı; açıkken alt satırda belirtilir.
- Klasör boşsa veya seçilmemişse ne yapılacağı ekranın ortasında yazar.

### Hız
- Program yaklaşık iki kat hızlı açılır; `Lyta.exe` 67 MB yerine 43 MB'tır.
- Tekla makrosundan açılınca önce son klasör taranmaz, doğrudan yeni klasör yüklenir.

## [1.4.1] - 2026-12-25

### Düzeltmeler
- **Tekla 2025:** `-- Lyta_Adet.lyta` raporu açılmıyor, `Lyta_Plaka` makrosu da "Numaralama denetlenemedi" uyarısıyla duruyordu. Rapor şablonu artık her Tekla sürümünde aynı ve ortak biçimdedir. Düzeltmeyi almak için `Ayarlar › Tekla › Hepsine kur` düğmesine bir kez basın.
- Makro rapora bağımlı değildir; rapor çalışmazsa numaralamayı modelden kendisi denetler (büyük modelde daha yavaştır).
- Bütün dosyalar oluştuğu halde çıkabilen "Tekla şu NC ayarında hata bildirdi" uyarısı kaldırıldı.

## [1.4.0] - 2026-12-25

### Yeni
- **Tekla makrosu `Lyta_Plaka`:** Tekla'da plakalar seçilip makro çalıştırılınca Tekla'nın kendi NC motoru DSTV dosyalarını üretir (`DSTV for plates` ve `DSTV for profiles`), Lyta açılır ve klasörü yükler. Dosyalar model klasöründe `Lyta\<tarih_saat>` altına yazılır; adetler modelin toplamıdır. Çıktı klasörü otomatiğe döner, böylece DXF / NC1 / PDF çıktıları da aynı klasörün içine yazılır.
- Seçili plakaların veya modelde aynı profilden başka parçaların numaralaması güncel değilse makro çalışmaz ve pozları bildirir.
- Makro `Ayarlar › Tekla` sekmesinden adet raporuyla birlikte kurulur. 1.3.0'dan geçenler `Hepsine kur` düğmesine bir kez basmalıdır.

## [1.3.0] - 2026-12-25

### Yeni
- **L profilleri:** `Genel` ayarlarına "L profillerini de BLL (bükümlü sac) olarak işle" seçeneği eklendi. Açıkken `L190*80*5` gibi parçalar `BLL` ile aynı açınımı alır. Varsayılan kapalıdır.
- **Adet listesi:** `Ayarlar › Tekla` sekmesi (veya `Lyta.exe --install-tekla`) Tekla'ya `-- Lyta_Adet.lyta` raporunu ve `.lyta` dosya ilişkilendirmesini kurar; rapor çalıştırılınca açık Lyta penceresindeki adetler güncellenir. Tekla rapor çıktısı (`.lyta`, `.xsr`) seçilince veya pencereye bırakılınca yüklü parçaların adetleri poz numarasına göre güncellenir. Listede olmayan pozlar ve profili uyuşmayan parçalar bildirilir.
- **Tekla sekmesi:** Kurulu Tekla sürümlerini (19.0 dahil) bulur; adet raporu her sürüme ayrı ayrı veya tek düğmeyle kurulur ve kaldırılır. Lyta.exe taşınırsa `.lyta` bağlantısı ilk açılışta yeni yerine göre düzelir.
- **Hakkında sekmesi:** Program bilgisi ve GitHub üzerinden güncelleme denetimi. Denetim yalnızca düğmeye basınca yapılır.

### Düzeltmeler
- **Bükümlü parçada ters delikler:** L kesitli parçaların `u` kolundaki delikler büküm köşesi yerine kolun ucundan ölçülüyor, açınımda ve kesitte ters çıkıyordu. Artık iki kolda da büküm köşesinden ölçülür.

## [1.2.3] - 2026-12-22

### İngilizce ve Almanca Kullanım
- **DXF ve lazer yazıları:** Büküm yönü, `BÜKÜM BOYU`, toplam ölçüler ve abkant büküm tablosu seçili dilde yazılır.
- **Dosya ve klasör adları:** İngilizcede `all_cuts.dxf`, `part_list.csv`, `press_brake_bend_sheet.pdf`, `Bent\`; Almancada `alle_zuschnitte.dxf`, `stueckliste.csv`, `abkant_biegeplan.pdf`, `Kantteile\` kullanılır. CSV sütun başlıkları da çevrilir. Türkçedeki adlar değişmedi.
- **Pencereler ve menüler:** Dönüştürme özeti, onay ve uyarı pencereleri, sağ tık menüsü, ipuçları ve işlem kaydı çevrildi.

### Düzeltmeler
- Dönüştürme özeti kesim katmanını her zaman `CUT`, kağıdı her zaman A4 gösteriyordu; artık ayarlardaki katmanı ve standarda göre A4 / Letter bilgisini gösterir.

## [1.2.2] - 2026-12-22

### Arayüz (i18n) ve PDF Föy Düzeltmeleri
- **Tam Çoklu Dil (TR / EN / DE) Kapsamı:** İngilizce ve Almanca seçiliyken Türkçe kalan `Status` tablo notları, büküm/uyarı mesajları, sağ alt parça detay paneli, parça özel ayarları kartı ve alt çubuk bilgi metinleri tamamen yerelleştirildi; dil değişiminde tablo durum sütunu da anlık güncellenir.
- **PDF Abkant Büküm Tablosu Başlık Sığdırma:** `3. PRESS-BRAKE BEND SCHEDULE` sütun genişlikleri yeniden dengelendi ve başlık metinlerine otomatik punto sığdırma eklenerek `Included Angle` ve `Length (mm)` başlıklarının kırpılması giderildi.

## [1.2.1] - 2026-12-22

### CNC / CAM Uyumluluk Düzeltmeleri
- **Varsayılan `LINE + ARC` Kesim Geometrisi:** `LWPOLYLINE` konturlarını kabul etmeyen lazer/plazma nesting CAM yazılımlarıyla tam uyumluluk için tüm dış konturlar, iç boşluklar, oval slotlar ve vektör markalama çizgileri varsayılan olarak evrensel **`LINE` + `ARC`** (+ `CIRCLE`) nesneleri olarak yazılır (`Ayarlar → DXF / Çıktı → Kesim geometrisi` üzerinden isteğe bağlı `LWPOLYLINE` seçilebilir).
- **Evrensel Kesim Katmanı `0` ve Temiz Katman Yapısı:** Varsayılan kesim katmanı **`0`** yapıldı (`CUT` seçeneği arayüzde korunur). Düz sac veya `DISPLAY` kapalı tekil DXF'lerde artık kullanılmayan teknik resim katmanları (`KESIT`, `TARAMA`, `GIZLI`, `EKSEN` vb.) oluşturulmaz.

## [1.2.0] - 2026-12-18

### Teknik Resim Standartları ve Kesit İyileştirmeleri
- **ISO 128-40 / DIN ISO 128-50 / ASME Y14.3 Uyumlu Kesit A-A (DXF, PDF ve Önizleme):**
  - Kesilen deliklerde sacın dış ve iç kenar çizgileri artık yarık gibi koparılmaz; delik arkasında sac kesintisiz devam ettiği için sürekli kapalı profil (`KESIT`, `lineweight=0.35 mm`) korunur.
  - Dolu çelik kesit bölgeleri **45° tarama** ile doldurulur: DXF'te `TARAMA` katmanında gerçek `ANSI31` `HATCH`, PDF ve program içi önizlemede 300-DPI keskin 45° çapraz tarama; kesilen delik içleri taranmadan boş bırakılır.
  - Kesilen delik yan duvarları dolu görünür çizgi (`KESIT`), gizli delikler `GIZLI` (`DASHED`), delik eksenleri `EKSEN` (`CENTER`) çizgi tipiyle çizilir.
- **İzdüşüm ve Kağıt Standartları (`ISO/DIN` ve `ASME/ANSI`):**
  - `ISO 128 / DIN` (TR & DE varsayılanı): **1. Açı (Avrupa)** görünüş yerleşimi (Ön Görünüş üstte, Üst Görünüş altta, Kesit A-A sağda), ISO 1. Açı sembolü ve **A4** yatay PDF.
  - `ASME Y14.3 / ANSI` (EN varsayılanı): **3. Açı (Amerikan)** görünüş yerleşimi (Top View üstte, Front View altta, Section A-A sağda), ASME 3. Açı sembolü ve **US Letter** yatay PDF.

### Çoklu Dil (TR / EN / DE) ve Imperial Altyapısı
- **3 Tam Dil Desteği (`lyta/i18n/`):** Türkçe (`tr`), English (`en`) ve Deutsch (`de`) dillerinde arayüz, DXF, PDF ve diyalog çevirileri eklendi; üst çubuktan yeniden başlatma gerekmeden anlık dil değiştirilebilir.
- **Ölçü Birimi Altyapısı (`lyta/core/units.py`):** 3. aşama Imperial (`inch` / kesirli inç) desteği için birim dönüştürme ve ayar altyapısı (`unit_system`) eklendi.
- **Genişletilmiş Malzeme Eşleme:** DIN/EN yanında ASTM/AISI kaliteleri (`304L`, `316L`, `1.4571`, `EDELSTAHL`, `A240`, `5052`, `ALMG`) tanınır.

### Arayüz İyileştirmeleri
- **4 Kategorili Ayarlar Alt Sekmeleri:** Uzun kaydırmalı tek ayar sayfası yerine temiz **Genel · Büküm · DXF / Çıktı · Markalama** alt sekmeleri ve tek net **Büküm Modu** seçicisi.
- **Tek Filtre Şeridi ve Geniş Önizleme:** Tekrar eden ikinci tablo filtre çubuğu kaldırıldı; Parça sekmesindeki özel ayarlar kartı kompakt düzene alınarak önizleme alanı büyütüldü; üst çubuğa anlık Dil seçici ve aktif Standart rozeti (`ISO/DIN` / `ASME`) eklendi.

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
