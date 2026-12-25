"""turkce-kit komut satırı aracı.

    turkce-kit duzelt "cok guzel"
    turkce-kit kok "Kitaplarımızı okuyamadık"
    turkce-kit isle yorumlar.csv -c yorum --op kok
    turkce-kit --help

Kısa adı ``turkce``; Windows'ta komut bulunamazsa ``python -m turkce_kit``.
"""

import json
import os
import re
import sys
import time
from typing import List, Optional

from . import __version__, _morph
from .dataset import ALIASES, OPS, _fmt, _split_spec, _tenths, dedupe_file, get_op, process_file, profile_file

HELP = """kullanım: turkce-kit KOMUT [METİN...]

Türkçe metin araçları. Her komutun Türkçe adı da çalışır (parantez içinde);
Türkçe karakter yazmak gerekmez: duzelt = düzelt, kok = kök.

Metin komutları (metin verilmezse satır satır girdi okunur, -d DOSYA ile dosyadan):
  deascii (duzelt)     Türkçe karakterleri düzeltir: cok guzel -> çok güzel
  lemma (kok)          kelimeleri köklerine indirir: kitaplarımızı -> kitap
  segment (ekler)      kelimeleri kök ve eklerine ayırır: ev+ler+imiz+de
  mask (kvkk)          kişisel verileri maskeler: TCKN, IBAN, telefon, e-posta...
  syllables (hece)     hecelere ayırır: ki-tap-lar
  suffix (ek)          kelimeye ek ekler: turkce-kit ek Ankara yonelme -> Ankara'ya
  sentences (cumle)    cümlelere böler (Dr., vb., 3. sınıf gibi yerlerden bölmez)
  clean (temizle)      harf biçimi, tırnak ve boşlukları düzeltir; temizle:url+kullanici+emoji siler
  to_number (sayiya)   yazıyı sayıya çevirir: bin iki yüz -> 1200
  date (tarih)         tarihi çevirir: 25 Aralık 2026 -> 2026-12-25 (tarih:uzun, tarih:kisa)
  words (kelime)       kelimelere böler; stopwords (gereksiz): ve, bir, bu gibi kelimeleri atar
  ...ve diğer bütün işlemler: yaziya, tutar, tc, vergi, iban, telefon, plaka,
     kucuk, buyuk, baslik, ascii, slug (liste: turkce-kit islemler)

Dosya komutları (CSV, TSV, JSONL, Parquet; .gz de olur):
  process (isle) DOSYA -c SÜTUN --op İŞLEM [-o ÇIKTI]
                       çıktı verilmezse DOSYA_islenmis.csv gibi yanına yazılır
  dedupe (tekrar) DOSYA -c SÜTUN [-o ÇIKTI]
                       tekrar eden satırları atar ("Cok guzel" = "Çok güzel!")
  profile (ozet) DOSYA [-c SÜTUN]
                       sütunların özeti: boş, tekrar, uzunluk, eksik Türkçe karakter, kişisel veri
  ops (islemler)       --op ile kullanılabilecek işlemleri listeler

Diğer:
  help (yardim)        bu yardımı gösterir; turkce-kit isle --help: dosya seçenekleri
  --version (surum)    sürümü gösterir

Örnekler:
  turkce-kit duzelt "Cok guzel bir gun gecirdik"
  turkce-kit kok "Kitaplarımızı okuyamadık"
  turkce-kit yaziya 1234
  turkce-kit tc 10000000146
  turkce-kit isle yorumlar.csv -c yorum --op duzelt,kvkk
  turkce-kit isle musteriler.csv -c ad --op ek:yonelme -c tc --op tc
  turkce-kit ozet yorumlar.csv
  turkce-kit tekrar yorumlar.csv -c yorum

Komut bulunamıyorsa (Windows): python -m turkce_kit KOMUT ...
"""

