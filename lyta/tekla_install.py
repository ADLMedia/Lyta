r"""
Lyta — Tekla adet raporu şablonu (.lyta.rpt), plaka makrosu ve .lyta dosya ilişkilendirmesi kurulumu.

    Lyta.exe --install-tekla      (kaynaktan: python lyta_app.py --install-tekla)
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

TEMPLATE_NAME = "-- Lyta_Adet.lyta.rpt"
PROG_ID = "Lyta.Quantities"

_FONT = (
    'fontname = "Courier New"; fontcolor = 153; fonttype = 2; fontsize = 1; fontratio = 1; '
    "fontslant = 0; fontstyle = 0;"
)


def _text(name: str, x: int, s: str) -> str:
    return (
        f'        text _{name}\n        {{\n            name = "{name}";\n'
        f"            x1 = {x}; y1 = 0; x2 = {x}; y2 = 0;\n"
        f'            string = "{s}";\n'
        f"            {_FONT} angle = 0; justify = LEFT; pen = -1;\n        }};\n"
    )


def _field(name: str, x: int, length: int, attr: str) -> str:
    return (
        f'        valuefield _{name}\n        {{\n            name = "{name.upper()}";\n'
        f"            location = ({x}, 0);\n"
        f'            formula = "GetValue(\\"{attr}\\")";\n'
        '            datatype = STRING;\n            class = "";\n            cacheable = TRUE;\n'
        "            justify = LEFT;\n            visibility = TRUE;\n            angle = 0;\n"
        f"            length = {length};\n            sortdirection = NONE;\n"
        f"            {_FONT} pen = -1;\n            oncombine = NONE;\n        }};\n"
    )


def build_template() -> str:
    """Modeldeki her parça için bir satır (P|poz|profil|END) yazan Tekla şablonu."""
    body = (
        "template _tmp_lyta\n{\n"
        '    name = "Lyta_Adet";\n    type = TEXTUAL;\n    version = 5.2;\n    width = 120;\n'
        "    maxheight = 10000000;\n    columns = (1, 1);\n    gap = 0;\n    fillpolicy = EVEN;\n"
        "    filldirection = HORIZONTAL;\n    fillstartfrom = TOPLEFT;\n    margins = (0, 0, 0, 0);\n"
        "    gridxspacing = 1;\n    gridyspacing = 1;\n"
        '    created = "24.12.2026 10:00";\n    modified = "24.12.2026 10:00";\n'
        '    notes = "Lyta quantity template";\n    usepagebreaks = FALSE;\n    outputencoding = 0;\n\n'
        '    header _hdr_main\n    {\n        name = "Header";\n        height = 1;\n\n'
        + _text("h_tag", 0, "LYTA|1|END")
        + '    };\n\n    row _row_part\n    {\n        name = "PART_DATA";\n        height = 1;\n'
        "        visibility = TRUE;\n        usecolumns = FALSE;\n"
        '        rule = "";\n        contenttype = "PART";\n        sorttype = NONE;\n\n'
        + _text("p_tag", 0, "P|")
        + _field("p_pos", 2, 40, "PART_POS")
        + _text("p_s1", 42, "|")
        + _field("p_profile", 43, 60, "PROFILE")
        + _text("p_end", 103, "|END")
        + "    };\n};\n"
    )
    return body.replace("\n", "\r\n")


def template_bytes(legacy: bool = False) -> bytes:
    """Şablon dosyasının içeriği; legacy: Tekla 2022 öncesinin (19.0 dahil) şablon biçimi."""
    txt = build_template()
    if legacy:
        txt = txt.replace("version = 5.2;", "version = 3.21;")
        txt = re.sub(r"    (?:usepagebreaks|outputencoding) = \w+;\r\n", "", txt)
    return txt.encode("ascii")


def _macro_files() -> dict[str, bytes]:
    """Seçili plakaları DSTV'ye çevirip Lyta'da açan makro ve simgeleri."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return {p.name: p.read_bytes() for p in sorted((base / "assets" / "tekla").glob("Lyta_Plaka*"))}


@dataclass
class TeklaVersion:
    """Kurulu bir Tekla sürümü; raporun ve makronun yazılacağı klasörler."""

    name: str
    folders: list[Path] = field(default_factory=list)
    macro_dir: Path | None = None

    @property
    def files(self) -> dict[Path, bytes]:
        legacy = int(re.match(r"\d+", self.name).group()) < 2022
        out = {f / TEMPLATE_NAME: template_bytes(legacy) for f in self.folders}
        if self.macro_dir:
            out.update({self.macro_dir / n: data for n, data in _macro_files().items()})
        return out

    @property
    def state(self) -> str:
        """"ok": kurulu, "old": eksik veya eski, "none": kurulu değil."""
        files = self.files
        found = [p for p in files if p.is_file()]
        if not found:
            return "none"
        return "ok" if len(found) == len(files) and all(p.read_bytes() == files[p] for p in found) else "old"

    def install(self) -> None:
        for dst, data in self.files.items():
            if not dst.is_file() or dst.read_bytes() != data:
                dst.write_bytes(data)

    def remove(self) -> None:
        for dst in self.files:
            dst.unlink(missing_ok=True)


