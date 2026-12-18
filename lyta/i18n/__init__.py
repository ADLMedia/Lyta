"""
Lyta i18n — Çoklu dil (TR / EN / DE) yerelleştirme altyapısı (saf Python stdlib).

Kullanım:
    from lyta.i18n import t, set_language, get_language
    set_language("de")
    title = t("dxf.section_aa")  # "SCHNITT A-A"
"""
from __future__ import annotations

from lyta.i18n.de import STRINGS as _DE
from lyta.i18n.en import STRINGS as _EN
from lyta.i18n.tr import STRINGS as _TR

SUPPORTED_LANGUAGES: tuple[str, ...] = ("tr", "en", "de")
LANGUAGE_NAMES: dict[str, str] = {
    "tr": "Türkçe",
    "en": "English",
    "de": "Deutsch",
}
LANGUAGE_SHORT: dict[str, str] = {
    "tr": "TR",
    "en": "EN",
    "de": "DE",
}

CATALOGS: dict[str, dict[str, str]] = {
    "tr": _TR,
    "en": _EN,
    "de": _DE,
}

_CURRENT_LANG: str = "tr"


def normalize_language(lang: str | None) -> str:
    code = (lang or "tr").strip().lower()
    return code if code in CATALOGS else "tr"


def get_language() -> str:
    return _CURRENT_LANG


def set_language(lang: str) -> str:
    global _CURRENT_LANG
    _CURRENT_LANG = normalize_language(lang)
    return _CURRENT_LANG


def t(key: str, lang: str | None = None, **kwargs) -> str:
    """Anahtar için aktif veya belirtilen dildeki metni döner; eksikse TR fallback kullanır."""
    code = normalize_language(lang) if lang is not None else _CURRENT_LANG
    cat = CATALOGS.get(code, _TR)
    text = cat.get(key)
    if text is None:
        text = _TR.get(key, key)
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text


__all__ = [
    "CATALOGS",
    "LANGUAGE_NAMES",
    "LANGUAGE_SHORT",
    "SUPPORTED_LANGUAGES",
    "get_language",
    "normalize_language",
    "set_language",
    "t",
]
