"""Tekrar eden metinleri bulma.

Bu modül TypeScript sürümüyle (js/src/dedupe.ts) birebir aynı mantıkla yazılmıştır.
"""

import re
import unicodedata
from typing import Iterable, List

from ._case import lower
from ._chars import WS
from ._clean import clean_text
from ._morph import deasciify

__all__ = ["dedupe_key", "drop_duplicates"]

# Anlamı değiştirmeyen noktalama. %, +, #, $, & ve emojiler bilerek yoktur: "C++" ile "C", "%5" ile "5" farklıdır.
_PUNCT = re.compile(r"[.,;:!?…\"()\[\]{}<>*_~|/\\•·–—]")
_DASH = re.compile(r"(?<=[^ ])-|-(?![0-9])")  # "-5" eksi beştir, "e-posta" ile "e posta" aynıdır
_SMILEY = re.compile(r"(?<![^ ])[:;=]-?([()dp])(?![^ ])")
_SMILEY_MARK = {")": "\x01", "(": "\x02", "d": "\x03", "p": "\x04"}  # noktalama atılırken kaybolmasın
_VARIATION = re.compile("[\ufe0e\ufe0f]")


def dedupe_key(text: str) -> str:
    """Aynı sayılacak metinler için aynı anahtarı üretir. ``"Cok guzel" ve "Çok güzel!" -> "çok güzel"``

    Büyük/küçük harf, eksik Türkçe karakter, noktalama, kesme işareti ve boşluk farkları yok sayılır.
    Emoji, gülen yüz, sayı ve kelime farkları korunur.
    """
    s = clean_text(text, single_line=True)
    k = lower(deasciify(s))
    k = _SMILEY.sub(lambda m: _SMILEY_MARK[m.group(1)], k)
    k = _VARIATION.sub("", k).replace("'", "")
    k = _DASH.sub(" ", _PUNCT.sub(" ", k))
    k = " ".join(p for p in k.split(" ") if p)
    return k or s


def drop_duplicates(texts: Iterable[str], exact: bool = False) -> List[str]:
    """Listedeki tekrarları atar, ilk geçeni bırakır. ``["Cok guzel", "Çok güzel!", "Kötü"] -> ["Cok guzel", "Kötü"]``

    ``exact=True`` yalnızca harfi harfine aynı metinleri tekrar sayar. Boş metinler tekrar sayılmaz.
    """
    seen = set()
    out = []
    for text in texts:
        key = text if exact else dedupe_key(text)
        if text.strip(WS):
            if key in seen:
                continue
            seen.add(key)
        out.append(text)
    return out
