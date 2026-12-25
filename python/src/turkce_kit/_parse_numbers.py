"""Yazıyla yazılmış sayı ve tutarları rakama çevirme (number_to_words ve amount_to_words'ün tersi).

Bu modül TypeScript sürümüyle (js/src/parse-numbers.ts) birebir aynı mantıkla yazılmıştır.
Ara değerler yüzde bir hassasiyetle (kuruş) tam sayı olarak tutulur; kayan nokta kullanılmaz.
"""

import re
import unicodedata
from decimal import Decimal
from typing import List, Optional, Tuple

from ._case import lower
from ._chars import WS
from ._numbers import _LIMIT, _ONES, _SCALES, _TENS, CURRENCIES
from ._text import to_ascii

__all__ = ["words_to_number", "words_to_amount"]

# kelime -> (tür, değer). Türler: d (1-9), t (10-90), h (yüz), s (bin ve üstü), z (sıfır), b (buçuk), y (yarım),
# m (ana birim), c (alt birim), - (eksi), v (ve), q (yalnız), n (Türk/ABD: para birimi adının başı)
_VOCAB = {}
for _i in range(1, 10):
    _VOCAB[_ONES[_i]] = ("d", _i)
    _VOCAB[_TENS[_i]] = ("t", _i * 10)
for _i in range(1, len(_SCALES)):
    _VOCAB[_SCALES[_i]] = ("s", 1000**_i)
_VOCAB.update({"yüz": ("h", 100), "sıfır": ("z", 0), "buçuk": ("b", 50), "yarım": ("y", 50), "eksi": ("-", 0),
               "yalnız": ("q", 0), "yalnızca": ("q", 0), "ve": ("v", 0)})
_UNITS = {
    "TRY": ("₺ tl try lira lirası", "kuruş krş kr"),
    "USD": ("$ usd dolar doları", "sent cent"),
    "EUR": ("€ eur avro euro", "sent cent"),
    "GBP": ("£ gbp sterlin sterlini", "peni"),
}
_MAIN = {w: code for code, (main, _) in _UNITS.items() for w in main.split()}
_SUB = {}
for _code, (_, _sub) in _UNITS.items():
    for _w in _sub.split():
        _SUB.setdefault(_w, []).append(_code)
_NATION = {"türk": "TRY", "abd": "USD", "amerikan": "USD", "ingiliz": "GBP"}

_ALL = sorted(set(_VOCAB) | set(_MAIN) | set(_SUB) | set(_NATION), key=lambda w: (-len(w), w))
_DIGITS = re.compile(r"[0-9]+(?:,[0-9]{1,2})?")
_SPLIT = re.compile("[" + WS + "]+")
_MAX_CHARS = 300

Token = Tuple[str, int, str]  # tür, değer, kelime


def _same(ch: str, tr: str) -> bool:
    """Türkçe karaktersiz yazımı da kabul eder: "uc" = "üç", "SIFIR" / "sifir". Ama "ön", "on" değildir."""
    return ch == tr or ch == to_ascii(tr) or (ch == "ı" and tr == "i")


def _error(text: str) -> ValueError:
    return ValueError(f"Sayıya çevrilemedi: {text!r}")


def _tokens(text: str) -> List[Token]:
    if len(text) > _MAX_CHARS:
        raise ValueError("Metin çok uzun")
    s = lower(unicodedata.normalize("NFC", text)).strip(WS)
    s = s.rstrip(".!")
    out: List[Token] = []
    for part in _SPLIT.split(s):
        n = len(part)
        i = 0
        while i < n:
            if i and part[i] in ",-" and (i + 1 == n or not "0" <= part[i + 1] <= "9") and part[i - 1] not in ",-":
                i += 1  # "yirmi-beş", "yüz lira, elli kuruş"
                continue
            m = _DIGITS.match(part, i)
            if m:
                whole, _, frac = m.group(0).partition(",")
                out.append(("#", int(whole) * 100 + int((frac + "00")[:2]), m.group(0)))
                i = m.end()
                continue
            for w in _ALL:
                if i + len(w) <= n and all(_same(part[i + k], w[k]) for k in range(len(w))):
                    break
            else:
                raise _error(text)
            if w in _VOCAB:
                kind, value = _VOCAB[w]
            else:
                kind, value = ("m" if w in _MAIN else "c" if w in _SUB else "n"), 0
            out.append((kind, value, w))
            i += len(w)
    return out


def _group(toks: List[Token], i: int) -> Tuple[int, int, bool]:
    """1000'den küçük grup: (yüzde bir cinsinden değer, sonraki konum, buçuk var mı)."""
    n = len(toks)
    value = 0
    a = i
    kind = toks[i][0] if i < n else ""
    if kind == "y":  # yarım milyon
        return 50, i + 1, True
    if kind == "#":
        value = toks[i][1]
        i += 1
        if value % 100 == 0 and 100 <= value < 1000 and i < n and toks[i][0] == "h":  # 5 yüz
            i += 1
            value *= 100
        half = value % 100 != 0
        if not half and i < n and toks[i][0] == "b":
            return value + 50, i + 1, True
        return value, i, half
    if kind == "h":
        value, i = 100, i + 1
    elif kind == "d" and i + 1 < n and toks[i + 1][0] == "h":
        value, i = toks[i][1] * 100, i + 2
    if i < n and toks[i][0] == "t":
        value += toks[i][1]
        i += 1
    if i < n and toks[i][0] == "d":
        value += toks[i][1]
        i += 1
    value *= 100
    if i > a and i < n and toks[i][0] == "b":
        return value + 50, i + 1, True
    return value, i, False


