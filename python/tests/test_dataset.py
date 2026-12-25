"""Dataset katmanı ve komut satırı testleri. spec/fixtures içindeki beklenen çıktılar TypeScript
sürümünde de aynen kullanılır."""

import gzip
import csv
import io
import json
import os
from pathlib import Path

import pytest

import turkce_kit as tk
from turkce_kit import cli
from turkce_kit.dataset import get_op, op_names, process_file, process_rows

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "spec" / "fixtures"
CASES = json.loads((FIXTURES / "cases.json").read_text("utf-8"))


@pytest.mark.parametrize("case", CASES, ids=[c["output"] for c in CASES])
def test_cli_fixtures(case, tmp_path, monkeypatch):
    monkeypatch.chdir(FIXTURES)
    out = tmp_path / case["output"]
    assert cli.main(["process", case["input"], "-o", str(out), "-q", *case["args"]]) == 0
    assert out.read_bytes() == (FIXTURES / case["output"]).read_bytes()


@pytest.mark.parametrize("name", ["lexicon.tsv", "forms.txt"])
def test_data_copies_are_in_sync(name):
    packaged = ROOT / "python" / "src" / "turkce_kit" / "data" / name
    assert packaged.read_bytes() == (ROOT / "spec" / name).read_bytes()


def test_process_file_api_and_gzip(tmp_path):
    src = tmp_path / "girdi.csv.gz"
    import gzip

    with gzip.open(src, "wt", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ad", "yorum"])
        w.writerow(["Ankara", "Kitaplarımızı okuduk"])
    out = tmp_path / "cikti.csv"
    stats = process_file(str(src), str(out), pairs=[("yorum", "lemma"), ("ad", "suffix:dative")])
    assert stats == {"rows": 1, "errors": 0}
    rows = list(csv.reader(io.StringIO(out.read_text("utf-8"))))
    assert rows == [["ad", "yorum", "yorum_lemma", "ad_suffix_dative"], ["Ankara", "Kitaplarımızı okuduk", "kitap oku", "Ankara'ya"]]


def test_cross_product_and_workers(tmp_path):
    src = tmp_path / "g.csv"
    src.write_text("a,b\n" + "".join(f"evlerimizde {i},kitapları\n" for i in range(50)), "utf-8")
    one, two = tmp_path / "1.csv", tmp_path / "2.csv"
    process_file(str(src), str(one), columns=["a", "b"], ops=["lemma", "upper"])
    process_file(str(src), str(two), columns=["a", "b"], ops=["lemma", "upper"], workers=2, chunk_size=7)
    assert one.read_bytes() == two.read_bytes()
    assert one.read_text("utf-8").splitlines()[0] == "a,b,a_lemma,a_upper,b_lemma,b_upper"


def test_errors_are_counted_and_left_empty(tmp_path):
    src = tmp_path / "g.csv"
    src.write_text("t\n\"12,50\"\nabc\n\n", "utf-8")
    out = tmp_path / "o.csv"
    stats = process_file(str(src), str(out), ["t"], ["amount_words"])
    assert stats["errors"] == 1
    assert out.read_text("utf-8").splitlines()[1:3] == ['"12,50",on iki lira elli kuruş', "abc,"]


def test_missing_column_and_unknown_op(tmp_path):
    src = tmp_path / "g.csv"
    src.write_text("a,b\n1,2\n", "utf-8")
    with pytest.raises(ValueError, match="Sütun bulunamadı: c"):
        process_file(str(src), str(tmp_path / "o.csv"), ["c"], ["lemma"])
    with pytest.raises(ValueError, match="Bilinmeyen işlem"):
        process_file(str(src), str(tmp_path / "o.csv"), ["a"], ["yokboyle"])
    with pytest.raises(ValueError):
        get_op("suffix:yokboyle")


def test_process_rows_and_ops():
    rows = list(process_rows([{"m": "Gidiyorlardı"}], ["m"], ["lemma", "kök"]))
    assert rows == [{"m": "Gidiyorlardı", "m_lemma": "git"}]
    assert "lemma" in op_names()
    assert get_op("tckn")("10000000146") is True


def test_cli_pairs_validation(capsys):
    assert cli.main(["process", "x.csv", "-o", "y.csv", "--op", "lemma", "-c", "a"]) == 2
    assert "önce sütun verin" in capsys.readouterr().err


def test_cli_text_commands(capsys):
    cli.main(["lemma", "Kitaplarımızı", "okuyamadık"])
    cli.main(["suffix", "THY", "yönelme"])
    assert capsys.readouterr().out == "kitap oku\nTHY'ye\n"


@pytest.mark.skipif(os.environ.get("TURKCE_KIT_NO_PARQUET") == "1", reason="parquet kapalı")
def test_parquet_roundtrip(tmp_path):
    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")
    src = tmp_path / "g.parquet"
    pq.write_table(pa.table({"id": [1, 2], "metin": ["Evlerimizdekiler", None]}), src)
    out = tmp_path / "o.parquet"
    process_file(str(src), str(out), ["metin"], ["lemma", "segment"])
    t = pq.read_table(out).to_pydict()
    assert t["metin_lemma"] == ["ev", None]
    assert t["metin_segment"] == ["Ev+ler+imiz+de+ki+ler", None]


_CLI_CASES = json.loads((ROOT / "spec" / "cli_cases.json").read_text("utf-8"))


@pytest.mark.parametrize("case", _CLI_CASES, ids=[" ".join(c["args"])[:40] or "(boş)" for c in _CLI_CASES])
def test_cli_cases(case, capsys, monkeypatch):
    import io

    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(case.get("stdin", "").encode("utf-8")), encoding="utf-8"))
    code = cli.main(case["args"])
    assert (capsys.readouterr().out, code) == (case["stdout"], case["code"])


