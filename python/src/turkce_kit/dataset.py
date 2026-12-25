"""Büyük veri dosyalarında (CSV, TSV, JSONL, Parquet) sütun bazlı toplu işleme.

Dosya satır satır okunur, bellekte tutulmaz; milyonlarca satırlık dosyalar işlenebilir.

    from turkce_kit.dataset import dedupe_file, process_file, profile_file
    process_file("yorumlar.csv", "yorumlar_islenmis.csv", columns=["yorum"], ops=["lemma", "segment"])

    dedupe_file("yorumlar.csv", "tekrarsiz.csv", columns=["yorum"])      # tekrarları atar
    profile_file("yorumlar.csv")                                          # veri özeti

Her işlem için yeni bir sütun eklenir (``yorum_lemma``, ``yorum_segment``); ``in_place=True``
ile sütunun kendisi değiştirilir. Aynı işlemler komut satırından da kullanılabilir:

    turkce-kit process yorumlar.csv -o cikti.csv -c yorum --op lemma --op segment

pandas / Hugging Face datasets ile kullanmak için ``get_op`` bir fonksiyon döndürür:

    df["yorum_kok"] = df["yorum"].map(get_op("lemma"))
"""

import contextlib
import csv
import gzip
import hashlib
import io
import json
import os
import re
import sys
import time
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

from . import (
    _case, _clean, _dates, _dedupe, _morph, _numbers, _parse_numbers, _pii, _sentences, _syllable, _text, _validators,
    _words,
)
from ._chars import WS

__all__ = [
    "OPS", "ALIASES", "get_op", "op_names", "process_file", "process_rows", "dedupe_file", "profile_file", "detect_format",
]

# ---------------------------------------------------------------------------
# İşlemler
# ---------------------------------------------------------------------------

Op = Callable[[str], Any]


def _bool_op(fn: Callable[[str], bool]) -> Op:
    return lambda v: fn(v)


def _suffix_op(arg: Optional[str]) -> Op:
    if not arg:
        raise ValueError("suffix işlemi ek adı ister, ör. suffix:dative veya suffix:plural+locative")
    names = [p for p in arg.replace(",", "+").split("+") if p]
    _morph.add_suffix("ev", *names)  # geçersiz ek adını baştan yakala
    return lambda v: _morph.add_suffix(v.strip(), *names) if v.strip() else ""


def _mask_op(arg: Optional[str]) -> Op:
    types = [t for t in (arg or "").replace(",", "+").split("+") if t] or None
    _pii.mask_pii("", types)  # geçersiz tür adını baştan yakala
    return lambda v: _pii.mask_pii(v, types)


def _number_words(v: str) -> str:
    s = v.strip().replace(" ", "")
    if not re.fullmatch(r"[+-]?([0-9]+|[0-9]{1,3}(\.[0-9]{3})+)", s):
        raise ValueError("Geçersiz tam sayı")
    return _numbers.number_to_words(int(s.replace(".", "")))


_CLEAN_OPTIONS = {
    "url": "urls", "urls": "urls", "link": "urls", "mention": "mentions", "mentions": "mentions", "kullanici": "mentions",
    "emoji": "emojis", "emojis": "emojis", "teksatir": "single_line", "line": "single_line",
}


def _clean_op(arg: Optional[str]) -> Op:
    chosen = {}
    for part in (arg or "").replace(",", "+").split("+"):
        key = _text.to_ascii(_case.lower(part.strip())).replace("-", "").replace("_", "")
        if not key:
            continue
        if key in ("hepsi", "all"):
            chosen.update(urls=True, mentions=True, emojis=True, single_line=True)
        elif key in _CLEAN_OPTIONS:
            chosen[_CLEAN_OPTIONS[key]] = True
        else:
            raise ValueError(f"Bilinmeyen temizleme seçeneği: {part!r}. Desteklenenler: url, kullanici, emoji, teksatir, hepsi")
    return lambda v: _clean.clean_text(v, **chosen)


def _date_op(arg: Optional[str]) -> Op:
    style = _dates._style(arg or "iso")  # geçersiz biçimi baştan yakala
    return lambda v: _dates.format_date(v, style)


def _to_number_op(arg: Optional[str]) -> Op:
    code = _parse_numbers._code(arg or "TRY")
    return lambda v: _parse_numbers.to_number_text(v, code)