PROCESS_HELP = """kullanım: turkce-kit process DOSYA -c SÜTUN --op İŞLEM [-o ÇIKTI] [seçenekler]
(Türkçe: turkce-kit isle ...)

CSV/TSV/JSONL/Parquet dosyasındaki sütunları satır satır işler; büyük dosyalar belleğe alınmaz.

  DOSYA                 girdi dosyası (- = standart girdi); .gz sıkıştırma desteklenir
  -c, --column SÜTUN    işlenecek sütun başlığı (birden çok verilebilir)
  --op İŞLEM            işlem; kendinden önceki sütunlara uygulanır. Virgülle birden çok:
                        --op duzelt,kvkk (liste: turkce-kit islemler)
  -o, --output ÇIKTI    çıktı dosyası (- = ekrana). Verilmezse: DOSYA_islenmis.uzantı
  --in-place            yeni sütun eklemek yerine sütunun kendisini değiştir
  --format BİÇİM        csv | tsv | jsonl | parquet (varsayılan: uzantıdan)
  --encoding KODLAMA    girdi kodlaması (varsayılan: UTF-8, olmazsa Windows-1254)
  --delimiter AYRAÇ     CSV ayracı (varsayılan: otomatik)
  --bom                 çıktıya UTF-8 BOM ekle (Excel'de Türkçe karakterler için)
  --workers N           paralel işçi sayısı (yalnız Python; varsayılan: 1)
  --limit N             yalnızca ilk N satırı işle (deneme için)
  -q, --quiet           ilerleme bilgisi yazma

Her --op, kendinden önce yazılan -c sütun(lar)ına uygulanır:
  -c yorum --op kok --op ekler -c ad --op ek:yonelme
  -> yorum_lemma, yorum_segment, ad_suffix_yonelme sütunları eklenir

Örnekler:
  turkce-kit isle yorumlar.csv -c yorum --op kok
  turkce-kit isle yorumlar.csv -o temiz.csv -c yorum --op duzelt,kvkk
  turkce-kit isle veri.jsonl.gz -c metin --op ekler --workers 8
"""

DEDUPE_HELP = """kullanım: turkce-kit dedupe DOSYA -c SÜTUN [-o ÇIKTI] [seçenekler]
(Türkçe: turkce-kit tekrar ...)

Seçilen sütun(lar)ı tekrar eden satırları atar; ilk geçen satır kalır. Büyük/küçük harf, eksik
Türkçe karakter, noktalama ve boşluk farkları yok sayılır: "Cok guzel" = "Çok güzel!"
Hücreleri boş olan satırlar tekrar sayılmaz.

  DOSYA                 CSV, TSV, JSONL ya da Parquet dosyası (- = standart girdi); .gz olabilir
  -c, --column SÜTUN    bakılacak sütun; birden çok verilirse hepsi aynı olan satırlar tekrar sayılır
  -o, --output ÇIKTI    çıktı dosyası (- = ekrana). Verilmezse: DOSYA_tekrarsiz.uzantı
  --exact (--tam)       yalnızca harfi harfine aynı olanları tekrar say
  --mark (--isaretle)   satırları atma; duplicate_of sütununa ilk geçtiği satırın numarasını yaz
  --format, --encoding, --delimiter, --bom, -q: turkce-kit isle --help ile aynı

Örnekler:
  turkce-kit tekrar yorumlar.csv -c yorum
  turkce-kit tekrar yorumlar.csv -c yorum --isaretle -o isaretli.csv
"""

PROFILE_HELP = """kullanım: turkce-kit profile DOSYA [-c SÜTUN] [seçenekler]
(Türkçe: turkce-kit ozet ...)

Sütunları özetler; dosyayı değiştirmez. -c verilmezse bütün sütunlara bakılır.

  DOSYA                 CSV, TSV, JSONL ya da Parquet dosyası (- = standart girdi); .gz olabilir
  -c, --column SÜTUN    özetlenecek sütun (birden çok verilebilir)
  --json                sonucu JSON olarak yaz
  --limit N             yalnızca ilk N satıra bak
  --format, --encoding, --delimiter, -q: turkce-kit isle --help ile aynı

Örnekler:
  turkce-kit ozet yorumlar.csv
  turkce-kit ozet yorumlar.csv -c yorum --json
"""

_PROCESS = {"process", "isle", "işle"}
_DEDUPE = {"dedupe", "tekrar", "tekrarlar"}
_PROFILE = {"profile", "ozet", "özet"}
_OPS_CMD = {"ops", "islemler", "işlemler"}
_HELP = {"-h", "--help", "help", "yardim", "yardım"}
_VERSION = {"-v", "--version", "version", "surum", "sürüm"}


class _Error(Exception):
    pass


