"""turkce-kit komut satırı aracı.

    turkce-kit process girdi.csv -o cikti.csv -c yorum --op lemma --op segment
    turkce-kit ops
    turkce-kit lemma "Kitaplarımızı okuyamadık"
"""

import argparse
import sys
import time
from typing import List, Optional

from . import __version__, _morph
from .dataset import ALIASES, OPS, _fmt, process_file

EPILOG = """Her --op, kendinden önce yazılan -c sütun(lar)ına uygulanır:
  -c yorum --op lemma --op segment -c ad --op suffix:dative
  -> yorum_lemma, yorum_segment, ad_suffix_dative sütunları eklenir

örnekler:
  turkce-kit process yorumlar.csv -o cikti.csv -c yorum --op lemma
  turkce-kit process veri.jsonl.gz -o cikti.jsonl.gz -c metin --op segment --workers 8
  turkce-kit process musteriler.csv -o cikti.csv -c ad --op suffix:dative -c tc --op tckn
  turkce-kit lemma "Kitaplarımızı okuyamadık"
  turkce-kit process yorumlar.csv -o temiz.csv -c yorum --op deascii --op mask
"""


class _Ordered(argparse.Action):
    """-c ve --op'u yazıldıkları sırayla tek listede tutar."""

    def __call__(self, parser, namespace, values, option_string=None):
        steps = getattr(namespace, "steps", None) or []
        steps.append((self.dest, values))
        namespace.steps = steps


def _pairs(steps):
    pairs, cols, ops = [], [], []
    for kind, value in steps:
        if kind == "column":
            if ops:
                pairs += [(c, o) for c in cols for o in ops]
                cols, ops = [], []
            cols.append(value)
        else:
            if not cols:
                raise ValueError(f"--op {value} için önce sütun verin: -c SÜTUN --op {value}")
            ops.append(value)
    if cols and not ops:
        raise ValueError(f"Şu sütun(lar) için işlem verilmedi: {', '.join(cols)}. Örnek: -c {cols[0]} --op lemma")
    pairs += [(c, o) for c in cols for o in ops]
    return pairs


def _cmd_process(a: argparse.Namespace) -> int:
    t = time.time()
    stats = process_file(
        a.input, a.output, pairs=_pairs(a.steps or []), in_place=a.in_place, input_format=a.format, output_format=a.format,
        encoding=a.encoding, delimiter=a.delimiter, bom=a.bom, workers=a.workers, chunk_size=a.chunk_size,
        limit=a.limit, quiet=a.quiet,
    )
    if not a.quiet:
        secs = f"{time.time() - t:.1f}".replace(".", ",")
        msg = f"✓ {_fmt(stats['rows'])} satır, {secs} sn"
        if stats["errors"]:
            msg += f" — {_fmt(stats['errors'])} hücre işlenemedi ve boş bırakıldı"
        sys.stderr.write(msg + (f" → {a.output}" if a.output != "-" else "") + "\n")
    return 0


def _cmd_ops(a: argparse.Namespace) -> int:
    print("İşlemler (--op):")
    for name, (desc, _) in OPS.items():
        print(f"  {name:14} {desc}")
    print("\nTürkçe adlar: " + ", ".join(f"{k}={v}" for k, v in ALIASES.items()))
    print("Ek adları (suffix:...): " + ", ".join(_morph.SUFFIXES))
    return 0


def _cmd_text(fn):
    def run(a: argparse.Namespace) -> int:
        text = " ".join(a.text) if a.text else sys.stdin.read()
        for line in text.splitlines() or [""]:
            print(fn(line))
        return 0

    return run


def _cmd_suffix(a: argparse.Namespace) -> int:
    print(_morph.add_suffix(a.word, *a.suffixes))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="turkce-kit", description="Türkçe metin araçları — büyük veri dosyaları için.",
                                epilog=EPILOG, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=f"turkce-kit {__version__}")
    sub = p.add_subparsers(dest="command", metavar="KOMUT")

    pr = sub.add_parser("process", aliases=["isle", "işle"], help="CSV/TSV/JSONL/Parquet dosyasındaki sütunları işler",
                        epilog=EPILOG, formatter_class=argparse.RawDescriptionHelpFormatter)
    pr.add_argument("input", help="girdi dosyası (- = stdin); .gz sıkıştırma desteklenir")
    pr.add_argument("-o", "--output", required=True, help="çıktı dosyası (- = stdout)")
    pr.add_argument("-c", "--column", action=_Ordered, required=True, help="işlenecek sütun başlığı (birden çok verilebilir)")
    pr.add_argument("--op", action=_Ordered, required=True, help="işlem; kendinden önceki sütunlara uygulanır (liste: turkce-kit ops)")
    pr.add_argument("--in-place", action="store_true", help="yeni sütun eklemek yerine sütunun kendisini değiştir")
    pr.add_argument("--format", choices=["csv", "tsv", "jsonl", "parquet"], help="biçim (varsayılan: uzantıdan)")
    pr.add_argument("--encoding", help="girdi kodlaması (varsayılan: UTF-8, olmazsa Windows-1254)")
    pr.add_argument("--delimiter", help="CSV ayracı (varsayılan: otomatik)")
    pr.add_argument("--bom", action="store_true", help="çıktıya UTF-8 BOM ekle (Excel'de Türkçe karakterler için)")
    pr.add_argument("--workers", type=int, default=1, help="paralel işçi sayısı (varsayılan: 1)")
    pr.add_argument("--chunk-size", type=int, default=2000, help=argparse.SUPPRESS)
    pr.add_argument("--limit", type=int, help="yalnızca ilk N satırı işle (deneme için)")
    pr.add_argument("-q", "--quiet", action="store_true", help="ilerleme bilgisi yazma")
    pr.set_defaults(fn=_cmd_process)

    sub.add_parser("ops", aliases=["islemler", "işlemler"], help="kullanılabilir işlemleri listeler").set_defaults(fn=_cmd_ops)
    from . import _pii, _syllable

    for name, fn, desc in (("lemma", _morph.lemmatize_text, "metni köklerine indirir"),
                           ("segment", _morph.segment_text, "metni kök ve eklerine ayırır"),
                           ("deascii", _morph.deasciify, "Türkçe karakterleri düzeltir: cok guzel -> çok güzel"),
                           ("mask", _pii.mask_pii, "kişisel verileri maskeler (TCKN, IBAN, telefon...)"),
                           ("syllables", _syllable.hyphenate, "metni hecelerine ayırır")):
        sp = sub.add_parser(name, help=desc)
        sp.add_argument("text", nargs="*", help="metin (verilmezse stdin)")
        sp.set_defaults(fn=_cmd_text(fn))
    sf = sub.add_parser("suffix", help="kelimeye ek ekler: turkce-kit suffix Ankara dative")
    sf.add_argument("word")
    sf.add_argument("suffixes", nargs="+")
    sf.set_defaults(fn=_cmd_suffix)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    a = parser.parse_args(argv)
    if not getattr(a, "fn", None):
        parser.print_help()
        return 1
    try:
        return a.fn(a)
    except (ValueError, ImportError, FileNotFoundError) as e:
        sys.stderr.write(f"hata: {e}\n")
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