# ad -> (açıklama, fabrika(arg) -> fonksiyon)
OPS: Dict[str, Tuple[str, Callable[[Optional[str]], Op]]] = {
    "lemma": ("Her kelimeyi köküne indirir: 'Kitaplarımızı okuduk' -> 'kitap oku'", lambda a: _morph.lemmatize_text),
    "segment": ("Kelimeleri kök ve eklerine ayırır: 'evlerimizde' -> 'ev+ler+imiz+de' (ayraç: segment:|)",
                lambda a: (lambda v: _morph.segment_text(v, a or "+"))),
    "suffix": ("Ek ekler: suffix:dative -> 'Ankara' -> 'Ankara'ya' (birden çok: suffix:plural+locative)", _suffix_op),
    "deascii": ("Türkçe karakterleri düzeltir: 'cok guzel' -> 'çok güzel'", lambda a: _morph.deasciify),
    "mask": ("Kişisel verileri maskeler: TCKN, IBAN, telefon, e-posta, kart, plaka (mask:tckn+phone ile seçilir)",
             lambda a: _mask_op(a)),
    "syllables": ("Heceler: 'kitaplarımız' -> 'ki-tap-la-rı-mız' (ayraç: syllables:·)",
                  lambda a: (lambda v: _syllable.hyphenate(v, a or "-"))),
    "lower": ("Türkçe küçük harf: 'IŞIK' -> 'ışık'", lambda a: _case.lower),
    "upper": ("Türkçe büyük harf: 'istanbul' -> 'İSTANBUL'", lambda a: _case.upper),
    "title": ("Kelime başlarını büyütür: 'ali veli' -> 'Ali Veli'", lambda a: _case.title),
    "ascii": ("Türkçe harfleri ASCII'ye çevirir: 'Çağrı' -> 'Cagri'", lambda a: _text.to_ascii),
    "slug": ("URL dostu ad: 'Kâğıt Fiyatları' -> 'kagit-fiyatlari'", lambda a: (lambda v: _text.slugify(v, a or "-"))),
    "number_words": ("Tam sayıyı yazıya çevirir: '1234' -> 'bin iki yüz otuz dört'", lambda a: _number_words),
    "amount_words": ("Tutarı yazıya çevirir: '123,45' -> 'yüz yirmi üç lira kırk beş kuruş' (amount_words:USD)",
                     lambda a: (lambda v: _numbers.amount_to_words(v, a or "TRY"))),
    "tckn": ("T.C. Kimlik No geçerli mi (true/false)", lambda a: _bool_op(_validators.is_valid_tckn)),
    "vkn": ("Vergi Kimlik No geçerli mi (true/false)", lambda a: _bool_op(_validators.is_valid_vkn)),
    "iban": ("IBAN'ı biçimlendirir, geçersizse boş", lambda a: _validators.format_iban),
    "phone": ("Telefonu +90... biçimine getirir, geçersizse boş", lambda a: _validators.normalize_phone),
    "plate": ("Plakayı '34 ABC 123' biçimine getirir, geçersizse boş", lambda a: _validators.normalize_plate),
    "sentences": ("Cümlelere böler, her cümle ayrı satırda (ayraç: 'sentences:|')",
                  lambda a: (lambda v: (a or "\n").join(_sentences.split_sentences(v)))),
    "clean": ("Metni düzene sokar: harf biçimi, kesme işareti, tırnak, boşluk (silmek için clean:url+kullanici+emoji,"
              " tek satır için clean:teksatir)", _clean_op),
    "to_number": ("Yazıyı sayıya çevirir: 'bin iki yüz' -> '1200', 'yüz lira elli kuruş' -> '100.50' (to_number:USD)",
                  _to_number_op),
    "date": ("Tarihi YYYY-AA-GG yapar: '25 Aralık 2026' -> '2026-12-25', tarih değilse boş (date:uzun, date:kisa, date:tam)",
             _date_op),
    "words": ("Kelimelere böler, noktalamayı atar (ayraç: 'words:|')", lambda a: (lambda v: (a or " ").join(_words.words(v)))),
    "stopwords": ("Gereksiz kelimeleri atar: 'Bu kitap çok güzel' -> 'kitap güzel'", lambda a: _words.remove_stopwords),
}

ALIASES = {
    "turkce": "deascii", "türkçe": "deascii", "duzelt": "deascii", "düzelt": "deascii", "maskele": "mask",
    "kvkk": "mask", "hece": "syllables", "heceler": "syllables",
    "kok": "lemma", "kök": "lemma", "ekler": "segment", "ek": "suffix", "kucuk": "lower", "küçük": "lower",
    "buyuk": "upper", "büyük": "upper", "baslik": "title", "başlık": "title", "yaziya": "number_words",
    "yazıya": "number_words", "tutar": "amount_words", "telefon": "phone", "plaka": "plate",
    "tc": "tckn", "kimlik": "tckn", "vergi": "vkn", "sayi": "number_words", "sayı": "number_words",
    "ingilizce": "ascii", "link": "slug",
    "cumle": "sentences", "cümle": "sentences", "cumleler": "sentences", "cümleler": "sentences", "temizle": "clean",
    "sayiya": "to_number", "sayıya": "to_number", "tarih": "date", "kelime": "words", "kelimeler": "words",
    "gereksiz": "stopwords",
}
# Türkçe karakter yazmadan da: duzelt, kok, kucuk... (ve büyük harfle: KÖK)
_ALIASES_ASCII = {_text.to_ascii(k): v for k, v in ALIASES.items()}


def op_names() -> List[str]:
    return list(OPS)


def _split_spec(spec: str) -> Tuple[str, Optional[str]]:
    name, _, arg = spec.partition(":")
    key = name.strip().lower()
    name = ALIASES.get(key) or _ALIASES_ASCII.get(_text.to_ascii(key)) or key
    if name not in OPS:
        raise ValueError(f"Bilinmeyen işlem: {spec!r}. Kullanılabilir işlemler: {', '.join(OPS)}")
    return name, (arg if arg else None)


def get_op(spec: str) -> Op:
    """İşlem adından (ör. ``"lemma"``, ``"suffix:dative"``) bir fonksiyon döndürür."""
    name, arg = _split_spec(spec)
    return OPS[name][1](arg)


