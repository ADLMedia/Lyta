"""Lyta Nest Converter — Masaüstü Uygulama Başlatıcısı."""
from __future__ import annotations

import sys

if __name__ == "__main__":
    if "--install-tekla" in sys.argv:
        from lyta.tekla_install import install_templates, register_file_association

        lines = [str(p) for p in install_templates()] + [register_file_association()]
        if sys.stdout:
            print("\n".join(lines))
    else:
        from lyta.ui import main

        main()
