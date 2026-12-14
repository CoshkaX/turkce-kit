"""Sayıları ve para tutarlarını Türkçe yazıya çevirme."""

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Union

__all__ = ["number_to_words", "amount_to_words", "CURRENCIES"]

_ONES = ["", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz"]
_TENS = ["", "on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan"]
_SCALES = ["", "bin", "milyon", "milyar", "trilyon", "katrilyon", "kentilyon"]
_LIMIT = 10 ** (3 * len(_SCALES))  # 10^21

CURRENCIES = {
    "TRY": ("lira", "kuruş"),
    "USD": ("dolar", "sent"),
    "EUR": ("avro", "sent"),
    "GBP": ("sterlin", "peni"),
}


def _under_thousand(n: int) -> list:
    words = []
    hundreds, rest = divmod(n, 100)
    if hundreds:
        if hundreds > 1:
            words.append(_ONES[hundreds])
        words.append("yüz")
    tens, ones = divmod(rest, 10)
    if tens:
        words.append(_TENS[tens])
    if ones:
        words.append(_ONES[ones])
    return words


def number_to_words(number: int) -> str:
    """Tam sayıyı Türkçe yazıya çevirir. ``1234 -> "bin iki yüz otuz dört"``

    Mutlak değeri 10^21'den küçük tam sayıları destekler (kentilyona kadar).
    """
    if isinstance(number, bool) or not isinstance(number, int):
        raise TypeError("number_to_words yalnızca tam sayı (int) kabul eder")
    if abs(number) >= _LIMIT:
        raise ValueError("Sayı desteklenen aralığın dışında (|n| < 10^21)")
    if number == 0:
        return "sıfır"
    if number < 0:
        return "eksi " + number_to_words(-number)

    groups = []
    while number:
        number, group = divmod(number, 1000)
        groups.append(group)

    words = []
    for index in range(len(groups) - 1, -1, -1):
        group = groups[index]
        if not group:
            continue
        if index == 1 and group == 1:
            words.append("bin")  # "bir bin" değil, "bin"
            continue
        words.extend(_under_thousand(group))
        if index:
            words.append(_SCALES[index])
    return " ".join(words)


# Desteklenen en büyük tutar 21 basamaklı; çok uzun girdiler baştan reddedilir.
_MAX_AMOUNT_CHARS = 64

_GROUPED = re.compile(r"^[0-9]{1,3}(\.[0-9]{3})+$|^[0-9]{1,3}(,[0-9]{3})+$")


# Tutarın başında ya da sonunda yazılabilen para birimi işaretleri: "100 TL", "₺1.250,50", "$5"
_MARKERS = {
    "TRY": ("₺", "TL", "TRY", "LİRA", "LIRA"),
    "USD": ("$", "USD", "DOLAR"),
    "EUR": ("€", "EUR", "AVRO", "EURO"),
    "GBP": ("£", "GBP", "STERLİN", "STERLIN"),
}
_MARKER_RE = re.compile(
    r"^\s*(" + "|".join(re.escape(m) for ms in _MARKERS.values() for m in sorted(ms, key=len, reverse=True)) + r")?\s*"
    r"(.*?)\s*(" + "|".join(re.escape(m) for ms in _MARKERS.values() for m in sorted(ms, key=len, reverse=True)) + r")?\s*$",
    re.IGNORECASE | re.DOTALL,
)


def _strip_marker(text: str, currency: str) -> str:
    m = _MARKER_RE.match(text)
    if not m:
        return text
    for mark in (m.group(1), m.group(3)):
        if mark:
            code = next(c for c, ms in _MARKERS.items() if mark.upper() in ms or upper_tr(mark) in ms)
            if code != currency:
                raise ValueError(f"Tutardaki para birimi ({code}) istenen para birimiyle ({currency}) uyuşmuyor: {text!r}")
    return m.group(2)


def upper_tr(s: str) -> str:
    return s.replace("i", "İ").replace("ı", "I").upper()


def _parse_amount(text: str, currency: str = "TRY") -> Decimal:
    if len(text) > _MAX_AMOUNT_CHARS:
        raise ValueError("Tutar metni çok uzun")
    s = _strip_marker(text, currency)
    s = s.strip().replace(" ", "").replace("\u00a0", "").replace("\u202f", "")
    sign = ""
    if s[:1] in "+-" and s:
        sign, s = s[0], s[1:]
    if not s or not re.fullmatch(r"[0-9.,]+", s):
        raise ValueError(f"Geçersiz tutar: {text!r}")

    last_dot, last_comma = s.rfind("."), s.rfind(",")
    if last_dot >= 0 and last_comma >= 0:
        dec_sep = "." if last_dot > last_comma else ","
    elif last_comma >= 0:
        dec_sep = "," if s.count(",") == 1 else None
    elif last_dot >= 0:
        dec_sep = "." if s.count(".") == 1 else None
    else:
        dec_sep = None

    if dec_sep:
        int_part, frac_part = s.rsplit(dec_sep, 1)
        if not re.fullmatch(r"[0-9]+", frac_part):
            raise ValueError(f"Geçersiz tutar: {text!r}")
    else:
        int_part, frac_part = s, ""

    if not re.fullmatch(r"[0-9]+", int_part):
        if not _GROUPED.match(int_part) or (dec_sep and dec_sep in int_part):
            raise ValueError(f"Geçersiz tutar: {text!r}")
        int_part = int_part.replace(".", "").replace(",", "")

    return Decimal(f"{sign}{int_part}.{frac_part or '0'}")


def amount_to_words(amount: Union[str, int, float, Decimal], currency: str = "TRY") -> str:
    """Para tutarını Türkçe yazıya çevirir (faturalardaki "yalnız ..." satırı için).

    ``"123,45" -> "yüz yirmi üç lira kırk beş kuruş"``

    - Metin girdide hem ``1.234,56`` (Türkçe) hem ``1,234.56`` biçimi anlaşılır.
      Tek ayraç varsa ondalık ayracı sayılır (``"1.000"`` = bir lira; bin için ``"1.000,00"`` yazın).
    - Başta ya da sonda para birimi yazılabilir: ``"100 TL"``, ``"₺1.250,50"``, ``"$5"`` (USD ile).
    - Kuruşlar 2 basamağa yarım yukarı yuvarlanır.
    - Kesin sonuç için ``float`` yerine metin ya da ``Decimal`` verin.
    """
    units = CURRENCIES.get(currency.upper())
    if units is None:
        raise ValueError(f"Bilinmeyen para birimi: {currency!r}. Desteklenen: {', '.join(CURRENCIES)}")
    main_unit, sub_unit = units

    if isinstance(amount, bool):
        raise TypeError("Geçersiz tutar türü")
    if isinstance(amount, str):
        value = _parse_amount(amount, currency.upper())
    elif isinstance(amount, float) and (amount != amount or amount in (float("inf"), float("-inf"))):
        raise ValueError(f"Geçersiz tutar: {amount!r}")
    elif isinstance(amount, (int, float)):
        value = Decimal(repr(amount)) if isinstance(amount, float) else Decimal(amount)
    elif isinstance(amount, Decimal):
        value = amount
    else:
        raise TypeError("Geçersiz tutar türü")
    try:
        cents = int((abs(value) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except InvalidOperation:
        raise ValueError(f"Geçersiz tutar: {amount!r}") from None

    whole, frac = divmod(cents, 100)
    parts = []
    if whole:
        parts.append(f"{number_to_words(whole)} {main_unit}")
    if frac:
        parts.append(f"{number_to_words(frac)} {sub_unit}")
    if not parts:
        return f"sıfır {main_unit}"
    prefix = "eksi " if value < 0 else ""
    return prefix + " ".join(parts)