def test_default_output():
    assert cli.default_output("yorumlar.csv") == "yorumlar_islenmis.csv"
    assert cli.default_output("veri.jsonl.gz") == "veri_islenmis.jsonl.gz"
    assert cli.default_output("klasor/veri") == "klasor/veri_islenmis"
    assert cli.default_output("-") == "-"


def test_cli_default_output_file(tmp_path):
    src = tmp_path / "yorumlar.csv"
    src.write_text("yorum\ncok guzel\n", "utf-8")
    assert cli.main(["isle", str(src), "-c", "yorum", "--op", "duzelt,hece", "-q"]) == 0
    assert (tmp_path / "yorumlar_islenmis.csv").read_text("utf-8") == \
        "yorum,yorum_deascii,yorum_syllables\ncok guzel,çok güzel,cok gu-zel\n"


def test_in_place_keeps_unprocessable_cells(tmp_path):
    src = tmp_path / "t.csv"
    src.write_text("tutar\n100 TL\nbozuk\n", "utf-8")
    out = tmp_path / "o.csv"
    assert cli.main(["isle", str(src), "-o", str(out), "-c", "tutar", "--op", "tutar", "--in-place", "-q"]) == 0
    assert out.read_text("utf-8") == "tutar\nyüz lira\nbozuk\n"


def test_jsonl_in_place_does_not_add_missing_keys(tmp_path):
    src = tmp_path / "t.jsonl"
    src.write_text('{"a":"cok guzel"}\n{"b":1}\n{"a":["x"]}\n{"a":null}\n', "utf-8")
    out = tmp_path / "o.jsonl"
    assert cli.main(["isle", str(src), "-o", str(out), "-c", "a", "--op", "duzelt", "--in-place", "-q"]) == 0
    assert out.read_text("utf-8") == '{"a":"çok güzel"}\n{"b":1}\n{"a":["x"]}\n{"a":null}\n'


