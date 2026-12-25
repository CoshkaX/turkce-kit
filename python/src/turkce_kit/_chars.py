"""Yeni metin modüllerinin ortak karakter sınıfları.

Python ile JavaScript'in "boşluk" tanımları birbirinden farklıdır (ör. U+0085, U+FEFF); iki sürümün
aynı sonucu vermesi için sınıflar burada açıkça yazılır. js/src/chars.ts ile aynıdır.
"""

NEWLINES = "\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029"
SPACES = " \t\x1f\xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u202f\u205f\u3000"
WS = NEWLINES + SPACES
APOSTROPHES = "'’‘ʼ"


def is_lower(ch: str) -> bool:
    return ch != ch.upper() and ch == ch.lower()


def is_upper(ch: str) -> bool:
    return ch != ch.lower() and ch == ch.upper()
