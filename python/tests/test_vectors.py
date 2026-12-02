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
