"""Metin temizleme: Unicode biçimi, kesme işareti, tırnak, boşluk; isteğe bağlı URL, kullanıcı adı, emoji.

Bu modül TypeScript sürümüyle (js/src/clean.ts) birebir aynı mantıkla yazılmıştır.
"""

import re
import unicodedata

from ._chars import NEWLINES, SPACES

__all__ = ["clean_text"]

_LETTER = "A-Za-z\u00aa-\u02af\u0370-\u03ff\u0400-\u052f"
# Görünmeyen karakterler: sıfır genişlikli boşluk, BOM, yumuşak tire, yön işaretleri
_INVISIBLE = re.compile("[\u00ad\u061c\u180e\u200b\u200c\u200e\u200f\u202a-\u202e\u2060-\u2064\u2066-\u206f\ufeff]")
_JOINER = re.compile("(?<=[" + _LETTER + "])\u200d")
_CONTROL = re.compile("[\x00-\x08\x0e-\x1b\x7f-\x84\x86-\x9f]")
_APOSTROPHE = re.compile("[’‘ʼ‛]")
_ACCENT_APOSTROPHE = re.compile("(?<=[" + _LETTER + "0-9])[´`](?=[" + _LETTER + "])")
_QUOTE = re.compile("[“”„‟«»]")
_SPACE_RUN = re.compile("[" + SPACES + "]+")
_LINE_BREAK = re.compile("\r\n|[" + NEWLINES + "]")
_BLANK_LINES = re.compile("\n{3,}")

_TAIL = "(?:'[A-Za-zçğıöşüÇĞİÖŞÜâîû]+)?"  # adrese gelen ek de silinir: site.com'dan
_URL = re.compile(r"(?<![A-Za-z0-9])(?:[Hh][Tt][Tt][Pp][Ss]?://|[Ww][Ww][Ww]\.)[^ \n<>\"']*[^ \n<>\"'.,;:!?…)\]}]" + _TAIL)
_MENTION = re.compile(r"(?<![A-Za-z0-9._%+@/-])@[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*(?![A-Za-z0-9_@])" + _TAIL)
_PICTO = "\u231a\u231b\u2328\u23cf\u23e9-\u23f3\u23f8-\u23fa\u2600-\u2775\u2794-\u27bf\u2b05-\u2b07\u2b1b\u2b1c\u2b50\u2b55\U0001f000-\U0001faff"
_EMOJI = re.compile(
    "(?:[0-9#*]\ufe0f?\u20e3|[\u00a9\u00ae\u203c\u2049\u2122\u2139\u2190-\u21ff\u24c2\u25a0-\u25ff\u2934\u2935\u3030\u303d\u3297\u3299]\ufe0f|["
    + _PICTO + "])[" + _PICTO + "\ufe0e\ufe0f\u200d\u20e3\U000e0020-\U000e007f]*"
)


def _compose(text: str) -> str:
    """Harf + ayrı işaret biçimindeki yazımları tek harfe çevirir (NFC)."""
    text = unicodedata.normalize("NFC", text)
    # "İ".lower() birçok dilde "i" + U+0307 üretir; NFC bunu birleştirmez.
    return text.replace("i\u0307", "i").replace("ı\u0307", "i")


def clean_text(text: str, *, urls: bool = False, mentions: bool = False, emojis: bool = False,
               single_line: bool = False) -> str:
    """Metni düzene sokar. ``"  Ankara’ya   gittik “dün” " -> "Ankara'ya gittik \\"dün\\""``

    Her zaman: harfler tek Unicode biçimine getirilir (NFC), kesme işaretleri ``'`` ve tırnaklar ``"``
    olur, görünmeyen karakterler silinir, fazla boşluklar teke iner. Satırlar ve paragraflar korunur.

    - ``urls``: ``http(s)://`` ve ``www.`` ile başlayan adresleri siler (``site.com'dan`` gibi ekiyle birlikte).
    - ``mentions``: ``@kullanıcı`` adlarını siler; e-posta adreslerine dokunmaz.
    - ``emojis``: emojileri siler.
    - ``single_line``: satır sonlarını boşluğa çevirir.
    """
    text = _compose(_CONTROL.sub("", _INVISIBLE.sub("", text)))
    text = _JOINER.sub("", text)
    text = _QUOTE.sub('"', _APOSTROPHE.sub("'", text))
    text = _ACCENT_APOSTROPHE.sub("'", text)
    text = _SPACE_RUN.sub(" ", _LINE_BREAK.sub("\n", text))
    if urls:
        text = _URL.sub(" ", text)
    if mentions:
        text = _MENTION.sub(" ", text)
    if emojis:
        text = _EMOJI.sub(" ", text)
    if single_line:
        return " ".join(p for p in re.split("[ \n]+", text) if p)
    lines = [" ".join(p for p in line.split(" ") if p) for line in text.split("\n")]
    return _BLANK_LINES.sub("\n\n", "\n".join(lines)).strip("\n")