def _number(toks: List[Token], i: int) -> Optional[Tuple[int, int]]:
    """En uzun sayıyı okur: (yüzde bir cinsinden değer, sonraki konum)."""
    n = len(toks)
    if i < n and toks[i][0] == "z":
        return 0, i + 1
    total = 0
    last = _LIMIT
    start = i
    while i < n:
        digits = toks[i][0] == "#"
        value, j, half = _group(toks, i)
        if j < n and toks[j][0] == "s":
            scale = toks[j][1]
            if j == i:
                if scale != 1000:
                    return None  # "milyon" tek başına yazılmaz, "bin" yazılır
                value = 100
            elif value <= 0 or value >= 100000:
                return None
            if scale >= last:
                return None
            total += value * scale
            last = scale
            i = j + 1
            if half:
                break  # "iki buçuk milyon" sayının sonudur
            continue
        if j == i:
            break
        if digits and start != i and (value >= 100000 or value == 0):
            return None
        total += value
        i = j
        break
    if i == start:
        return None
    return total, i


def _currency_of(tok: Token, currency: str, text: str) -> None:
    word = tok[2]
    codes = [_MAIN[word]] if tok[0] == "m" else [_NATION[word]] if tok[0] == "n" else _SUB[word]
    if currency not in codes:
        raise ValueError(f"Metindeki para birimi istenen para birimiyle ({currency}) uyuşmuyor: {text!r}")


def _parse(text: str, toks: List[Token], currency: Optional[str]) -> int:
    """Yüzde bir cinsinden değer. currency None ise para birimi kabul edilmez."""
    n = len(toks)
    i = 0
    if i < n and toks[i][0] == "q":
        i += 1
    negative = i < n and toks[i][0] == "-"
    if negative:
        i += 1
    r = _number(toks, i)
    if r is None:
        raise _error(text)
    value, i = r
    if value >= _LIMIT * 100:
        raise ValueError("Sayı desteklenen aralığın dışında (|n| < 10^21)")
    if currency is not None and i < n:
        if toks[i][0] == "c":
            _currency_of(toks[i], currency, text)
            if value % 100:
                raise _error(text)
            value //= 100
            i += 1
        else:
            if toks[i][0] == "n":
                _currency_of(toks[i], currency, text)
                i += 1
            if i >= n or toks[i][0] != "m":
                raise _error(text)
            _currency_of(toks[i], currency, text)
            i += 1
            if i < n:
                if toks[i][0] == "v":
                    i += 1
                r = _number(toks, i)
                if r is None or value % 100:
                    raise _error(text)
                sub, i = r
                if sub % 100 or sub >= 10000 or i >= n or toks[i][0] != "c":
                    raise _error(text)
                _currency_of(toks[i], currency, text)
                value += sub // 100
                i += 1
    if i != n:
        raise _error(text)
    return -value if negative else value


def words_to_number(text: str) -> int:
    """Yazıyla yazılmış tam sayıyı rakama çevirir. ``"bin iki yüz otuz dört" -> 1234``

    Bitişik (``"yüzyirmiüç"``), Türkçe karaktersiz (``"uc yuz"``) ve karışık (``"3 milyon 200 bin"``,
    ``"iki buçuk milyon"``, ``"1,5 milyon"``) yazımlar da anlaşılır. Sayı olmayan ya da kurala uymayan
    metin ``ValueError`` verir.
    """
    value = _parse(text, _tokens(text), None)
    if value % 100:
        raise ValueError(f"Tam sayı değil: {text!r}")
    return value // 100


def _amount(text: str, toks: List[Token], currency: str) -> str:
    value = _parse(text, toks, currency)
    a = abs(value)
    return f"{'-' if value < 0 else ''}{a // 100}.{a % 100:02d}"


def _code(currency: str) -> str:
    code = currency.upper()
    if code not in CURRENCIES:
        raise ValueError(f"Bilinmeyen para birimi: {currency!r}. Desteklenen: {', '.join(CURRENCIES)}")
    return code


def words_to_amount(text: str, currency: str = "TRY") -> Decimal:
    """Yazıyla yazılmış tutarı sayıya çevirir. ``"yüz lira elli kuruş" -> Decimal("100.50")``

    ``"Yalnız yüz TL"``, ``"üç buçuk lira"``, ``"5 bin lira"`` da olur. Başka bir para birimi yazıyorsa hata verir.
    """
    return Decimal(_amount(text, _tokens(text), _code(currency)))


def to_number_text(text: str, currency: str = "TRY") -> str:
    """Dataset işlemi: para birimi varsa tutar ("100.50"), yoksa tam sayı ("1234")."""
    toks = _tokens(text)
    if any(t[0] in "mcn" for t in toks):
        return _amount(text, toks, currency)
    value = _parse(text, toks, None)
    if value % 100:
        raise ValueError(f"Tam sayı değil: {text!r}")
    return str(value // 100)