def default_output(path: str, suffix: str = "_islenmis") -> str:
    """yorumlar.csv -> yorumlar_islenmis.csv; veri.jsonl.gz -> veri_islenmis.jsonl.gz"""
    if path == "-":
        return "-"
    head, name = os.path.split(path)
    gz = name.lower().endswith(".gz")
    base = name[:-3] if gz else name
    stem, dot, ext = base.rpartition(".")
    if not dot or not stem:
        stem, ext = base, ""
    return os.path.join(head, f"{stem}{suffix}" + (f".{ext}" if ext else "") + (name[-3:] if gz else ""))


def _parse_process(args: List[str]):
    o = {"in_place": False, "bom": False, "quiet": False, "workers": 1, "chunk_size": 2000}
    steps: list = []
    inp: Optional[str] = None

    def need(i: int, name: str) -> str:
        if i >= len(args):
            raise _Error(f"{name} bir değer ister")
        return args[i]

    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-o", "--output"):
            i += 1
            o["output"] = need(i, a)
        elif a in ("-c", "--column"):
            i += 1
            steps.append(("column", need(i, a)))
        elif a == "--op":
            i += 1
            steps += [("op", p.strip()) for p in need(i, a).split(",") if p.strip()]
        elif a in ("--format", "--encoding", "--delimiter"):
            i += 1
            o[a[2:]] = need(i, a)
        elif a in ("--workers", "--limit", "--chunk-size"):
            i += 1
            v = need(i, a)
            if not v.isdigit():
                raise _Error(f"{a} bir sayı ister: {v}")
            o[a[2:].replace("-", "_")] = int(v)
        elif a in ("--in-place", "--bom"):
            o[a[2:].replace("-", "_")] = True
        elif a in ("-q", "--quiet"):
            o["quiet"] = True
        elif a.startswith("-") and a != "-":
            raise _Error(f"bilinmeyen seçenek: {a} (seçenekler: turkce-kit isle --help)")
        elif inp is None:
            inp = a
        else:
            raise _Error(f"fazladan argüman: {a}")
        i += 1
    if inp is None:
        raise _Error("girdi dosyası verin. Örnek: turkce-kit isle yorumlar.csv -c yorum --op kok")
    if not any(k == "column" for k, _ in steps):
        raise _Error("-c SÜTUN verin. Örnek: turkce-kit isle yorumlar.csv -c yorum --op kok")
    if not any(k == "op" for k, _ in steps):
        raise _Error("--op İŞLEM verin (liste: turkce-kit islemler)")
    if o.get("format") not in (None, "csv", "tsv", "jsonl", "parquet"):
        raise _Error(f"--format csv, tsv, jsonl ya da parquet olmalı: {o['format']}")
    return inp, steps, o


def _pairs(steps):
    pairs, cols, ops = [], [], []
    for kind, value in steps:
        if kind == "column":
            if ops:
                pairs += [(c, op) for c in cols for op in ops]
                cols, ops = [], []
            cols.append(value)
        else:
            if not cols:
                raise ValueError(f"--op {value} için önce sütun verin: -c SÜTUN --op {value}")
            ops.append(value)
    if cols and not ops:
        raise ValueError(f"Şu sütun(lar) için işlem verilmedi: {', '.join(cols)}. Örnek: -c {cols[0]} --op lemma")
    pairs += [(c, op) for c in cols for op in ops]
    return pairs


def _cmd_process(args: List[str]) -> int:
    if any(a in ("-h", "--help") for a in args):
        sys.stdout.write(PROCESS_HELP)
        return 0
    inp, steps, o = _parse_process(args)
    out = o.get("output") or default_output(inp)
    t = time.time()
    stats = process_file(
        inp, out, pairs=_pairs(steps), in_place=o["in_place"], input_format=o.get("format"),
        output_format=o.get("format"), encoding=o.get("encoding"), delimiter=o.get("delimiter"), bom=o["bom"],
        workers=o["workers"], chunk_size=o["chunk_size"], limit=o.get("limit"), quiet=o["quiet"],
    )
    if not o["quiet"]:
        secs = f"{time.time() - t:.1f}".replace(".", ",")
        msg = f"✓ {_fmt(stats['rows'])} satır, {secs} sn"
        if stats["errors"]:
            msg += f" — {_fmt(stats['errors'])} hücre işlenemedi ve {'olduğu gibi' if o['in_place'] else 'boş'} bırakıldı"
        sys.stderr.write(msg + (f" → {out}" if out != "-" else "") + "\n")
    return 0


