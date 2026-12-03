"""Python'a özgü testler: girdi türleri ve bağımsız bir kütüphaneyle çapraz kontrol."""

import random
from decimal import Decimal

import pytest

import turkce_kit as tk


def test_number_inputs():
    assert tk.is_valid_tckn(10000000146)
    assert tk.is_valid_vkn(1234567890)
    assert tk.amount_to_words(Decimal("123.45")) == "yüz yirmi üç lira kırk beş kuruş"
    assert tk.amount_to_words(123.45) == "yüz yirmi üç lira kırk beş kuruş"
    assert tk.amount_to_words(1000) == "bin lira"


def test_type_errors():
    with pytest.raises(TypeError):
        tk.number_to_words(1.5)
    with pytest.raises(TypeError):
        tk.number_to_words(True)
    assert tk.is_valid_tckn(None) is False
    assert tk.normalize_plate(None) is None


def test_sort_key_with_sorted():
    words = ["şeker", "su", "çay", "cam"]
    assert sorted(words, key=tk.sort_key) == ["cam", "çay", "su", "şeker"]
    assert tk.compare("ı", "i") == -1
    assert tk.sort(["a", "b"], reverse=True) == ["b", "a"]


def test_cross_check_with_stdnum():
    stdnum = pytest.importorskip("stdnum.tr")
    from stdnum.tr import tckimlik, vkn

    rng = random.Random(42)
    for _ in range(20000):
        s = str(rng.randrange(10**10, 10**11))
        assert tk.is_valid_tckn(s) == tckimlik.is_valid(s), s
        v = str(rng.randrange(0, 10**10)).zfill(10)
        assert tk.is_valid_vkn(v) == vkn.is_valid(v), v


def test_analyze_details():
    a = tk.analyze("evlerimizde")[0]
    assert (a.lemma, a.pos, a.morphemes, a.segments) == ("ev", "N", ("pl", "p1pl", "loc"), ("ev", "ler", "imiz", "de"))
    assert tk.analyze("qqqq") == []


def test_python_m_turkce_kit():
    import subprocess
    import sys

    out = subprocess.run([sys.executable, "-m", "turkce_kit", "deascii", "cok guzel"],
                         capture_output=True, text=True, check=True).stdout
    assert out.strip() == "çok güzel"
