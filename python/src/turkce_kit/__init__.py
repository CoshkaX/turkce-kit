"""turkce-kit: Türkçe metin araçları ve Türkiye'ye özgü doğrulayıcılar.

Python ve TypeScript sürümleri aynı API'yi sunar ve aynı test
vektörlerinden geçer.
"""

from ._case import equals_ignore_case, lower, title, upper
from ._morph import (
    SUFFIXES,
    Analysis,
    add_suffix,
    analyze,
    deasciify,
    deasciify_word,
    lemma,
    lemmatize_text,
    segment,
    segment_text,
    tokenize,
)
from ._numbers import CURRENCIES, amount_to_words, number_to_words
from ._pii import PII_TYPES, PiiMatch, find_pii, mask_pii
from ._syllable import hyphenate, syllables
from ._sort import compare, sort, sort_key
from ._text import slugify, to_ascii
from ._validators import (
    format_iban,
    is_valid_iban,
    is_valid_phone,
    is_valid_plate,
    is_valid_tckn,
    is_valid_vkn,
    normalize_phone,
    normalize_plate,
)

__version__ = "0.2.0"

__all__ = [
    "lower",
    "upper",
    "title",
    "equals_ignore_case",
    "sort_key",
    "compare",
    "sort",
    "to_ascii",
    "slugify",
    "number_to_words",
    "amount_to_words",
    "CURRENCIES",
    "is_valid_tckn",
    "is_valid_vkn",
    "is_valid_iban",
    "format_iban",
    "normalize_plate",
    "is_valid_plate",
    "normalize_phone",
    "is_valid_phone",
    "lemma",
    "lemmatize_text",
    "analyze",
    "Analysis",
    "segment",
    "segment_text",
    "tokenize",
    "add_suffix",
    "SUFFIXES",
    "deasciify",
    "deasciify_word",
    "find_pii",
    "mask_pii",
    "PiiMatch",
    "PII_TYPES",
    "syllables",
    "hyphenate",
]
