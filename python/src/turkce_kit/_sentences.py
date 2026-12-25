"""Metni cümlelere bölme.

Bu modül TypeScript sürümüyle (js/src/sentences.ts) birebir aynı mantıkla yazılmıştır.
"""

import re
from typing import List

from ._case import lower
from ._chars import NEWLINES, WS, is_lower, is_upper

__all__ = ["split_sentences"]

_END = ".!?…"
_CLOSE = "\"'”’»)]}"
_OPEN = "\"'“‘„«([{"
_LINE = re.compile("[" + NEWLINES + "]+")
_DIGITS = re.compile(r"[0-9]+")
_ROMAN = re.compile(r"[IVXLCDM]+")

# Ardından her zaman ad, sayı ya da açıklama gelen kısaltmalar: cümle bitirmezler.
_ABBR = set(
    "dr prof doç yrd öğr arş uzm müh mim ecz vet hz dt psk alb yb bnb yzb tğm ütğm tuğg tümg korg "
    "bkz krş örn no nr tel cad cd sk mah mh blv bulv apt ltd şti aş çev yy mr mrs ms bşk".split()
)
# Küçük harfle yazıldığında başka bir kelime ya da ölçü birimi olanlar yalnızca büyük harfle başlarsa kısaltmadır.
_ABBR_CAP = set("av op gen org sok ed yay haz sn gör md mad st ör jr sf".split())
# Cümle sonunda da bulunabilenler: yalnızca küçük harf gelirse cümle sürer.
_ABBR_END = set("vb vs vd km cm mm kg gr mg lt ml dk sn sa bl ad s m g t yy m.ö m.s".split())
# "geldi.Sonra" gibi boşluğu unutulmuş cümlelerde alan adı ve dosya uzantıları bölünmez.
_NOT_GLUED = set("com net org tr edu gov js ts py io ai co info biz app dev pdf doc docx xls xlsx csv txt jpg png html".split())


def _informal(text: str) -> bool:
    """Metin küçük harfle başlıyorsa yazan büyük/küçük harfe dikkat etmiyor demektir."""
    for ch in text:
        if is_lower(ch):
            return True
        if is_upper(ch):
            return False
    return False


def split_sentences(text: str) -> List[str]:
    """Metni cümlelere böler. ``"Dr. Ali geldi. 3. sınıfı gördü." -> ["Dr. Ali geldi.", "3. sınıfı gördü."]``

    - Kısaltmalar (Dr., vb., T.C.), sıra sayıları (3. sınıf, II. Murat), tutarlar (1.250,50) ve
      alan adları (site.com) bölünmez.
    - Satır sonu da cümle sonu sayılır.
    - Baştan sona küçük harfle yazılmış yorumlarda noktadan sonra küçük harf gelse de bölünür.
    """
    informal = _informal(text)
    out: List[str] = []
    for line in _LINE.split(text):
        _split_line(line, informal, out)
    return out


def _add(piece: str, out: List[str]) -> None:
    piece = piece.strip(WS)
    if piece:
        out.append(piece)


def _split_line(line: str, informal: bool, out: List[str]) -> None:
    n = len(line)
    start = i = 0
    nxt = 0  # noktalamadan sonraki ilk harf ya da rakam (yalnızca ileri gider)
    while i < n:
        if line[i] not in _END:
            i += 1
            continue
        j = i
        while j < n and line[j] in _END:
            j += 1
        k = j
        while k < n and line[k] in _CLOSE:
            k += 1
        nxt = max(nxt, k)
        while nxt < n and not line[nxt].isalpha() and not "0" <= line[nxt] <= "9":
            nxt += 1
        if nxt >= n:
            break  # geriye yalnızca noktalama ya da emoji kaldı: cümleye aittir
        if line[k] in WS:
            split = _is_boundary(line, i, j, k, line[nxt], informal)
        else:
            split = k == j and _is_glued(line, start, i, j)
        if split:
            _add(line[start:k], out)
            start = k
        i = k
    _add(line[start:], out)


def _word_before(line: str, i: int) -> str:
    a = i
    while a > 0 and line[a - 1] not in WS and line[a - 1] not in _OPEN:
        a -= 1
    return line[a:i]


def _is_dotted(word: str) -> bool:
    parts = word.split(".")
    return len(parts) > 1 and all(p.isalpha() and len(p) <= 3 for p in parts)


def _is_boundary(line: str, i: int, j: int, k: int, following: str, informal: bool) -> bool:
    """line[i:j] noktalama, line[k] boşluk, following sonraki ilk harf: burada cümle biter mi?"""
    low = is_lower(following)
    marks = line[i:j]
    if low and (not informal or k > j):
        return False
    if marks != ".":
        return not (low and marks[0] in ".…")  # "ama... neyse"
    word = _word_before(line, i)
    w = lower(word)
    if w in _ABBR or (w in _ABBR_CAP and word[:1] != w[:1]):
        return False
    if low and w in _ABBR_END:
        return False
    if len(word) == 1 and (is_upper(word) or word.isalpha() and "0" <= following <= "9"):
        return False  # M. Kemal, s. 45, d. 1950
    if _is_dotted(word) and w not in _ABBR_END:
        return False  # T.C., A.Ş.
    if _DIGITS.fullmatch(word):
        # 3. sınıf, 19. Yüzyıl; ama "1990. Sonra", "0532 123 45 67. Arayın", "yüzde 20. Bu"
        return not low and (len(word) > 2 or _after_number(line, i - len(word)))
    if len(word) > 1 and _ROMAN.fullmatch(word):
        return False  # II. Abdülhamit
    return True


def _after_number(line: str, a: int) -> bool:
    """line[a:] ile başlayan sayının önünde başka bir sayı ya da "yüzde", "saat" mi var?"""
    e = a
    while e > 0 and line[e - 1] in WS:
        e -= 1
    before = _word_before(line, e)
    return e < a and ("0" <= before[-1:] <= "9" or lower(before) in ("yüzde", "saat"))


def _is_glued(line: str, start: int, i: int, j: int) -> bool:
    """ "geldi.Sonra gitti": noktadan sonra boşluk unutulmuş mu?"""
    n = len(line)
    if j + 1 >= n or not is_upper(line[j]) or not is_lower(line[j + 1]):
        return False
    a = i
    while a > start and line[a - 1].isalpha():
        a -= 1
    word = line[a:i]
    if len(word) < (3 if line[i] == "." else 2) or not is_lower(word[-1]) or lower(word) in _ABBR:
        return False
    if a > start and line[a - 1] not in WS and line[a - 1] not in _OPEN:
        return False  # www.site.Com, ali@site.Com, a/b.Dosya
    e = j
    while e < n and line[e].isalpha():
        e += 1
    return lower(line[j:e]) not in _NOT_GLUED and line[e:e + 1] not in ("@", "/")
