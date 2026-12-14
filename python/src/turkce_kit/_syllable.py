"""Türkçe heceleme: "kitaplarımız" -> ki-tap-la-rı-mız.

Kurallar: her hecede bir ünlü bulunur. İki ünlü arasında
- ünsüz yoksa ünlüler ayrılır (sa-at, ai-le),
- bir ünsüz varsa sonraki heceye geçer (ki-tap),
- iki ünsüz varsa araya girilir (kar-deş),
- üç ya da daha fazla ünsüz varsa son ünsüz sonraki heceye geçer (Türk-çe); son iki ünsüz yabancı
  kökenli kelimelerdeki bir başlangıç kümesiyse (tr, pr, kr, bl...) ikisi birlikte geçer (kon-trol, e-lek-trik).
Kelime başı ve sonundaki ünsüz kümeleri ilk ve son heceye kalır (spor, tren, Türk).

Bu modül TypeScript sürümüyle (js/src/syllable.ts) birebir aynı mantıkla yazılmıştır.
"""

from typing import List

from ._case import lower
from ._morph import _word_spans

__all__ = ["syllables", "hyphenate"]

_VOWELS = set("aeıioöuüâîû")
_ONSETS = {"tr", "pr", "kr", "br", "dr", "gr", "fr", "pl", "bl", "kl", "fl", "gl"}
_APOSTROPHES = "'’‘ʼ"


def syllables(word: str) -> List[str]:
    """Kelimeyi hecelerine ayırır. ``"kitaplarımız" -> ["ki", "tap", "la", "rı", "mız"]``

    Kesme işareti önceki hecede kalır: ``"Ankara'ya" -> ["An", "ka", "ra'", "ya"]``.
    Ünlüsü olmayan (THY) ya da harf dışı karakter içeren parçalar bölünmez.
    """
    if not word:
        return []
    letters = [c for c in word if c not in _APOSTROPHES]
    if not all(c.isalpha() for c in letters):
        return [word]
    low = [lower(c)[:1] or c for c in letters]
    vowels = [i for i, c in enumerate(low) if c in _VOWELS]
    if len(vowels) < 2:
        return [word]
    cuts = []
    for v1, v2 in zip(vowels, vowels[1:]):
        n = v2 - v1 - 1
        if n == 0:
            cuts.append(v2)
        elif n <= 2:
            cuts.append(v2 - 1)
        elif "".join(low[v2 - 2:v2]) in _ONSETS:
            cuts.append(v2 - 2)
        else:
            cuts.append(v2 - 1)
    # Harf konumlarını özgün kelimedeki konumlara çevir (kesme işaretleri önceki hecede kalır)
    positions = [i for i, c in enumerate(word) if c not in _APOSTROPHES]
    parts = []
    start = 0
    for cut in cuts:
        end = positions[cut]
        parts.append(word[start:end])
        start = end
    parts.append(word[start:])
    return parts


def hyphenate(text: str, separator: str = "-") -> str:
    """Metindeki her kelimeyi hecelerine ayırır; boşluk ve noktalama korunur.

    ``"Kitaplarımızı okuduk." -> "Ki-tap-la-rı-mı-zı o-ku-duk."``
    """
    out = []
    last = 0
    for start, end in _word_spans(text):
        out.append(text[last:start])
        out.append(separator.join(syllables(text[start:end])))
        last = end
    out.append(text[last:])
    return "".join(out)
