# PyInstaller tarifi. Tek dosyalı exe her açılışta geçici klasöre açılır;
# kullanılmayan Qt parçaları bu yüzden pakete alınmaz (açılış süresi).
import os
import re

from PyInstaller.utils.hooks import collect_submodules

ROOT = SPECPATH

a = Analysis(
    [os.path.join(ROOT, "lyta_app.py")],
    pathex=[ROOT],
    datas=[
        (os.path.join(ROOT, "assets", "app.ico"), "assets"),
        (os.path.join(ROOT, "assets", "tekla"), os.path.join("assets", "tekla")),
    ],
    hiddenimports=collect_submodules("lyta"),
    excludes=["tkinter", "matplotlib", "scipy", "pandas", "PyQt5", "PyQt6", "lxml", "PIL"],
)

UNUSED = re.compile(
    r"PySide6/(opengl32sw|Qt6(Quick|Qml|Pdf|OpenGL|Svg|VirtualKeyboard)\w*)\.dll$"
    r"|PySide6/translations/"
    r"|PySide6/plugins/(tls|generic|networkinformation|platforminputcontexts|iconengines)/"
    r"|PySide6/plugins/platforms/(?!qwindows\.)"
    r"|PySide6/plugins/imageformats/(?!qico\.)",
    re.I,
)


def used(toc):
    return [e for e in toc if not UNUSED.search(e[0].replace("\\", "/"))]


pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, used(a.binaries), used(a.datas),
    name="Lyta",
    icon=os.path.join(ROOT, "assets", "app.ico"),
    console=False,
    upx=False,
)