def _column_name(column: str, spec: str) -> str:
    name, arg = _split_spec(spec)
    if arg and name in ("suffix", "amount_words", "mask", "to_number", "date"):
        return f"{column}_{name}_{arg.replace('+', '_').replace(',', '_')}"
    return f"{column}_{name}"


# ---------------------------------------------------------------------------
# Biçimler
# ---------------------------------------------------------------------------

_FORMATS = {".csv": "csv", ".tsv": "tsv", ".jsonl": "jsonl", ".ndjson": "jsonl", ".parquet": "parquet"}


def detect_format(path: str) -> str:
    p = path.lower()
    if p.endswith(".gz"):
        p = p[:-3]
    for ext, fmt in _FORMATS.items():
        if p.endswith(ext):
            return fmt
    raise ValueError(f"Dosya biçimi anlaşılamadı: {path!r}. format='csv' | 'tsv' | 'jsonl' | 'parquet' verin.")


def _open_binary(path: str, mode: str):
    if path == "-":
        return sys.stdin.buffer if "r" in mode else sys.stdout.buffer
    if path.lower().endswith(".gz"):
        return gzip.open(path, mode + "b")
    return open(path, mode + "b")


def _open_text_in(path: str, encoding: Optional[str]) -> io.TextIOBase:
    raw = _open_binary(path, "r")
    buffered = raw if isinstance(raw, io.BufferedReader) else io.BufferedReader(raw)  # type: ignore[arg-type]
    if encoding is None:
        head = buffered.peek(1 << 16)[: 1 << 16]
        encoding = "utf-8-sig"
        try:
            # Yarım kalmış son karakteri yok say
            head.decode("utf-8")
        except UnicodeDecodeError as e:
            if e.start < len(head) - 4:
                encoding = "cp1254"  # Türkçe Windows / eski Excel
    return io.TextIOWrapper(buffered, encoding=encoding, newline="")


def _sniff_delimiter(first_line: str) -> str:
    best, best_count = ",", 0
    for d in (",", ";", "\t", "|"):
        c = first_line.count(d)
        if c > best_count:
            best, best_count = d, c
    return best


# ---------------------------------------------------------------------------
# İşleme
# ---------------------------------------------------------------------------


class _Plan:
    """(sütun, işlem) çiftleri. columns x ops çapraz çarpımı ya da doğrudan pairs verilir."""

    def __init__(self, columns: Optional[Sequence[str]], ops: Optional[Sequence[str]], in_place: bool,
                 pairs: Optional[Sequence[Tuple[str, str]]] = None):
        if pairs is None:
            if not columns:
                raise ValueError("En az bir sütun seçin (columns=[...] / -c SÜTUN).")
            if not ops:
                raise ValueError("En az bir işlem seçin (ops=[...] / --op İŞLEM).")
            pairs = [(c, o) for c in columns for o in ops]
        if not pairs:
            raise ValueError("En az bir sütun ve işlem seçin.")
        cols = [c for c, _ in pairs]
        if in_place and len(cols) != len(set(cols)):
            raise ValueError("in_place ile her sütuna tek işlem uygulanabilir.")
        self.ops = [o for _, o in pairs]
        self.columns = list(dict.fromkeys(cols))
        self.in_place = in_place
        self.fns = [get_op(o) for o in self.ops]
        self.targets = [(col, i, col if in_place else _column_name(col, op)) for i, (col, op) in enumerate(pairs)]


