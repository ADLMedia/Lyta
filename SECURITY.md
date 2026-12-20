# Güvenlik Politikası (Security Policy)

## Desteklenen Sürümler

| Sürüm | Güvenlik Desteği |
| --- | --- |
| `1.2.x` | Destekleniyor |
| `< 1.2.0` | Desteklenmiyor (en güncel sürüme geçin) |

## Güvenlik Kapsamı

**Lyta Nest Converter** tamamen **çevrimdışı (offline)** çalışan yerel bir masaüstü uygulaması ve Python kütüphanesidir; telemetri toplamaz ve harici ağ çağrısı yapmaz.

Güvenlik değerlendirmesi kapsamında başlıca alanlar:
- Bozuk veya kötü niyetli hazırlanmış DSTV (`.nc1`) dosyalarının ayrıştırılması sırasında beklenmedik çökme / aşırı bellek tüketimi,
- Dosya adı temizleme ve çıktı klasörü yollarında yol aşımı (path traversal) riskleri,
- `settings.json` yapılandırma dosyasının güvenli okunması.

## Güvenlik Açığı Bildirimi

Bir güvenlik açığı tespit ederseniz lütfen herkese açık Issue açmak yerine özel olarak bildirin:

1. GitHub deposundaki **Security → Advisories → Report a vulnerability** bağlantısını kullanın:
   https://github.com/ADLMedia/Lyta/security/advisories/new
2. Raporda mümkünse etkilenen Lyta sürümünü, yeniden üretme adımlarını ve anonimleştirilmiş örnek `.nc1` dosyasını paylaşın.

Bildiriminiz en kısa sürede incelenecek ve düzeltme yayınlanana kadar gizli tutulacaktır.