def _parse_file_args(args: List[str], values: dict, flags: dict, command: str):
    """dedupe ve profile için: (girdi, sütunlar, seçenekler)."""
    o: dict = {}
    columns: List[str] = []
    inp: Optional[str] = None
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-c", "--column") or a in values:
            i += 1
            if i >= len(args):
                raise _Error(f"{a} bir değer ister")
            if a in values:
                o[values[a]] = args[i]
            else:
                columns.append(args[i])
        elif a in flags:
            o[flags[a]] = True
        elif a.startswith("-") and a != "-":
            raise _Error(f"bilinmeyen seçenek: {a} (seçenekler: turkce-kit {command} --help)")
        elif inp is None:
            inp = a
        else:
            raise _Error(f"fazladan argüman: {a}")
        i += 1
    if inp is None:
        raise _Error(f"girdi dosyası verin. Örnek: turkce-kit {command} yorumlar.csv -c yorum")
    if o.get("format") not in (None, "csv", "tsv", "jsonl", "parquet"):
        raise _Error(f"--format csv, tsv, jsonl ya da parquet olmalı: {o['format']}")
    return inp, columns, o


_FILE_VALUES = {"--format": "format", "--encoding": "encoding", "--delimiter": "delimiter"}
_FILE_FLAGS = {"-q": "quiet", "--quiet": "quiet"}


def _cmd_dedupe(args: List[str]) -> int:
    if any(a in ("-h", "--help") for a in args):
        sys.stdout.write(DEDUPE_HELP)
        return 0
    inp, columns, o = _parse_file_args(
        args, {**_FILE_VALUES, "-o": "output", "--output": "output"},
        {**_FILE_FLAGS, "--exact": "exact", "--tam": "exact", "--mark": "mark", "--isaretle": "mark", "--bom": "bom"},
        "tekrar")
    if not columns:
        raise _Error("-c SÜTUN verin. Örnek: turkce-kit tekrar yorumlar.csv -c yorum")
    mark = o.get("mark", False)
    out = o.get("output") or default_output(inp, "_isaretli" if mark else "_tekrarsiz")
    stats = dedupe_file(
        inp, out, columns, exact=o.get("exact", False), mark=mark, input_format=o.get("format"),
        output_format=o.get("format"), encoding=o.get("encoding"), delimiter=o.get("delimiter"),
        bom=o.get("bom", False), quiet=o.get("quiet", False))
    if not o.get("quiet"):
        did = "işaretlendi" if mark else "atıldı"
        sys.stderr.write(f"✓ {_fmt(stats['rows'])} satırdan {_fmt(stats['duplicates'])} tekrar {did}"
                         + (f" → {out}" if out != "-" else "") + "\n")
    return 0


_PII_NAMES = {"email": "e-posta", "iban": "IBAN", "card": "kart", "tckn": "TCKN", "phone": "telefon", "plate": "plaka",
              "vkn": "VKN"}


def _decimal(x) -> str:
    whole, _, frac = str(x).partition(".")
    return _fmt(int(whole)) + (f",{frac}" if frac else "")


def _cmd_profile(args: List[str]) -> int:
    if any(a in ("-h", "--help") for a in args):
        sys.stdout.write(PROFILE_HELP)
        return 0
    inp, columns, o = _parse_file_args(args, {**_FILE_VALUES, "--limit": "limit"}, {**_FILE_FLAGS, "--json": "json"}, "ozet")
    limit = o.get("limit")
    if limit is not None and not re.fullmatch("[0-9]+", limit):
        raise _Error(f"--limit bir sayı ister: {limit}")
    r = profile_file(inp, columns or None, input_format=o.get("format"), encoding=o.get("encoding"),
                     delimiter=o.get("delimiter"), limit=None if limit is None else int(limit), quiet=o.get("quiet", False))
    if o.get("json"):
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return 0
    print(f"{_fmt(r['rows'])} satır, {len(r['columns'])} sütun")
    for c in r["columns"]:
        n = c["filled"]

        def share(x: int) -> str:
            return f"{_fmt(x)} (%{_decimal(_tenths(x * 100, n))})" if x else "0"

        print(f"\n{c['column']}")
        print(f"  dolu: {_fmt(n)}, boş: {_fmt(c['empty'])}")
        if not n:
            continue
        print(f"  tekrar: {share(c['duplicates'])}")
        print(f"  uzunluk: ortalama {_decimal(c['avg_length'])} karakter (en az {_fmt(c['min_length'])},"
              f" en çok {_fmt(c['max_length'])}), {_decimal(c['avg_words'])} kelime")
        print(f"  Türkçe karakteri eksik: {share(c['missing_turkish'])}")
        kinds = ", ".join(f"{_PII_NAMES[k]} {_fmt(v)}" for k, v in c["pii"].items())
        print(f"  kişisel veri: {share(c['pii_rows'])}" + (f": {kinds}" if kinds else ""))
    return 0