def test_same_file_and_no_partial_output(tmp_path):
    src = tmp_path / "t.csv"
    src.write_text("a\nx\n", "utf-8")
    assert cli.main(["isle", str(src), "-o", str(src), "-c", "a", "--op", "kok", "-q"]) == 2
    assert src.read_text("utf-8") == "a\nx\n"
    bad = tmp_path / "b.jsonl"
    bad.write_text('{"a":"x"}\n{bozuk\n', "utf-8")
    assert cli.main(["isle", str(bad), "-o", str(tmp_path / "o.jsonl"), "-c", "a", "--op", "kok", "-q"]) == 2
    assert sorted(p.name for p in tmp_path.iterdir()) == ["b.jsonl", "t.csv"]


def test_very_long_csv_cell(tmp_path):
    src = tmp_path / "t.csv"
    src.write_text("a\n" + "cok " * 60000 + "\n", "utf-8")
    assert cli.main(["isle", str(src), "-o", str(tmp_path / "o.csv"), "-c", "a", "--op", "duzelt", "-q"]) == 0


def test_cli_reads_windows_1254_file(tmp_path, capsys):
    f = tmp_path / "t.txt"
    f.write_bytes("cok güzel".encode("cp1254"))
    assert cli.main(["duzelt", "-d", str(f)]) == 0
    assert capsys.readouterr().out == "çok güzel\n"


def test_dedupe_and_profile_api(tmp_path):
    from turkce_kit.dataset import dedupe_file, profile_file

    src = tmp_path / "a.csv"
    src.write_text("id,m\n1,Cok guzel\n2,Çok güzel!\n3,\n4,\n", "utf-8")
    out = tmp_path / "o.csv.gz"
    assert dedupe_file(str(src), str(out), ["m"]) == {"rows": 4, "duplicates": 1}
    assert gzip.decompress(out.read_bytes()).decode() == "id,m\n1,Cok guzel\n3,\n4,\n"
    with pytest.raises(ValueError, match="aynı olamaz"):
        dedupe_file(str(src), str(src), ["m"])
    with pytest.raises(ValueError, match="Sütun bulunamadı"):
        dedupe_file(str(src), str(tmp_path / "x.csv"), ["yok"])
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.csv", "o.csv.gz"]
    assert profile_file(str(src), ["m"])["columns"][0]["duplicates"] == 1
    assert profile_file(str(src))["rows"] == 4


def test_parquet_null_chunks_and_empty(tmp_path):
    pa = pytest.importorskip("pyarrow")
    import pyarrow.parquet as pq

    from turkce_kit.dataset import dedupe_file, process_file, profile_file

    src, out = str(tmp_path / "a.parquet"), str(tmp_path / "o.parquet")
    table = pa.table({"m": [None] * 5 + ["Cok guzel", "Çok güzel"], "n": list(range(7)), "l": [[1]] * 7})
    pq.write_table(table, src)
    process_file(src, out, ["m", "n"], ["lemma"], chunk_size=2)  # ilk parçalar tamamen boş
    assert pq.read_table(out)["m_lemma"].to_pylist()[-1] == "çok güzel"
    process_file(src, out, ["n", "l"], ["date"], in_place=True, chunk_size=2)
    assert pq.read_table(out)["l"].to_pylist() == [[1]] * 7
    assert dedupe_file(src, out, ["m"], mark=True) == {"rows": 7, "duplicates": 1}
    assert pq.read_table(out)["duplicate_of"].to_pylist() == [None] * 6 + [6]
    assert profile_file(src, ["m"])["columns"][0]["empty"] == 5
    pq.write_table(table.slice(0, 0), src)
    assert process_file(src, out, ["m"], ["lemma"])["rows"] == 0
    assert pq.read_table(out).column_names == ["m", "n", "l", "m_lemma"]


def test_in_place_message(tmp_path, capsys):
    src = tmp_path / "a.csv"
    src.write_text("t\nabc\n", "utf-8")
    cli.main(["isle", str(src), "-c", "t", "--op", "tutar", "--in-place"])
    assert "olduğu gibi bırakıldı" in capsys.readouterr().err
