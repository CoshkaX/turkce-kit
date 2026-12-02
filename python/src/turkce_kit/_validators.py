"""Türkiye'ye özgü doğrulayıcılar: TCKN, VKN, IBAN, plaka, telefon."""

import re
from typing import Optional, Union

from ._case import upper

__all__ = [
    "is_valid_tckn",
    "is_valid_vkn",
    "is_valid_iban",
    "format_iban",
    "normalize_plate",
    "is_valid_plate",
    "normalize_phone",
    "is_valid_phone",
]


def _as_text(value: Union[str, int]) -> str:
    if isinstance(value, bool):
        return ""
    return str(value).strip() if isinstance(value, (str, int)) else ""


def is_valid_tckn(value: Union[str, int]) -> bool:
    """T.C. Kimlik Numarasının algoritmaya uygun olup olmadığını kontrol eder.

    Yalnızca matematiksel kontrol yapar; numaranın gerçekten birine ait
    olduğunu doğrulamaz.
    """
    s = _as_text(value)
    if not re.fullmatch(r"[1-9][0-9]{10}", s):
        return False
    d = [int(c) for c in s]
    odd, even = sum(d[0:9:2]), sum(d[1:8:2])
    if (odd * 7 - even) % 10 != d[9]:
        return False
    return sum(d[:10]) % 10 == d[10]


def is_valid_vkn(value: Union[str, int]) -> bool:
    """10 haneli Vergi Kimlik Numarasının algoritmaya uygun olup olmadığını kontrol eder."""
    s = _as_text(value)
    if not re.fullmatch(r"[0-9]{10}", s):
        return False
    total = 0
    for i in range(9):
        t = (int(s[i]) + 9 - i) % 10
        total += 9 if t == 9 else (t * 2 ** (9 - i)) % 9
    return (10 - total % 10) % 10 == int(s[9])


def _clean_iban(value: str) -> str:
    return re.sub(r"\s+", "", value).upper() if isinstance(value, str) else ""


def is_valid_iban(value: str) -> bool:
    """IBAN'ı mod-97 ile doğrular. Boşluklar ve küçük harf kabul edilir.

    TR IBAN'ları için ayrıca uzunluk (26) ve biçim kontrolü yapılır.
    """
    s = _clean_iban(value)
    if not re.fullmatch(r"[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}", s):
        return False
    if s.startswith("TR") and not re.fullmatch(r"TR[0-9]{24}", s):
        return False
    rearranged = s[4:] + s[:4]
    remainder = 0
    for ch in rearranged:
        part = str(int(ch, 36))
        for digit in part:
            remainder = (remainder * 10 + int(digit)) % 97
    return remainder == 1


def format_iban(value: str) -> Optional[str]:
    """Geçerli IBAN'ı 4'erli gruplar halinde yazar, geçersizse ``None`` döner."""
    if not is_valid_iban(value):
        return None
    s = _clean_iban(value)
    return " ".join(s[i : i + 4] for i in range(0, len(s), 4))


_PLATE = re.compile(r"([0-9]{2})([A-Z]{1,3})([0-9]{2,5})")
_PLATE_LETTERS = set("ABCDEFGHIJKLMNOPRSTUVYZ")
_PLATE_DIGITS = {1: (4, 5), 2: (3, 4), 3: (2, 3)}


def normalize_plate(value: str) -> Optional[str]:
    """Türk araç plakasını ``"34 ABC 123"`` biçimine getirir, geçersizse ``None`` döner.

    Kurallar: il kodu 01-81; 1 harf + 4-5 rakam, 2 harf + 3-4 rakam veya
    3 harf + 2-3 rakam. Q, W, X ve Türkçe karakterler plakada kullanılmaz.
    """
    if not isinstance(value, str):
        return None
    s = re.sub(r"[\s\-]+", "", upper(value)).replace("İ", "I")
    m = _PLATE.fullmatch(s)
    if not m:
        return None
    city, letters, digits = m.groups()
    if not 1 <= int(city) <= 81:
        return None
    if not set(letters) <= _PLATE_LETTERS:
        return None
    lo, hi = _PLATE_DIGITS[len(letters)]
    if not lo <= len(digits) <= hi:
        return None
    return f"{city} {letters} {digits}"


def is_valid_plate(value: str) -> bool:
    """Plakanın Türk plaka kurallarına uyup uymadığını döndürür."""
    return normalize_plate(value) is not None


def normalize_phone(value: str) -> Optional[str]:
    """Türkiye telefon numarasını E.164 biçimine (``+905321234567``) getirir.

    Geçersizse ``None`` döner. Ulusal numaranın 2, 3, 4, 5 veya 8 ile
    başlaması beklenir (sabit hat, GSM, 850 vb.).
    """
    if not isinstance(value, str):
        return None
    digits = re.sub(r"[^0-9]", "", value)
    if digits.startswith("0090"):
        digits = digits[2:]
    if len(digits) == 12 and digits.startswith("90"):
        national = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        national = digits[1:]
    elif len(digits) == 10:
        national = digits
    else:
        return None
    if national[0] not in "23458":
        return None
    return "+90" + national


def is_valid_phone(value: str) -> bool:
    """Telefon numarasının geçerli bir Türkiye numarası olup olmadığını döndürür."""
    return normalize_phone(value) is not None
