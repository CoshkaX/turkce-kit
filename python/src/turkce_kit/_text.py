"""Slug üretme ve ASCII'ye çevirme."""

import re
import unicodedata

from ._case import lower

__all__ = ["to_ascii", "slugify"]

_TR_ASCII = str.maketrans(
    {
        "ç": "c", "Ç": "C",
        "ğ": "g", "Ğ": "G",
        "ı": "i", "İ": "I",
        "ö": "o", "Ö": "O",
        "ş": "s", "Ş": "S",
        "ü": "u", "Ü": "U",
        "â": "a", "Â": "A",
        "î": "i", "Î": "I",
        "û": "u", "Û": "U",
    }
)
_APOSTROPHES = re.compile(r"['’‘ʼ]")
_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def to_ascii(text: str) -> str:
    """Yalnızca Türkçe harfleri ASCII karşılıklarına çevirir, büyük/küçük harfi korur.

    ``"Çağrı Işık" -> "Cagri Isik"``. Diğer karakterlere dokunmaz.
    """
    return text.translate(_TR_ASCII)


def slugify(text: str, separator: str = "-") -> str:
    """URL dostu kısa ad üretir. ``"İstanbul'da Çok Güzel!" -> "istanbulda-cok-guzel"``"""
    text = to_ascii(lower(_APOSTROPHES.sub("", text)))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.category(c).startswith("M"))
    text = _NON_ALNUM.sub(" ", text.lower()).strip()
    return separator.join(text.split())
