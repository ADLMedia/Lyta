# Katkıda Bulunma Rehberi (Contributing)

**Lyta Nest Converter** projesine katkıda bulunmak istediğiniz için teşekkürler!

## Geliştirme Ortamı Kurulumu

Python **3.11+** gereklidir:

```powershell
git clone https://github.com/ADLMedia/Lyta.git
cd Lyta
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Uygulamayı kaynak koddan başlatmak için:

```powershell
python lyta_app.py
# veya
python -m lyta
```

## Mimari Kurallar

Değişiklik yaparken aşağıdaki katman sınırlarına uyun (ayrıntılar için [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md)):

1. **`lyta/core/` ve `lyta/i18n/` saf Python standart kütüphanesi (stdlib) kalmalıdır:**
   - Bu paketlerde `PySide6`, `ezdxf` veya başka harici paket import edilmemelidir (`test_core_is_pure_stdlib` ile otomatik denetlenir).
2. **Başsız (headless) motor ayrımı:**
   - İş mantığı `lyta/engine/` içinde tutulmalı; `lyta/ui/` yalnızca kullanıcı etkileşimi ve sunum yapmalıdır.
   - `lyta/exporters/__init__.py` içinde `pdf_bend_sheet` (PySide6 bağımlılığı) üst seviyede eager import edilmemelidir.
3. **Çoklu dil (`tr` / `en` / `de`) eşitliği:**
   - Yeni bir arayüz, DXF veya PDF metni eklendiğinde `lyta/i18n/tr.py`, `en.py` ve `de.py` dosyalarının tamamına aynı anahtar ve aynı `{placeholder}` adlarıyla eklenmelidir (`test_i18n_catalog_parity` ile otomatik denetlenir).
4. **Bağımsız adlandırma:**
   - Üçüncü parti ticari marka adları kaynak kod, derleme betiği ve `README.md` içine eklenmemelidir (`test_no_legacy_pronest_references` ile otomatik denetlenir).

## Testleri Çalıştırma

Her değişiklikten sonra tüm regresyon testlerinin geçtiğini doğrulayın:

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
python -m compileall -q lyta lyta_app.py tests
python -m unittest discover -s tests -v
```

Taşınabilir tek dosya `Lyta.exe` derlemek için:

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

## Pull Request Süreci

1. `main` dalından açıklayıcı bir dal açın (`feat/...`, `fix/...`, `docs/...`, `chore/...`).
2. Mümkünse ilgili değişiklik için `tests/test_engine.py` içine kendinden yeten (sentetik `.nc1` fikstürlü) test ekleyin; kişisel dosya yollarına bağımlı test yazmayın.
3. Commit mesajlarını açık ve düzenli tutun (`feat:`, `fix:`, `docs:`, `chore:`, `ci:`).
4. PR açıklamasında yapılan değişikliği ve test çıktısını özetleyin.