def _cmd_ops() -> int:
    by_op: dict = {}
    for k, v in ALIASES.items():
        by_op.setdefault(v, []).append(k)
    print("İşlemler (komut olarak da kullanılır: turkce-kit İŞLEM METİN):")
    for name, (desc, _) in OPS.items():
        tr = by_op.get(name, [])
        label = name + (f" ({', '.join(tr)})" if tr else "")
        print(f"  {label}\n      {desc}")
    print("\nEk adları (ek:...): " + ", ".join(_morph.SUFFIXES)
          + "\n  Türkçe: çoğul, belirtme, yönelme, bulunma, ayrılma, ilgi, vasıta, eşitlik,"
          + " benim, senin, onun, bizim, sizin, onların")
    return 0


def _cell(v) -> str:
    if v is None:
        return ""
    if v is True:
        return "true"
    if v is False:
        return "false"
    return str(v)


def _read_text(args: List[str]) -> List[str]:
    """Metin argümanları; -d/--dosya DOSYA ile dosyadan; hiçbiri yoksa standart girdiden (satır satır)."""
    files, words = [], []
    i = 0
    while i < len(args):
        if args[i] in ("-d", "--dosya", "--file"):
            if i + 1 >= len(args):
                raise _Error(f"{args[i]} bir dosya adı ister")
            files.append(args[i + 1])
            i += 2
        else:
            words.append(args[i])
            i += 1
    if files:
        lines: List[str] = []
        for f in files:
            with open(f, "rb") as fh:
                lines += _decode(fh.read()).splitlines()
        return lines + ([" ".join(words)] if words else [])
    if words:
        return [" ".join(words)]
    data = sys.stdin.buffer.read() if hasattr(sys.stdin, "buffer") else sys.stdin.read()
    return (_decode(data) if isinstance(data, bytes) else data).splitlines() or [""]


def _decode(data: bytes) -> str:
    """UTF-8 (BOM'lu ya da BOM'suz); olmazsa Windows-1254 (eski Türkçe Windows dosyaları)."""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1254", errors="replace")


def _cmd_op(spec: str, args: List[str]) -> int:
    fn = get_op(spec)
    failed = 0
    for n, line in enumerate(_read_text(args), 1):
        try:
            out = _cell(fn(line))
        except (ValueError, TypeError) as e:
            sys.stderr.write(f"hata (satır {n}): {e}\n")
            out, failed = "", failed + 1
        print(out)
    return 2 if failed else 0


def _run(argv: List[str]) -> int:
    if not argv:
        sys.stdout.write(HELP)
        return 1
    cmd, args = argv[0], argv[1:]
    low = cmd.lower()
    if low in _HELP:
        sys.stdout.write(HELP)
        return 0
    if low in _VERSION:
        print(f"turkce-kit {__version__}")
        return 0
    if low in _PROCESS:
        return _cmd_process(args)
    if low in _DEDUPE:
        return _cmd_dedupe(args)
    if low in _PROFILE:
        return _cmd_profile(args)
    if low in _OPS_CMD:
        return _cmd_ops()
    try:
        name, arg = _split_spec(cmd)
    except ValueError:
        raise _Error(f"bilinmeyen komut: {cmd!r}. Komutlar için: turkce-kit yardim")
    if name == "suffix" and arg is None:
        # turkce-kit ek Ankara yonelme bulunma
        if len(args) < 2:
            raise _Error("kullanım: turkce-kit ek KELİME EK... Örnek: turkce-kit ek Ankara yonelme")
        print(_morph.add_suffix(args[0], *args[1:]))
        return 0
    return _cmd_op(cmd, args)


def main(argv: Optional[List[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:  # Windows konsolunda Türkçe karakterler
            sys.stdout.reconfigure(encoding="utf-8")
            sys.stderr.reconfigure(encoding="utf-8")
        except (OSError, ValueError):
            pass
    try:
        return _run(sys.argv[1:] if argv is None else list(argv))
    except (_Error, ValueError, ImportError, FileNotFoundError) as e:
        sys.stderr.write(f"hata: {e}\n")
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
