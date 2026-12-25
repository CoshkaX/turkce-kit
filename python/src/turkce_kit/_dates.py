"""Türkçe tarihleri okuma ve yazma.

Bu modül TypeScript sürümüyle (js/src/dates.ts) birebir aynı mantıkla yazılmıştır.
"""

import re
import unicodedata
from typing import Optional

from ._case import lower
from ._chars import WS
from ._text import to_ascii

__all__ = ["parse_date", "format_date", "DATE_STYLES"]

_MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
_DAYS = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
_MONTH_NO = {}
for _i, _name in enumerate(_MONTHS, 1):
    _MONTH_NO[to_ascii(lower(_name))] = _i
    _MONTH_NO[to_ascii(lower(_name))[:3]] = _i
_DAY_NAMES = {to_ascii(lower(d)) for d in _DAYS}

DATE_STYLES = ("iso", "short", "long", "full")
_STYLE_ALIASES = {"kisa": "short", "uzun": "long", "tam": "full", "gunlu": "full"}

_TIME = r"(?:[ t][0-9]{1,2}[:.][0-9]{2}(?:[:.][0-9]{2}(?:[.,][0-9]{1,9})?)?(?: ?z| ?[+-][0-9]{2}:?[0-9]{2})?)?"
_YMD = re.compile(r"([0-9]{4})([-/.])([0-9]{1,2})\2([0-9]{1,2})" + _TIME)
_DMY = re.compile(r"([0-9]{1,2})([-/.])([0-9]{1,2})\2([0-9]{4})" + _TIME)
_NAMED = re.compile(r"([0-9]{1,2})[ .-]{0,2}([a-z]+)[ .,-]{0,2}([0-9]{4})" + _TIME)
_SUFFIX = re.compile(r"'[a-z]+$")


def _month_days(y: int, m: int) -> int:
    if m == 2:
        return 29 if y % 4 == 0 and (y % 100 != 0 or y % 400 == 0) else 28
    return 30 if m in (4, 6, 9, 11) else 31


def _parse(text: str):
    if len(text) > 80:
        return None
    s = to_ascii(lower(unicodedata.normalize("NFC", text)))
    s = " ".join(re.split("[" + WS + "]+", s.strip(WS).rstrip(".")))
    s = re.sub("[’‘ʼ]", "'", s)
    s = _SUFFIX.sub("", s)
    words = s.split(" ")
    if len(words) > 1:  # "Cuma, 25 Aralık 2026" / "25 Aralık 2026 Cuma"
        if words[0].rstrip(",") in _DAY_NAMES:
            words = words[1:]
        elif words[-1].strip("(),") in _DAY_NAMES:
            words = words[:-1]
            words[-1] = words[-1].rstrip(",")
        s = " ".join(words)
    m = _YMD.fullmatch(s)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(3)), int(m.group(4))
    else:
        m = _DMY.fullmatch(s)
        if m:
            d, mo, y = int(m.group(1)), int(m.group(3)), int(m.group(4))
        else:
            m = _NAMED.fullmatch(s)
            if not m or m.group(2) not in _MONTH_NO:
                return None
            d, mo, y = int(m.group(1)), _MONTH_NO[m.group(2)], int(m.group(3))
    if y < 1000 or not 1 <= mo <= 12 or not 1 <= d <= _month_days(y, mo):
        return None
    return y, mo, d


def parse_date(text: str) -> Optional[str]:
    """Türkçe yazılmış tarihi ``YYYY-AA-GG`` biçimine çevirir; tarih değilse ``None``.

    ``"25 Aralık 2026"``, ``"25 Ara 2026 Cuma"``, ``"25.12.2026"``, ``"25/12/2026 14:30"`` -> ``"2026-12-25"``

    Gün önce, ay sonra okunur (Türkiye'deki gibi). Saat varsa atılır. İki basamaklı yıl belirsiz
    olduğu için kabul edilmez.
    """
    r = _parse(text)
    return None if r is None else f"{r[0]:04d}-{r[1]:02d}-{r[2]:02d}"


def _weekday(y: int, m: int, d: int) -> int:
    """0 = Pazartesi (Sakamoto yöntemi)."""
    t = (0, 3, 2, 5, 0, 3, 5, 1, 4, 6, 2, 4)
    if m < 3:
        y -= 1
    return (y + y // 4 - y // 100 + y // 400 + t[m - 1] + d + 6) % 7


def _style(style: str) -> str:
    key = to_ascii(lower(style.strip()))
    key = _STYLE_ALIASES.get(key, key)
    if key not in DATE_STYLES:
        raise ValueError(f"Bilinmeyen tarih biçimi: {style!r}. Desteklenenler: iso, short (kısa), long (uzun), full (tam)")
    return key


def format_date(text: str, style: str = "long") -> Optional[str]:
    """Tarihi istenen biçimde yazar; tarih değilse ``None``. ``"2026-12-25" -> "25 Aralık 2026"``

    Biçimler: ``"long"`` (uzun) 25 Aralık 2026, ``"full"`` (tam) 25 Aralık 2026 Cuma,
    ``"short"`` (kısa) 25.12.2026, ``"iso"`` 2026-12-25.
    """
    key = _style(style)
    r = _parse(text)
    if r is None:
        return None
    y, m, d = r
    if key == "iso":
        return f"{y:04d}-{m:02d}-{d:02d}"
    if key == "short":
        return f"{d:02d}.{m:02d}.{y:04d}"
    out = f"{d} {_MONTHS[m - 1]} {y}"
    return f"{out} {_DAYS[_weekday(y, m, d)]}" if key == "full" else out