def _environment_roots() -> list[Path]:
    """Tekla ortam kökleri: yeni sürümler Trimble altında, eskiler (19.0 …) doğrudan ProgramData'da."""
    base = Path(os.environ.get("ProgramData", r"C:\ProgramData"))
    roots = [base / "Trimble" / "Tekla Structures", base / "Tekla Structures"]
    if sys.platform == "win32":
        import winreg

        # Farklı yere kurulmuş sürümler kayıt defterindeki EnvDir ile bulunur
        for key in (r"SOFTWARE\Trimble\Tekla Structures", r"SOFTWARE\Tekla\Structures"):
            for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                try:
                    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key, 0, winreg.KEY_READ | view) as k:
                        names = [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
                        for n in names:
                            try:
                                with winreg.OpenKey(k, n + r"\setup") as sk:
                                    roots.append(Path(winreg.QueryValueEx(sk, "EnvDir")[0]))
                            except OSError:
                                continue
                except OSError:
                    continue
    return list({os.path.normcase(os.path.normpath(r)): r for r in reversed(roots)}.values())


def find_tekla_versions(roots: list[Path] | None = None) -> list[TeklaVersion]:
    """Rapor klasörü bulunan kurulu Tekla sürümleri (yeniden eskiye)."""
    found: dict[str, TeklaVersion] = {}
    for root in _environment_roots() if roots is None else roots:
        for env in root.glob("*/Environments/*"):
            ver = env.parent.parent.name
            if not re.match(r"\d+", ver) or env.name.lower() in ("common", "blank_project"):
                continue
            for sub in ("Steel/Detailing/ReportsAndTemplates", "system"):
                if (env / sub).is_dir():
                    v = found.setdefault(ver, TeklaVersion(ver))
                    v.folders.append(env / sub)
                    macros = env.parent / "common" / "macros" / "modeling"
                    if macros.is_dir():
                        v.macro_dir = macros
                    break
    year = lambda v: int(re.match(r"\d+", v.name).group())
    return sorted(found.values(), key=lambda v: (year(v), v.name), reverse=True)


def install_templates() -> list[Path]:
    """Raporu ve makroyu bulunan bütün Tekla sürümlerine yazar."""
    done: list[Path] = []
    for v in find_tekla_versions():
        v.install()
        done += v.files
    return done


_CLASSES = "Software\\Classes\\"
_CMD_KEY = _CLASSES + PROG_ID + "\\shell\\open\\command"


def _open_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" "%1"'
    app = Path(__file__).resolve().parent.parent / "lyta_app.py"
    pyw = Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "WindowsApps" / "pythonw.exe"
    if not os.path.lexists(pyw):
        pyw = Path(sys.executable).with_name("pythonw.exe")
    return f'"{pyw}" "{app}" "%1"'


def _notify_shell() -> None:
    import ctypes

    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)  # SHCNE_ASSOCCHANGED


def registered_command() -> str:
    """.lyta dosyalarını açan komut; bağlı değilse boş."""
    import winreg

    try:
        if winreg.QueryValue(winreg.HKEY_CURRENT_USER, _CLASSES + ".lyta") != PROG_ID:
            return ""
        return winreg.QueryValue(winreg.HKEY_CURRENT_USER, _CMD_KEY)
    except OSError:
        return ""


def register_file_association() -> str:
    """.lyta dosyalarını (yalnız geçerli kullanıcı için) çalışan Lyta'ya bağlar."""
    import winreg

    cmd = _open_command()
    for key, val in ((_CLASSES + ".lyta", PROG_ID), (_CLASSES + PROG_ID, "Lyta"), (_CMD_KEY, cmd)):
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, val)
    _notify_shell()
    return cmd


def unregister_file_association() -> None:
    import winreg

    prog = _CLASSES + PROG_ID
    for key in (_CMD_KEY, prog + "\\shell\\open", prog + "\\shell", prog, _CLASSES + ".lyta"):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)
        except OSError:
            pass
    _notify_shell()


def refresh_file_association() -> None:
    """Portable Lyta.exe taşındıysa mevcut .lyta bağlantısını yeni yerine çevirir."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return
    try:
        if registered_command() not in ("", _open_command()):
            register_file_association()
    except OSError:
        pass
