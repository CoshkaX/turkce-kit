"""Büyük veri dosyalarında (CSV, TSV, JSONL, Parquet) sütun bazlı toplu işleme.

Dosya satır satır okunur, bellekte tutulmaz; milyonlarca satırlık dosyalar işlenebilir.

    from turkce_kit.dataset import process_file
    process_file("yorumlar.csv", "yorumlar_islenmis.csv", columns=["yorum"], ops=["lemma", "segment"])

Her işlem için yeni bir sütun eklenir (``yorum_lemma``, ``yorum_segment``); ``in_place=True``
ile sütunun kendisi değiştirilir. Aynı işlemler komut satırından da kullanılabilir:

    turkce-kit process yorumlar.csv -o cikti.csv -c yorum --op lemma --op segment

pandas / Hugging Face datasets ile kullanmak için ``get_op`` bir fonksiyon döndürür:

    df["yorum_kok"] = df["yorum"].map(get_op("lemma"))
"""

import csv
import gzip
import io
import json
import os
import re
import sys
import time
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

from . import _case, _morph, _numbers, _pii, _syllable, _text, _validators

__all__ = ["OPS", "ALIASES", "get_op", "op_names", "process_file", "process_rows", "detect_format"]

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
}

ALIASES = {
    "turkce": "deascii", "türkçe": "deascii", "duzelt": "deascii", "düzelt": "deascii", "maskele": "mask",
    "kvkk": "mask", "hece": "syllables", "heceler": "syllables",
    "kok": "lemma", "kök": "lemma", "ekler": "segment", "ek": "suffix", "kucuk": "lower", "küçük": "lower",
    "buyuk": "upper", "büyük": "upper", "baslik": "title", "başlık": "title", "yaziya": "number_words",
    "yazıya": "number_words", "tutar": "amount_words", "telefon": "phone", "plaka": "plate",
    "tc": "tckn", "kimlik": "tckn", "vergi": "vkn", "sayi": "number_words", "sayı": "number_words",
    "ingilizce": "ascii", "link": "slug",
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
    if arg and name in ("suffix", "amount_words", "mask"):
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


def _apply(fn: Op, value: Any, errors: List[int]) -> Any:
    if value is None or isinstance(value, (list, dict)):
        return None
    if isinstance(value, bool):
        value = "true" if value else "false"
    elif not isinstance(value, str):
        value = str(value)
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
    rows, idx_targets, ops, in_place = args
    fns = [get_op(o) for o in ops]
    errors = [0]
    out = []
    for row in rows:
        new = list(row)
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
        try:
            obj = json.loads(stripped)
        except ValueError:
            raise ValueError(f"Geçersiz JSON satırı: {stripped[:60]!r}") from None
        if not isinstance(obj, dict):
            raise ValueError("JSONL satırları nesne ({...}) olmalı")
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
    if input_path != "-" and output_path != "-" and os.path.exists(output_path) and os.path.samefile(input_path, output_path):
        raise ValueError("Çıktı dosyası girdi dosyasıyla aynı olamaz (girdi silinirdi). Başka bir -o adı verin.")
    in_fmt = input_format or (detect_format(input_path) if input_path != "-" else "csv")
    out_fmt = output_format or (detect_format(output_path) if output_path != "-" else in_fmt)
    if in_fmt != out_fmt and not (in_fmt in ("csv", "tsv") and out_fmt in ("csv", "tsv")):
        raise ValueError("Girdi ve çıktı aynı türde olmalı (CSV/TSV, JSONL veya Parquet).")
    progress = _Progress(quiet)
    # Önce geçici dosyaya yazılır, bitince adı değiştirilir: hata olursa yarım dosya kalmaz,
    # aynı adlı eski bir çıktı da bozulmaz.
    head, base = os.path.split(output_path)
    work = output_path if output_path == "-" else os.path.join(head, f".{base}.{os.getpid()}.yarim")
    if work != "-":
        work += base[base.index("."):] if "." in base else ""
    try:
        if in_fmt == "parquet":
            stats = _process_parquet(input_path, work, plan, chunk_size, limit, progress)
        elif in_fmt == "jsonl":
            stats = _process_jsonl(input_path, work, plan, encoding, workers, chunk_size, limit, progress)
        else:
            stats = _process_csv(input_path, work, plan, in_fmt, out_fmt, encoding, delimiter, bom, workers,
                                 chunk_size, limit, progress)
    except BaseException:
        if work != "-" and os.path.exists(work):
            os.remove(work)
        raise
    if work != "-":
        os.replace(work, output_path)
    progress.done()
    return stats


def _limited(it: Iterable[Any], limit: Optional[int]) -> Iterator[Any]:
    for i, x in enumerate(it):
        if limit is not None and i >= limit:
            return
        yield x


# Çok uzun hücreler (ör. tek hücrede bir kitap bölümü) için Python'un 128 KB sınırı kaldırılır.
csv.field_size_limit(min(sys.maxsize, 2**31 - 1))


def _process_csv(input_path, output_path, plan, in_fmt, out_fmt, encoding, delimiter, bom, workers, chunk_size,
                 limit, progress):
    src = _open_text_in(input_path, encoding)
    first = src.readline()
    if delimiter is None:
        delimiter = "\t" if in_fmt == "tsv" else _sniff_delimiter(first)
    out_delim = "\t" if out_fmt == "tsv" else (delimiter if in_fmt == "csv" else ",")
    reader = csv.reader(_prepend(first, src), delimiter=delimiter)
    try:
        header = next(reader)
    except StopIteration:
        header = []
    if not header:
        raise ValueError("Dosya boş.")
    if header and header[0].startswith("﻿"):
        header[0] = header[0][1:]
    missing = [c for c in plan.columns if c not in header]
    if missing:
        raise ValueError(f"Sütun bulunamadı: {', '.join(missing)}. Dosyadaki sütunlar: {', '.join(header)}")
    idx_targets = [(header.index(col), i, target) for col, i, target in plan.targets]
    out_header = list(header) + ([] if plan.in_place else [t for _, _, t in plan.targets])

    raw_out = _open_binary(output_path, "w")
    out = io.TextIOWrapper(raw_out, encoding="utf-8-sig" if bom else "utf-8", newline="")
    writer = csv.writer(out, delimiter=out_delim, lineterminator="\n")
    writer.writerow(out_header)
    tasks = ((chunk, idx_targets, plan.ops, plan.in_place) for chunk in _chunks(_limited(reader, limit), chunk_size))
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
    tasks = ((chunk, plan.targets, plan.ops, plan.in_place) for chunk in _chunks(_limited(src, limit), chunk_size))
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


def _process_parquet(input_path, output_path, plan, chunk_size, limit, progress):
    try:
        import pyarrow as pa  # type: ignore[import-not-found]
        import pyarrow.parquet as pq  # type: ignore[import-not-found]
    except ImportError:
        raise ImportError("Parquet için pyarrow gerekli: pip install pyarrow") from None
    pf = pq.ParquetFile(input_path)
    missing = [c for c in plan.columns if c not in pf.schema_arrow.names]
    if missing:
        raise ValueError(f"Sütun bulunamadı: {', '.join(missing)}. Dosyadaki sütunlar: {', '.join(pf.schema_arrow.names)}")
    writer = None
    rows = errors = 0
    err = [0]
    try:
        for batch in pf.iter_batches(batch_size=chunk_size):
            if limit is not None and rows >= limit:
                break
            if limit is not None and rows + batch.num_rows > limit:
                batch = batch.slice(0, limit - rows)
            table = pa.Table.from_batches([batch])
            for col, op_i, target in plan.targets:
                values = table.column(col).to_pylist()
                res = [_apply(plan.fns[op_i], v, err) for v in values]
                if plan.in_place:
                    res = [v if r is None else r for r, v in zip(res, values)]
                arr = pa.array(res)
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
    errors = err[0]
    return {"rows": rows, "errors": errors}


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