def _to_text(value: Any) -> str:
    """JSON/Parquet değerinin metni; ondalık sayılar JavaScript'teki gibi yazılır (1.0 -> "1")."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        if value.is_integer() and abs(value) < 1e21:
            return str(int(value))
        return re.sub(r"e([+-])0+", r"e\1", repr(value))
    return value if isinstance(value, str) else str(value)


def _apply(fn: Op, value: Any, errors: List[int]) -> Any:
    if value is None or isinstance(value, (list, dict)):
        return None
    value = _to_text(value)
    if not value.strip():
        return ""
    try:
        return fn(value)
    except (ValueError, TypeError, OverflowError):
        errors[0] += 1
        return None


def _csv_cell(v: Any) -> str:
    if v is None:
        return ""
    if v is True:
        return "true"
    if v is False:
        return "false"
    return str(v)


def _process_csv_chunk(args):
    rows, idx_targets, ops, in_place, width = args
    fns = [get_op(o) for o in ops]
    errors = [0]
    out = []
    for row in rows:
        new = list(row)
        if not in_place and len(new) < width:
            new += [""] * (width - len(new))  # eksik hücreli satırda sonuç yanlış sütuna kaymasın
        extra = []
        for col_idx, op_i, _ in idx_targets:
            value = row[col_idx] if col_idx < len(row) else ""
            res = _apply(fns[op_i], value, errors)
            if in_place:
                # İşlenemeyen hücre (ör. geçersiz tutar) yerinde değiştirmede silinmez, olduğu gibi kalır.
                if col_idx < len(new) and res is not None:
                    new[col_idx] = _csv_cell(res)
            else:
                extra.append(_csv_cell(res))
        out.append(new + extra)
    return out, errors[0]


def _dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def _members(text: str) -> List[Tuple[str, str, str]]:
    """Üst düzey JSON nesnesini (ham anahtar, anahtar, ham değer) üçlülerine böler.

    Değerlerin metni olduğu gibi korunur; böylece büyük sayılar ve 1.0 gibi biçimler bozulmaz.
    Girdinin geçerli JSON olduğu önceden doğrulanmış olmalıdır.
    """
    out = []
    n = len(text)
    i = text.index("{") + 1

    def ws(j: int) -> int:
        while j < n and text[j] in " \t\r\n":
            j += 1
        return j

    def string_end(j: int) -> int:  # j: açılış tırnağı
        j += 1
        while text[j] != '"':
            j += 2 if text[j] == "\\" else 1
        return j + 1

    while True:
        i = ws(i)
        if text[i] == "}":
            return out
        k_end = string_end(i)
        key_raw = text[i:k_end]
        i = ws(ws(k_end) + 1)  # ':' atla
        start = i
        depth = 0
        while True:
            c = text[i]
            if c == '"':
                i = string_end(i)
                continue
            if c in "{[":
                depth += 1
            elif c in "}]":
                if depth == 0:
                    break
                depth -= 1
            elif c == "," and depth == 0:
                break
            i += 1
        out.append((key_raw, json.loads(key_raw), text[start:i].rstrip(" \t\r\n")))
        if text[i] == ",":
            i += 1


def _rebuild(text: str, results: List[Tuple[str, Any]]) -> str:
    """Nesnenin yalnızca değişen alanlarını değiştirir, yenileri sona ekler."""
    new = dict(results)
    members = [(kr, k, _dumps(new[k]) if k in new else vr) for kr, k, vr in _members(text)]
    present = {k for _, k, _ in members}
    for t, v in results:
        if t not in present:
            members.append((_dumps(t), t, _dumps(v)))
            present.add(t)
    return "{" + ",".join(kr + ":" + vr for kr, _, vr in members) + "}"


def _process_jsonl_chunk(args):
    lines, targets, ops, in_place = args
    fns = [get_op(o) for o in ops]
    errors = [0]
    out = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        obj = _parse_line(stripped)
        results = []
        for col, op_i, target in targets:
            res = _apply(fns[op_i], obj.get(col), errors)
            if in_place and res is None:
                continue  # olmayan, boş ya da işlenemeyen alan olduğu gibi kalır
            results.append((target, res))
        if in_place and not results:
            out.append(stripped)
            continue
        if not in_place and stripped.endswith("}") and not any(t in obj for t, _ in results):
            # Orijinal satırı bozmadan yeni alanları sona ekle (sayı biçimleri vb. korunur)
            body = stripped[:-1].rstrip()
            sep = "" if body.endswith("{") else ","
            out.append(body + sep + ",".join(_dumps(t) + ":" + _dumps(v) for t, v in results) + "}")
        else:
            out.append(_rebuild(stripped, results))
    return out, errors[0]


def _chunks(it: Iterable[Any], size: int) -> Iterator[List[Any]]:
    buf: List[Any] = []
    for x in it:
        buf.append(x)
        if len(buf) >= size:
            yield buf
            buf = []
    if buf:
        yield buf


def _run(tasks: Iterator[Any], fn, workers: int):
    if workers <= 1:
        for t in tasks:
            yield fn(t)
        return
    import multiprocessing as mp

    ctx = mp.get_context("spawn" if sys.platform == "win32" else "fork")
    with ctx.Pool(workers) as pool:
        yield from pool.imap(fn, tasks, chunksize=1)


class _Progress:
    def __init__(self, quiet: bool):
        self.quiet = quiet
        self.start = time.time()
        self.last = 0.0
        self.rows = 0

    def add(self, n: int) -> None:
        self.rows += n
        now = time.time()
        if self.quiet or now - self.last < 1.0 or now - self.start < 1.0:
            return
        self.last = now
        rate = self.rows / max(now - self.start, 1e-9)
        sys.stderr.write(f"\r  {_fmt(self.rows)} satır işlendi ({_fmt(rate)} satır/sn)")
        sys.stderr.flush()

    def done(self) -> None:
        if not self.quiet and self.last:
            sys.stderr.write("\r" + " " * 60 + "\r")
            sys.stderr.flush()


def _fmt(n: float) -> str:
    """1234567 -> '1.234.567' (Türkçe binlik ayracı)."""
    return f"{n:,.0f}".replace(",", ".")


def _resolve_formats(input_path: str, output_path: str, input_format: Optional[str],
                     output_format: Optional[str]) -> Tuple[str, str]:
    if input_path != "-" and output_path != "-" and os.path.exists(output_path) and os.path.samefile(input_path, output_path):
        raise ValueError("Çıktı dosyası girdi dosyasıyla aynı olamaz (girdi silinirdi). Başka bir -o adı verin.")
    in_fmt = input_format or (detect_format(input_path) if input_path != "-" else "csv")
    out_fmt = output_format or (detect_format(output_path) if output_path != "-" else in_fmt)
    if in_fmt != out_fmt and not (in_fmt in ("csv", "tsv") and out_fmt in ("csv", "tsv")):
        raise ValueError("Girdi ve çıktı aynı türde olmalı (CSV/TSV, JSONL veya Parquet).")
    return in_fmt, out_fmt


@contextlib.contextmanager
def _atomic(output_path: str) -> Iterator[str]:
    """Önce geçici dosyaya yazdırır, bitince adını değiştirir: hata olursa yarım dosya kalmaz,
    aynı adlı eski bir çıktı da bozulmaz."""
    if output_path == "-":
        yield "-"
        return
    head, base = os.path.split(output_path)
    work = os.path.join(head, f".{base}.{os.getpid()}.yarim" + (base[base.index("."):] if "." in base else ""))
    try:
        yield work
    except BaseException:
        if os.path.exists(work):
            os.remove(work)
        raise
    os.replace(work, output_path)


def process_file(
    input_path: str,
    output_path: str,
    columns: Optional[Sequence[str]] = None,
    ops: Optional[Sequence[str]] = None,
    *,
    pairs: Optional[Sequence[Tuple[str, str]]] = None,
    in_place: bool = False,
    input_format: Optional[str] = None,
    output_format: Optional[str] = None,
    encoding: Optional[str] = None,
    delimiter: Optional[str] = None,
    bom: bool = False,
    workers: int = 1,
    chunk_size: int = 2000,
    limit: Optional[int] = None,
    quiet: bool = True,
) -> Dict[str, int]:
    """Bir dosyadaki sütunlara işlemleri uygular ve sonucu yeni dosyaya yazar.

    - ``columns``: sütun başlıkları (CSV/TSV) veya alan adları (JSONL/Parquet).
    - ``ops``: işlem adları, ör. ``["lemma", "segment", "suffix:dative"]``. ``op_names()`` ile listelenir.
      Her işlem her sütuna uygulanır. Sütuna özel işlemler için ``pairs=[("yorum", "lemma"), ("ad", "suffix:dative")]``.
    - Biçim dosya uzantısından anlaşılır (``.csv``, ``.tsv``, ``.jsonl``, ``.parquet``, ``.gz`` sıkıştırma dahil).
    - CSV'de kodlama (UTF-8 / Windows-1254) ve ayraç (``,`` ``;`` sekme ``|``) otomatik bulunur.
    - ``workers > 1`` ile birden çok işlemci çekirdeği kullanılır.

    Döndürür: ``{"rows": işlenen satır, "errors": işlenemeyen hücre sayısı}``.
    İşlenemeyen hücreler (ör. geçersiz tutar) boş bırakılır; ``in_place=True`` ile olduğu gibi kalır.
    """
    plan = _Plan(columns, ops, in_place, pairs)
    in_fmt, out_fmt = _resolve_formats(input_path, output_path, input_format, output_format)
    progress = _Progress(quiet)
    with _atomic(output_path) as work:
        if in_fmt == "parquet":
            stats = _process_parquet(input_path, work, plan, chunk_size, limit, progress)
        elif in_fmt == "jsonl":
            stats = _process_jsonl(input_path, work, plan, encoding, workers, chunk_size, limit, progress)
        else:
            stats = _process_csv(input_path, work, plan, in_fmt, out_fmt, encoding, delimiter, bom, workers,
                                 chunk_size, limit, progress)
    progress.done()
    return stats


def _limited(it: Iterable[Any], limit: Optional[int]) -> Iterator[Any]:
    for i, x in enumerate(it):
        if limit is not None and i >= limit:
            return
        yield x


# Çok uzun hücreler (ör. tek hücrede bir kitap bölümü) için Python'un 128 KB sınırı kaldırılır.
csv.field_size_limit(min(sys.maxsize, 2**31 - 1))


def _open_csv(input_path: str, in_fmt: str, encoding: Optional[str], delimiter: Optional[str],
              columns: Sequence[str]):
    """(kaynak, satır okuyucu, başlık, ayraç); sütunların başlıkta olduğunu denetler."""
    src = _open_text_in(input_path, encoding)
    try:
        first = src.readline()
        if delimiter is None:
            delimiter = "\t" if in_fmt == "tsv" else _sniff_delimiter(first)
        reader = csv.reader(_prepend(first, src), delimiter=delimiter)
        header = next(reader, [])
        if not header:
            raise ValueError("Dosya boş.")
        if header[0].startswith("\ufeff"):
            header[0] = header[0][1:]
        _check_columns(columns, header)
    except BaseException:
        src.close()
        raise
    return src, reader, header, delimiter


def _check_columns(columns: Sequence[str], names: Sequence[str]) -> None:
    missing = [c for c in columns if c not in names]
    if missing:
        raise ValueError(f"Sütun bulunamadı: {', '.join(missing)}. Dosyadaki sütunlar: {', '.join(names)}")


def _process_csv(input_path, output_path, plan, in_fmt, out_fmt, encoding, delimiter, bom, workers, chunk_size,
                 limit, progress):
    src, reader, header, delimiter = _open_csv(input_path, in_fmt, encoding, delimiter, plan.columns)
    out_delim = "\t" if out_fmt == "tsv" else (delimiter if in_fmt == "csv" else ",")
    idx_targets = [(header.index(col), i, target) for col, i, target in plan.targets]
    out_header = list(header) + ([] if plan.in_place else [t for _, _, t in plan.targets])

    raw_out = _open_binary(output_path, "w")
    out = io.TextIOWrapper(raw_out, encoding="utf-8-sig" if bom else "utf-8", newline="")
    writer = csv.writer(out, delimiter=out_delim, lineterminator="\n")
    writer.writerow(out_header)
    tasks = ((chunk, idx_targets, plan.ops, plan.in_place, len(header)) for chunk in _chunks(_limited(reader, limit), chunk_size))
    rows = errors = 0
    try:
        for out_rows, errs in _run(tasks, _process_csv_chunk, workers):
            writer.writerows(out_rows)
            rows += len(out_rows)
            errors += errs
            progress.add(len(out_rows))
    finally:
        out.flush()
        if output_path != "-":
            out.close()
        else:
            out.detach()
        src.close()
    return {"rows": rows, "errors": errors}


def _prepend(first: str, rest: Iterable[str]) -> Iterator[str]:
    yield first
    yield from rest


def _process_jsonl(input_path, output_path, plan, encoding, workers, chunk_size, limit, progress):
    src = _open_text_in(input_path, encoding)
    raw_out = _open_binary(output_path, "w")
    out = io.TextIOWrapper(raw_out, encoding="utf-8", newline="")
    tasks = ((chunk, plan.targets, plan.ops, plan.in_place) for chunk in _chunks(_limited((ln for ln in src if ln.strip()), limit), chunk_size))
    rows = errors = 0
    try:
        for lines, errs in _run(tasks, _process_jsonl_chunk, workers):
            for line in lines:
                out.write(line + "\n")
            rows += len(lines)
            errors += errs
            progress.add(len(lines))
    finally:
        out.flush()
        if output_path != "-":
            out.close()
        else:
            out.detach()
        src.close()
    return {"rows": rows, "errors": errors}


def _pyarrow():
    try:
        import pyarrow as pa  # type: ignore[import-not-found]
        import pyarrow.parquet as pq  # type: ignore[import-not-found]
    except ImportError:
        raise ImportError("Parquet için pyarrow gerekli: pip install pyarrow") from None
    return pa, pq


def _process_parquet(input_path, output_path, plan, chunk_size, limit, progress):
    pa, pq = _pyarrow()
    pf = pq.ParquetFile(input_path)
    _check_columns(plan.columns, pf.schema_arrow.names)
    writer = None
    rows = 0
    err = [0]

    def tables():
        left = limit
        for batch in pf.iter_batches(batch_size=chunk_size):
            if left is not None:
                batch = batch.slice(0, left)
                left -= batch.num_rows
            if batch.num_rows:
                yield pa.Table.from_batches([batch])
            if left == 0:
                break
        if writer is None:
            yield pf.schema_arrow.empty_table()  # boş dosyada da başlığı doğru bir çıktı oluşsun

    try:
        for table in tables():
            for col, op_i, target in plan.targets:
                if plan.in_place and pa.types.is_nested(table.schema.field(col).type):
                    continue  # liste/nesne sütunları işlenmez, olduğu gibi kalır
                values = table.column(col).to_pylist()
                res = [_apply(plan.fns[op_i], v, err) for v in values]
                if plan.in_place:
                    res = [v if r is None else r for r, v in zip(res, values)]
                # Tür işlemden belirlenir: ilk parçada bütün hücreler boşsa bile sonraki parçalarla aynı şema olur.
                is_bool = _split_spec(plan.ops[op_i])[0] in ("tckn", "vkn") and not plan.in_place
                arr = pa.array(res if is_bool else [None if r is None else _to_text(r) for r in res],
                               type=pa.bool_() if is_bool else pa.string())
                if plan.in_place:
                    table = table.set_column(table.schema.get_field_index(col), col, arr)
                else:
                    table = table.append_column(target, arr)
            if writer is None:
                writer = pq.ParquetWriter(output_path, table.schema)
            writer.write_table(table)
            rows += table.num_rows
            progress.add(table.num_rows)
    finally:
        if writer is not None:
            writer.close()
    return {"rows": rows, "errors": err[0]}


def process_rows(rows: Iterable[Dict[str, Any]], columns: Optional[Sequence[str]] = None,
                 ops: Optional[Sequence[str]] = None, *, pairs: Optional[Sequence[Tuple[str, str]]] = None,
                 in_place: bool = False) -> Iterator[Dict[str, Any]]:
    """Sözlük satırları üzerinde akışlı işleme (kendi okuma/yazma kodunuz için).

    ``for row in process_rows(csv.DictReader(f), ["yorum"], ["lemma"]): ...``
    """
    plan = _Plan(columns, ops, in_place, pairs)
    err = [0]
    for row in rows:
        new = dict(row)
        for col, op_i, target in plan.targets:
            res = _apply(plan.fns[op_i], row.get(col), err)
            if not (plan.in_place and res is None):
                new[target] = res
        yield new



# ---------------------------------------------------------------------------
# Tekrarları ayıklama
# ---------------------------------------------------------------------------

DUPLICATE_COLUMN = "duplicate_of"


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    return _dumps(value) if isinstance(value, (list, dict)) else _to_text(value)


class _Seen:
    """Görülen anahtarların özeti -> ilk geçtiği satır. Metinler değil 12 baytlık özetleri tutulur."""

    def __init__(self, exact: bool):
        self.exact = exact
        self.first: Dict[bytes, int] = {}
        self.row = 0

    def check(self, values: Sequence[Any]) -> Optional[int]:
        """Satır daha önce görüldüyse ilk geçtiği satırın numarası (1'den başlar), yoksa None."""
        self.row += 1
        texts = [_cell_text(v) for v in values]
        if not any(t.strip(WS) for t in texts):
            return None  # boş hücreler birbirinin tekrarı sayılmaz
        key = "\x1f".join(t if self.exact else _dedupe.dedupe_key(t) for t in texts)
        digest = hashlib.blake2b(key.encode("utf-8", "surrogatepass"), digest_size=12).digest()
        first = self.first.setdefault(digest, self.row)
        return None if first == self.row else first


def dedupe_file(
    input_path: str,
    output_path: str,
    columns: Sequence[str],
    *,
    exact: bool = False,
    mark: bool = False,
    input_format: Optional[str] = None,
    output_format: Optional[str] = None,
    encoding: Optional[str] = None,
    delimiter: Optional[str] = None,
    bom: bool = False,
    quiet: bool = True,
) -> Dict[str, int]:
    """Seçilen sütun(lar)ı tekrar eden satırları atar; ilk geçen satır kalır.

    - Büyük/küçük harf, eksik Türkçe karakter, noktalama ve boşluk farkları yok sayılır ("Cok guzel" = "Çok güzel!");
      ``exact=True`` yalnızca harfi harfine aynı olanları tekrar sayar.
    - ``mark=True`` satırları atmaz; ``duplicate_of`` sütununa ilk geçtiği satırın numarasını yazar.
    - Seçilen hücreleri boş olan satırlar tekrar sayılmaz.

    Döndürür: ``{"rows": okunan satır, "duplicates": tekrar eden satır}``.
    """
    if isinstance(columns, str) or not columns:
        raise ValueError("En az bir sütun seçin (columns=[...] / -c SÜTUN).")
    in_fmt, out_fmt = _resolve_formats(input_path, output_path, input_format, output_format)
    seen = _Seen(exact)
    progress = _Progress(quiet)
    duplicates = 0
    with _atomic(output_path) as work:
        if in_fmt == "parquet":
            duplicates = _dedupe_parquet(input_path, work, columns, seen, mark, progress)
        elif in_fmt == "jsonl":
            src = _open_text_in(input_path, encoding)
            with contextlib.closing(src), _text_out(work, False) as out:
                for line in src:
                    line = line.strip()
                    if not line:
                        continue
                    obj = _parse_line(line)
                    first = seen.check([obj.get(c) for c in columns])
                    duplicates += first is not None
                    progress.add(1)
                    if mark:
                        out.write(_rebuild(line, [(DUPLICATE_COLUMN, first)]) + "\n")
                    elif first is None:
                        out.write(line + "\n")
        else:
            src, reader, header, delimiter = _open_csv(input_path, in_fmt, encoding, delimiter, columns)
            with contextlib.closing(src):
                if mark and DUPLICATE_COLUMN in header:
                    raise ValueError(f"Dosyada zaten {DUPLICATE_COLUMN!r} sütunu var.")
                idx = [header.index(c) for c in columns]
                with _text_out(work, bom) as out:
                    out_delim = "\t" if out_fmt == "tsv" else (delimiter if in_fmt == "csv" else ",")
                    writer = csv.writer(out, delimiter=out_delim, lineterminator="\n")
                    writer.writerow(header + ([DUPLICATE_COLUMN] if mark else []))
                    for row in reader:
                        first = seen.check([row[i] if i < len(row) else "" for i in idx])
                        duplicates += first is not None
                        progress.add(1)
                        if mark:
                            pad = [""] * (len(header) - len(row))
                            writer.writerow(row + pad + ["" if first is None else str(first)])
                        elif first is None:
                            writer.writerow(row)
    progress.done()
    return {"rows": seen.row, "duplicates": duplicates}


@contextlib.contextmanager
def _text_out(path: str, bom: bool) -> Iterator[io.TextIOWrapper]:
    out = io.TextIOWrapper(_open_binary(path, "w"), encoding="utf-8-sig" if bom else "utf-8", newline="")
    try:
        yield out
    finally:
        out.flush()
        if path == "-":
            out.detach()
        else:
            out.close()


def _parse_line(line: str) -> Dict[str, Any]:
    try:
        obj = json.loads(line)
    except ValueError:
        raise ValueError(f"Geçersiz JSON satırı: {line[:60]!r}") from None
    if not isinstance(obj, dict):
        raise ValueError("JSONL satırları nesne ({...}) olmalı")
    return obj


def _dedupe_parquet(input_path, work, columns, seen, mark, progress) -> int:
    pa, pq = _pyarrow()
    pf = pq.ParquetFile(input_path)
    _check_columns(columns, pf.schema_arrow.names)
    if mark and DUPLICATE_COLUMN in pf.schema_arrow.names:
        raise ValueError(f"Dosyada zaten {DUPLICATE_COLUMN!r} sütunu var.")
    schema = pf.schema_arrow.append(pa.field(DUPLICATE_COLUMN, pa.int64())) if mark else pf.schema_arrow
    duplicates = 0
    with pq.ParquetWriter(work, schema) as writer:
        for batch in pf.iter_batches(batch_size=10000):
            table = pa.Table.from_batches([batch], schema=pf.schema_arrow)
            cols = [table.column(c).to_pylist() for c in columns]
            firsts = [seen.check(values) for values in zip(*cols)]
            duplicates += sum(f is not None for f in firsts)
            if mark:
                table = table.append_column(schema.field(DUPLICATE_COLUMN), pa.array(firsts, type=pa.int64()))
            else:
                table = table.filter(pa.array([f is None for f in firsts], type=pa.bool_()))
            writer.write_table(table)
            progress.add(len(firsts))
    return duplicates


# ---------------------------------------------------------------------------
# Veri özeti
# ---------------------------------------------------------------------------

_TURKISH = re.compile("[çğıöşüÇĞİÖŞÜ]")
_WORD_SPLIT = re.compile("[^" + WS + "]+")


def _tenths(a: int, b: int) -> Any:
    """a / b, bir ondalığa yarım yukarı yuvarlanmış (kayan nokta hatası olmadan)."""
    t = (a * 20 + b) // (2 * b) if b else 0
    return t // 10 if t % 10 == 0 else t / 10


class _ColumnStats:
    def __init__(self) -> None:
        self.filled = self.duplicates = self.chars = self.words = self.no_turkish = self.pii_rows = 0
        self.shortest: Optional[int] = None
        self.longest = 0
        self.pii: Dict[str, int] = {}
        self.seen = _Seen(False)

    def add(self, value: Any) -> None:
        text = _cell_text(value)
        if not text.strip(WS):
            return
        self.filled += 1
        n = len(text)
        self.chars += n
        self.words += sum(1 for _ in _WORD_SPLIT.finditer(text))
        self.shortest = n if self.shortest is None else min(self.shortest, n)
        self.longest = max(self.longest, n)
        self.duplicates += self.seen.check([text]) is not None
        if not _TURKISH.search(text) and _morph.deasciify(text) != text:
            self.no_turkish += 1
        kinds = {m.type for m in _pii.find_pii(text)}
        self.pii_rows += bool(kinds)
        for k in kinds:
            self.pii[k] = self.pii.get(k, 0) + 1

    def result(self, name: str, rows: int) -> Dict[str, Any]:
        return {
            "column": name,
            "filled": self.filled,
            "empty": rows - self.filled,
            "duplicates": self.duplicates,
            "min_length": self.shortest or 0,
            "avg_length": _tenths(self.chars, self.filled),
            "max_length": self.longest,
            "avg_words": _tenths(self.words, self.filled),
            "missing_turkish": self.no_turkish,
            "pii_rows": self.pii_rows,
            "pii": {k: self.pii[k] for k in _pii.PII_TYPES if k in self.pii},
        }


def profile_file(
    input_path: str,
    columns: Optional[Sequence[str]] = None,
    *,
    input_format: Optional[str] = None,
    encoding: Optional[str] = None,
    delimiter: Optional[str] = None,
    limit: Optional[int] = None,
    quiet: bool = True,
) -> Dict[str, Any]:
    """Dosyanın sütunlarını özetler; hiçbir şey yazmaz.

    Her sütun için: dolu/boş hücre, tekrar (``dedupe_file`` ile atılacak satır), karakter uzunluğu,
    ortalama kelime, Türkçe karakteri eksik yazılmış görünen ve kişisel veri içeren hücre sayısı.

    ``profile_file("yorumlar.csv")["columns"][0]["missing_turkish"]``
    """
    if isinstance(columns, str):
        columns = [columns]
    fmt = input_format or (detect_format(input_path) if input_path != "-" else "csv")
    progress = _Progress(quiet)
    stats: Dict[str, _ColumnStats] = {c: _ColumnStats() for c in columns or []}
    rows = 0
    if fmt == "parquet":
        _, pq = _pyarrow()
        pf = pq.ParquetFile(input_path)
        names = list(columns or pf.schema_arrow.names)
        _check_columns(names, pf.schema_arrow.names)
        stats = {c: _ColumnStats() for c in names}
        for batch in pf.iter_batches(batch_size=10000, columns=names):
            if limit is not None:
                batch = batch.slice(0, limit - rows)
            if not batch.num_rows:
                break
            for c in names:
                for value in batch.column(batch.schema.get_field_index(c)).to_pylist():
                    stats[c].add(value)
            rows += batch.num_rows
            progress.add(batch.num_rows)
    elif fmt == "jsonl":
        with contextlib.closing(_open_text_in(input_path, encoding)) as src:
            for line in src:
                line = line.strip()
                if not line:
                    continue
                if limit is not None and rows >= limit:
                    break
                obj = _parse_line(line)
                for key in stats if columns else obj:
                    if key not in stats:
                        stats[key] = _ColumnStats()
                    stats[key].add(obj.get(key))
                rows += 1
                progress.add(1)
    else:
        src, reader, header, _ = _open_csv(input_path, fmt, encoding, delimiter, columns or [])
        with contextlib.closing(src):
            idx = [header.index(c) for c in columns] if columns else range(len(header))
            cells = [(i, _ColumnStats()) for i in idx]
            for row in _limited(reader, limit):
                for i, st in cells:
                    if i < len(row):
                        st.add(row[i])
                rows += 1
                progress.add(1)
        progress.done()
        return {"rows": rows, "columns": [st.result(header[i], rows) for i, st in cells]}
    progress.done()
    return {"rows": rows, "columns": [st.result(c, rows) for c, st in stats.items()]}
