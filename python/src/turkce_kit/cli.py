"""turkce-kit komut satırı aracı.

    turkce-kit duzelt "cok guzel"
    turkce-kit kok "Kitaplarımızı okuyamadık"
    turkce-kit isle yorumlar.csv -c yorum --op kok
    turkce-kit --help

Kısa adı ``turkce``; Windows'ta komut bulunamazsa ``python -m turkce_kit``.
"""

import os
import sys
import time
from typing import List, Optional

from . import __version__, _morph
from .dataset import ALIASES, OPS, _fmt, _split_spec, get_op, process_file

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
  ...ve diğer bütün işlemler: yaziya, tutar, tc, vergi, iban, telefon, plaka,
     kucuk, buyuk, baslik, ascii, slug (liste: turkce-kit islemler)

Dosya komutları (CSV, TSV, JSONL, Parquet; .gz de olur):
  process (isle) DOSYA -c SÜTUN --op İŞLEM [-o ÇIKTI]
                       çıktı verilmezse DOSYA_islenmis.csv gibi yanına yazılır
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

_PROCESS = {"process", "isle", "işle"}
_OPS_CMD = {"ops", "islemler", "işlemler"}
_HELP = {"-h", "--help", "help", "yardim", "yardım"}
_VERSION = {"-v", "--version", "version", "surum", "sürüm"}


class _Error(Exception):
    pass


def default_output(path: str) -> str:
    """yorumlar.csv -> yorumlar_islenmis.csv; veri.jsonl.gz -> veri_islenmis.jsonl.gz"""
    if path == "-":
        return "-"
    head, name = os.path.split(path)
    gz = name.lower().endswith(".gz")
    base = name[:-3] if gz else name
    stem, dot, ext = base.rpartition(".")
    if not dot or not stem:
        stem, ext = base, ""
    return os.path.join(head, f"{stem}_islenmis" + (f".{ext}" if ext else "") + (name[-3:] if gz else ""))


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
            msg += f" — {_fmt(stats['errors'])} hücre işlenemedi ve boş bırakıldı"
        sys.stderr.write(msg + (f" → {out}" if out != "-" else "") + "\n")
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
