"""Türkçe kurallarına uygun büyük/küçük harf dönüşümleri."""

import re

__all__ = ["lower", "upper", "title", "equals_ignore_case"]

_WORD_START = re.compile(r"(^|[\s\-])(\S)")


def lower(text: str) -> str:
    """Metni Türkçe kurallarıyla küçük harfe çevirir. ``"IŞIK" -> "ışık"``"""
    text = text.replace("İ", "i").replace("İ", "i").replace("I", "ı")
    return text.lower()


def upper(text: str) -> str:
    """Metni Türkçe kurallarıyla büyük harfe çevirir. ``"istanbul" -> "İSTANBUL"``"""
    return text.replace("i", "İ").replace("ı", "I").upper()


def title(text: str) -> str:
    """Her kelimenin ilk harfini büyütür, gerisini küçültür.

    Kesme işaretinden sonra büyütmez: ``"istanbul'da" -> "İstanbul'da"``.
    Kısa çizgiden sonra büyütür: ``"ali-ihsan" -> "Ali-İhsan"``.
    """
    return _WORD_START.sub(lambda m: m.group(1) + upper(m.group(2)), lower(text))


def equals_ignore_case(a: str, b: str) -> bool:
    """İki metni Türkçe kurallarıyla büyük/küçük harf ayırt etmeden karşılaştırır."""
    return lower(a) == lower(b)
