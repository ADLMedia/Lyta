# Üçüncü Parti Lisanslar (Third-Party Licenses)

**Lyta Nest Converter** kaynak kodu [MIT Lisansı](../LICENSE) altında yayınlanır.
Uygulama ve tek dosya taşınabilir (`Lyta.exe`) dağıtımı aşağıdaki açık kaynak kütüphaneleri kullanır:

## Doğrudan Çalışma Zamanı Bağımlılıkları

| Kütüphane | Lisans | Kullanım Amacı | Proje Bağlantısı |
| --- | --- | --- | --- |
| **PySide6** / **shiboken6** (Qt 6) | `LGPL-3.0-only` (veya `GPL-2.0` / `GPL-3.0`) | Masaüstü arayüzü (`lyta.ui`) ve A4/Letter PDF çizimi (`lyta.exporters.pdf_bend_sheet`) | https://pyside.org |
| **ezdxf** | `MIT` | 1:1 DXF (R2000) parça ve özet çizim ihracı (`lyta.exporters.dxf_*`) | https://github.com/mozman/ezdxf |
| **NumPy** | `BSD-3-Clause` | `ezdxf` sayısal geometri ve matris işlemleri | https://numpy.org |

## Temel Alt Bağımlılıklar

| Kütüphane | Lisans | Proje Bağlantısı |
| --- | --- | --- |
| **fontTools** | `MIT` | https://github.com/fonttools/fonttools |
| **pyparsing** | `MIT` | https://pyparsing-docs.readthedocs.io/ |
| **typing_extensions** | `PSF-2.0` | https://github.com/python/typing_extensions |

## Derleme Aracı (Yalnızca Paketleme)

| Araç | Lisans | Açıklama | Proje Bağlantısı |
| --- | --- | --- | --- |
| **PyInstaller** | `GPL-2.0-or-later` (Bootloader İstisnası ile) | `Lyta.exe` tek dosya paketleyici; PyInstaller bootloader istisnası, üretilen ikili dosyanın MIT gibi farklı bir lisansla dağıtılmasına açıkça izin verir. | https://pyinstaller.org |

---

## PySide6 / Qt 6 (LGPLv3) Uyumluluk Bildirimi

`Lyta.exe` taşınabilir Windows çalıştırılabilir dosyası **PySide6** ve **Qt 6** kütüphanelerini **GNU Lesser General Public License v3.0 (LGPL-3.0-only)** koşulları altında içerir:

1. **Kaynak koddan yeniden bağlama / değiştirme hakkı:** Kullanıcılar, bu depodaki Python kaynak kodunu (`python lyta_app.py` veya `python -m lyta`) diledikleri uyumlu veya kendi değiştirdikleri **PySide6 / Qt 6** sürümüyle doğrudan çalıştırabilir ve `.\build.ps1` ile kendi `Lyta.exe` derlemelerini üretebilirler.
2. **Qt ve PySide6 kaynak kodu:** Qt ve PySide6 kaynak kodlarına resmi depolardan erişilebilir:
   - https://code.qt.io/cgit/pyside/pyside-setup.git
   - https://download.qt.io/official_releases/qt/
3. **LGPLv3 metni:** https://www.gnu.org/licenses/lgpl-3.0.html
4. `lyta.core` ve `lyta.i18n` katmanları hiçbir üçüncü parti kütüphaneye bağlı değildir (saf Python standart kütüphanesi).
