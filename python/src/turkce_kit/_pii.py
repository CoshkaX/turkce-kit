"""Metindeki kişisel verileri bulma ve maskeleme (KVKK için).

Sayısal veriler (TCKN, VKN, IBAN, kart, telefon, plaka) yalnızca kendi doğrulama
algoritmasından geçerse kişisel veri sayılır; böylece rastgele sayılar maskelenmez.

Bu modül TypeScript sürümüyle (js/src/pii.ts) birebir aynı mantıkla yazılmıştır.
"""

import re
from typing import Dict, Iterable, List, NamedTuple, Optional

from ._validators import is_valid_iban, is_valid_tckn, is_valid_vkn, normalize_phone, normalize_plate

__all__ = ["PII_TYPES", "PiiMatch", "find_pii", "mask_pii"]

# tür -> maske etiketi. Varsayılan türler: VKN hariç hepsi (10 haneli sayıların ~%10'u
# VKN algoritmasından tesadüfen geçer; yalnızca istenirse aranır).
PII_TYPES: Dict[str, str] = {
    "email": "E-POSTA",
    "iban": "IBAN",
    "card": "KART",
    "tckn": "TCKN",
    "phone": "TELEFON",
    "plate": "PLAKA",
    "vkn": "VKN",
}
DEFAULT_TYPES = ("email", "iban", "card", "tckn", "phone", "plate")

_D = "(?<![0-9])"  # öncesinde rakam yok
_E = "(?![0-9])"  # sonrasında rakam yok
_PATTERNS = {
    "email": re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(?![A-Za-z0-9])"),
    "iban": re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{2}[0-9]{2}( ?[A-Za-z0-9]{4}){2,7}( ?[A-Za-z0-9]{1,4})?(?![A-Za-z0-9])"),
    "card": re.compile(_D + r"[3-6][0-9]{3}([ -]?[0-9]{4}){2}[ -]?[0-9]{1,7}" + _E),
    "tckn": re.compile(_D + r"[1-9][0-9]{10}" + _E),
    "phone": re.compile(_D + r"((\+ ?90|0090|0) ?)?(\([0-9]{3}\)|[0-9]{3})[ .-]?[0-9]{3}[ .-]?[0-9]{2}[ .-]?[0-9]{2}" + _E),
    "plate": re.compile(r"(?<![0-9A-Za-zÇĞİÖŞÜçğıöşü])(0[1-9]|[1-7][0-9]|8[01]) ?[A-Z]{1,3} ?[0-9]{2,5}(?![0-9A-Za-zÇĞİÖŞÜçğıöşü])"),
    "vkn": re.compile(_D + r"[0-9]{10}" + _E),
}


_NOT_PLATE = {"TL", "YTL", "TRY", "USD", "EUR", "GBP", "KG", "GR", "MG", "CM", "MM", "KM", "MT", "LT", "ML", "CC",
              "KB", "MB", "GB", "TB", "HZ", "KW", "W", "AM", "PM", "DK", "SN", "SA", "AY", "YIL", "GUN"}


def _luhn(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def _valid(kind: str, value: str) -> bool:
    if kind == "email":
        return True
    if kind == "iban":
        return is_valid_iban(value)
    if kind == "card":
        digits = re.sub(r"[ -]", "", value)
        return 13 <= len(digits) <= 19 and _luhn(digits)
    if kind == "tckn":
        return is_valid_tckn(value)
    if kind == "vkn":
        return is_valid_vkn(value)
    if kind == "phone":
        digits = re.sub(r"[^0-9]", "", value)
        # 0'sız 10 hane yalnızca cep telefonu (5xx) ise kabul: aksi halde sıradan sayılar yakalanır
        if len(digits) == 10 and digits[0] != "5":
            return False
        return normalize_phone(value) is not None
    if kind == "plate":
        plate = normalize_plate(value)
        # "12 TL 500", "5 KG 250" gibi birim/para birimi içeren ifadeler plaka sayılmaz
        return plate is not None and plate.split(" ")[1] not in _NOT_PLATE
    return False


class PiiMatch(NamedTuple):
    """Bulunan kişisel veri: tür, metindeki [başlangıç, bitiş) konumu ve değer."""

    type: str
    start: int
    end: int
    value: str


def _check_types(types: Optional[Iterable[str]]) -> List[str]:
    chosen = list(DEFAULT_TYPES) if types is None else list(types)
    for t in chosen:
        if t not in PII_TYPES:
            raise ValueError(f"Bilinmeyen kişisel veri türü: {t!r}. Desteklenenler: {', '.join(PII_TYPES)}")
    return chosen


def find_pii(text: str, types: Optional[Iterable[str]] = None) -> List[PiiMatch]:
    """Metindeki kişisel verileri bulur. Çakışmalarda önce e-posta, IBAN, kart, TCKN, telefon, plaka, VKN gelir.

    ``find_pii("TC: 10000000146")`` -> ``[PiiMatch(type='tckn', start=4, end=15, value='10000000146')]``
    """
    chosen = _check_types(types)
    found: List[PiiMatch] = []
    taken = bytearray(len(text))  # başka bir türe ayrılmış karakterler
    for kind in PII_TYPES:  # öncelik sırası
        if kind not in chosen:
            continue
        for m in _PATTERNS[kind].finditer(text):
            a, b = m.start(), m.end()
            value = m.group(0)
            # IBAN/telefon sonundaki boşluk vb. kırp
            stripped = value.rstrip(" .-")
            b -= len(value) - len(stripped)
            value = stripped
            if any(taken[a:b]):
                continue
            if _valid(kind, value):
                found.append(PiiMatch(kind, a, b, value))
                taken[a:b] = b"\x01" * (b - a)
    found.sort(key=lambda x: x.start)
    return found


def mask_pii(text: str, types: Optional[Iterable[str]] = None, mask: str = "[{label}]") -> str:
    """Metindeki kişisel verileri etiketle değiştirir.

    ``mask_pii("Beni 0532 123 45 67'den ara, TC'm 10000000146.")`` ->
    ``"Beni [TELEFON]'den ara, TC'm [TCKN]."``

    - ``types``: aranacak türler (varsayılan: e-posta, IBAN, kart, TCKN, telefon, plaka; ``"vkn"`` isteğe bağlı).
    - ``mask``: ``{label}`` (TCKN, TELEFON...) ve ``{type}`` (tckn, phone...) kullanılabilir;
      ör. ``"***"`` ya da ``"<{type}>"``.
    """
    out = []
    last = 0
    for m in find_pii(text, types):
        out.append(text[last:m.start])
        out.append(mask.replace("{label}", PII_TYPES[m.type]).replace("{type}", m.type))
        last = m.end
    out.append(text[last:])
    return "".join(out)
