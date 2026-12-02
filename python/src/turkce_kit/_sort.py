"""Türk alfabesine göre sıralama."""

from typing import Iterable, List, Tuple

from ._case import lower

__all__ = ["sort_key", "compare", "sort"]

# Q, W, X Türk alfabesinde yok ama yabancı kelimeler için CLDR'deki yerlerine konur.
_ALPHABET = "abcçdefgğhıijklmnoöpqrsştuüvwxyz"
_LETTER_RANK = {ch: 100 + i for i, ch in enumerate(_ALPHABET)}
_ACCENT_FOLD = {"â": "a", "î": "i", "û": "u"}

Key = Tuple[Tuple[int, ...], Tuple[int, ...], Tuple[int, ...]]


def _primary(ch: str) -> int:
    ch = _ACCENT_FOLD.get(ch, ch)
    if "0" <= ch <= "9":
        return ord(ch) - ord("0")
    rank = _LETTER_RANK.get(ch)
    if rank is not None:
        return rank
    return 1000 + ord(ch)


def sort_key(text: str) -> Key:
    """``sorted(liste, key=sort_key)`` ile kullanılabilecek sıralama anahtarı.

    Sıra: önce harfler (Türk alfabesi, â/î/û aksansız sayılır), sonra
    küçük harf büyük harften önce gelir, en son karakter kodlarına bakılır.
    """
    # Karakter karakter küçültülür; böylece uzunluk değişmez ve TS sürümüyle birebir aynı olur.
    low = [lower(c)[:1] or c for c in text]
    primary = tuple(_primary(c) for c in low)
    case = tuple(0 if c == lc else 1 for c, lc in zip(text, low))
    raw = tuple(ord(c) for c in text)
    return (primary, case, raw)


def compare(a: str, b: str) -> int:
    """``a`` önce gelirse -1, eşitse 0, sonra gelirse 1 döner."""
    ka, kb = sort_key(a), sort_key(b)
    return (ka > kb) - (ka < kb)


def sort(items: Iterable[str], reverse: bool = False) -> List[str]:
    """Metinleri Türk alfabesine göre sıralanmış yeni bir liste olarak döndürür."""
    return sorted(items, key=sort_key, reverse=reverse)
