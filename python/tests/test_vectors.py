"""Ortak test vektörleri (spec/vectors.json). TypeScript sürümü de aynılarını kullanır."""

import json
from pathlib import Path

import pytest

import turkce_kit as tk

VECTORS = json.loads((Path(__file__).resolve().parents[2] / "spec" / "vectors.json").read_text("utf-8"))


def cases(name):
    return pytest.mark.parametrize("case", VECTORS[name], ids=[repr(c)[:60] for c in VECTORS[name]])


@cases("lower")
def test_lower(case):
    assert tk.lower(case[0]) == case[1]


@cases("upper")
def test_upper(case):
    assert tk.upper(case[0]) == case[1]


@cases("title")
def test_title(case):
    assert tk.title(case[0]) == case[1]


@cases("equals_ignore_case")
def test_equals_ignore_case(case):
    assert tk.equals_ignore_case(case[0], case[1]) is case[2]


@cases("sort")
def test_sort(case):
    assert tk.sort(case[0]) == case[1]


@cases("slugify")
def test_slugify(case):
    assert tk.slugify(case[0], case[1]) == case[2]


@cases("to_ascii")
def test_to_ascii(case):
    assert tk.to_ascii(case[0]) == case[1]


@cases("number_to_words")
def test_number_to_words(case):
    assert tk.number_to_words(int(case[0])) == case[1]


@cases("number_to_words_errors")
def test_number_to_words_errors(case):
    with pytest.raises(ValueError):
        tk.number_to_words(int(case))


@cases("amount_to_words")
def test_amount_to_words(case):
    assert tk.amount_to_words(case[0], case[1]) == case[2]


@cases("amount_to_words_errors")
def test_amount_to_words_errors(case):
    with pytest.raises(ValueError):
        tk.amount_to_words(case[0], case[1])


@cases("is_valid_tckn")
def test_is_valid_tckn(case):
    assert tk.is_valid_tckn(case[0]) is case[1]


@cases("is_valid_vkn")
def test_is_valid_vkn(case):
    assert tk.is_valid_vkn(case[0]) is case[1]


@cases("is_valid_iban")
def test_is_valid_iban(case):
    assert tk.is_valid_iban(case[0]) is case[1]


@cases("format_iban")
def test_format_iban(case):
    assert tk.format_iban(case[0]) == case[1]


@cases("normalize_plate")
def test_normalize_plate(case):
    assert tk.normalize_plate(case[0]) == case[1]
    assert tk.is_valid_plate(case[0]) is (case[1] is not None)


@cases("normalize_phone")
def test_normalize_phone(case):
    assert tk.normalize_phone(case[0]) == case[1]
    assert tk.is_valid_phone(case[0]) is (case[1] is not None)


@cases("lemma")
def test_lemma(case):
    assert tk.lemma(case[0]) == case[1]


@cases("segment")
def test_segment(case):
    assert tk.segment(case[0]) == case[1]


@cases("add_suffix")
def test_add_suffix(case):
    assert tk.add_suffix(case[0], *case[1]) == case[2]


@cases("add_suffix_errors")
def test_add_suffix_errors(case):
    with pytest.raises(ValueError):
        tk.add_suffix(case[0], *case[1])


@cases("lemmatize_text")
def test_lemmatize_text(case):
    assert tk.lemmatize_text(case[0]) == case[1]


@cases("segment_text")
def test_segment_text(case):
    assert tk.segment_text(case[0]) == case[1]


@cases("tokenize")
def test_tokenize(case):
    assert [list(t) for t in tk.tokenize(case[0])] == case[1]


@cases("deasciify")
def test_deasciify(case):
    assert tk.deasciify(case[0]) == case[1]


@cases("mask_pii")
def test_mask_pii(case):
    text, types, mask, expected = case
    assert tk.mask_pii(text, types, mask) == expected


@cases("find_pii")
def test_find_pii(case):
    assert [list(m) for m in tk.find_pii(case[0])] == case[1]


@cases("mask_pii_errors")
def test_mask_pii_errors(case):
    with pytest.raises(ValueError):
        tk.mask_pii(case[0], case[1])


@cases("syllables")
def test_syllables(case):
    assert tk.syllables(case[0]) == case[1]


@cases("hyphenate")
def test_hyphenate(case):
    assert tk.hyphenate(case[0], case[1]) == case[2]


@cases("split_sentences")
def test_split_sentences(case):
    assert tk.split_sentences(case[0]) == case[1]


@cases("clean_text")
def test_clean_text(case):
    assert tk.clean_text(case[0], **{name: True for name in case[1]}) == case[2]


@cases("words_to_number")
def test_words_to_number(case):
    assert tk.words_to_number(case[0]) == int(case[1])


@cases("words_to_number_errors")
def test_words_to_number_errors(case):
    with pytest.raises(ValueError):
        tk.words_to_number(case)


@cases("words_to_amount")
def test_words_to_amount(case):
    assert str(tk.words_to_amount(case[0], case[1])) == case[2]


@cases("words_to_amount_errors")
def test_words_to_amount_errors(case):
    with pytest.raises(ValueError):
        tk.words_to_amount(case[0], case[1])


@cases("words")
def test_words(case):
    assert tk.words(case[0]) == case[1]


@cases("remove_stopwords")
def test_remove_stopwords(case):
    assert tk.remove_stopwords(case[0], case[1]) == case[2]


@cases("parse_date")
def test_parse_date(case):
    assert tk.parse_date(case[0]) == case[1]


@cases("format_date")
def test_format_date(case):
    assert tk.format_date(case[0], case[1]) == case[2]


@cases("dedupe_key")
def test_dedupe_key(case):
    assert tk.dedupe_key(case[0]) == case[1]


@cases("drop_duplicates")
def test_drop_duplicates(case):
    assert tk.drop_duplicates(case[0], exact=case[1]) == case[2]


def test_number_round_trip():
    for n in [*range(0, 3000), 10**6, 10**9 + 1, 10**21 - 1, -1001, 200_000, 1_001_001]:
        text = tk.number_to_words(n)
        assert tk.words_to_number(text) == tk.words_to_number(text.replace(" ", "")) == n


def test_long_input_is_fast():
    """Boşluksuz çok uzun metin (ör. gömülü base64) işlemi kilitlememeli ya da çökertmemeli."""
    import time

    start = time.time()
    for text in ("kitaplarimizdan" * 4000, "ikibin" * 5000, "abc.Dab" * 10000, "! " * 20000, "TR12" * 10000, "a@b.co " * 5000):
        for fn in (tk.deasciify, tk.lemmatize_text, tk.segment_text, tk.split_sentences, tk.dedupe_key, tk.find_pii, tk.clean_text):
            fn(text)
    assert time.time() - start < 30
