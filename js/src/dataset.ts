/**
 * Büyük veri dosyalarında (CSV, TSV, JSONL) sütun bazlı toplu işleme. Yalnızca Node.js.
 *
 *   import { processFile } from "turkce-kit/dataset";
 *   await processFile("yorumlar.csv", "cikti.csv", { pairs: [["yorum", "lemma"], ["ad", "suffix:dative"]] });
 *
 * Dosya akış (stream) olarak okunur, bellekte tutulmaz. Çıktı Python sürümüyle birebir aynıdır.
 */
import { createReadStream, createWriteStream, existsSync, renameSync, statSync, unlinkSync } from "node:fs";
import { basename, dirname, join } from "node:path";
import { createHash } from "node:crypto";
import { createGunzip, createGzip } from "node:zlib";
import type { Readable, Writable } from "node:stream";
import { TextDecoder } from "node:util";
import { lower, title, upper } from "./case.js";
import { WS, trimWs } from "./chars.js";
import { cleanText, type CleanOptions } from "./clean.js";
import { dateStyle, formatDate } from "./dates.js";
import { dedupeKey } from "./dedupe.js";
import { addSuffix, deasciify, lemmatizeText, segmentText } from "./morph.js";
import { currencyCode, toNumberText } from "./parse-numbers.js";
import { PII_TYPES, findPii, maskPii } from "./pii.js";
import { splitSentences } from "./sentences.js";
import { hyphenate } from "./syllable.js";
import { amountToWords, numberToWords } from "./numbers.js";
import { slugify, toAscii } from "./text.js";
import { formatIban, isValidTckn, isValidVkn, normalizePhone, normalizePlate } from "./validators.js";
import { removeStopwords, words } from "./words.js";

export type OpFn = (value: string) => string | boolean | null;

function suffixOp(arg: string | null): OpFn {
  if (!arg) throw new RangeError("suffix işlemi ek adı ister, ör. suffix:dative veya suffix:plural+locative");
  const names = arg.replace(/,/g, "+").split("+").filter(Boolean);
  addSuffix("ev", ...names); // geçersiz ek adını baştan yakala
  return (v) => (v.trim() ? addSuffix(v.trim(), ...names) : "");
}

function maskOp(arg: string | null): OpFn {
  const parts = (arg ?? "").replace(/,/g, "+").split("+").filter(Boolean);
  const types = parts.length ? parts : undefined;
  maskPii("", types); // geçersiz tür adını baştan yakala
  return (v) => maskPii(v, types);
}

function numberWordsOp(v: string): string {
  const s = v.trim().replace(/ /g, "");
  if (!/^[+-]?([0-9]+|[0-9]{1,3}(\.[0-9]{3})+)$/.test(s)) throw new RangeError("Geçersiz tam sayı");
  return numberToWords(BigInt(s.replace(/\./g, "")));
}

const CLEAN_OPTIONS = new Map<string, keyof CleanOptions>([
  ["url", "urls"], ["urls", "urls"], ["link", "urls"], ["mention", "mentions"], ["mentions", "mentions"], ["kullanici", "mentions"],
  ["emoji", "emojis"], ["emojis", "emojis"], ["teksatir", "singleLine"], ["line", "singleLine"],
]);

function cleanOp(arg: string | null): OpFn {
  const chosen: CleanOptions = {};
  for (const part of (arg ?? "").replace(/,/g, "+").split("+")) {
    const key = toAscii(lower(part.trim())).replace(/[-_]/g, "");
    if (!key) continue;
    if (key === "hepsi" || key === "all") Object.assign(chosen, { urls: true, mentions: true, emojis: true, singleLine: true });
    else if (CLEAN_OPTIONS.has(key)) chosen[CLEAN_OPTIONS.get(key)!] = true;
    else {
      throw new RangeError(`Bilinmeyen temizleme seçeneği: ${JSON.stringify(part)}. Desteklenenler: url, kullanici, emoji, teksatir, hepsi`);
    }
  }
  return (v) => cleanText(v, chosen);
}

function dateOp(arg: string | null): OpFn {
  const style = dateStyle(arg || "iso"); // geçersiz biçimi baştan yakala
  return (v) => formatDate(v, style);
}

function toNumberOp(arg: string | null): OpFn {
  const code = currencyCode(arg || "TRY");
  return (v) => toNumberText(v, code);
}

/** İşlem adı -> [açıklama, fabrika(arg)] */
export const OPS: Record<string, [string, (arg: string | null) => OpFn]> = {
  lemma: ["Her kelimeyi köküne indirir: 'Kitaplarımızı okuduk' -> 'kitap oku'", () => (v) => lemmatizeText(v)],
  segment: ["Kelimeleri kök ve eklerine ayırır: 'evlerimizde' -> 'ev+ler+imiz+de' (ayraç: segment:|)",
    (a) => (v) => segmentText(v, a || "+")],
  suffix: ["Ek ekler: suffix:dative -> 'Ankara' -> 'Ankara'ya' (birden çok: suffix:plural+locative)", suffixOp],
  deascii: ["Türkçe karakterleri düzeltir: 'cok guzel' -> 'çok güzel'", () => deasciify],
  mask: ["Kişisel verileri maskeler: TCKN, IBAN, telefon, e-posta, kart, plaka (mask:tckn+phone ile seçilir)", maskOp],
  syllables: ["Heceler: 'kitaplarımız' -> 'ki-tap-la-rı-mız' (ayraç: syllables:·)", (a) => (v) => hyphenate(v, a || "-")],
  lower: ["Türkçe küçük harf: 'IŞIK' -> 'ışık'", () => lower],
  upper: ["Türkçe büyük harf: 'istanbul' -> 'İSTANBUL'", () => upper],
  title: ["Kelime başlarını büyütür: 'ali veli' -> 'Ali Veli'", () => title],
  ascii: ["Türkçe harfleri ASCII'ye çevirir: 'Çağrı' -> 'Cagri'", () => toAscii],
  slug: ["URL dostu ad: 'Kâğıt Fiyatları' -> 'kagit-fiyatlari'", (a) => (v) => slugify(v, a || "-")],
  number_words: ["Tam sayıyı yazıya çevirir: '1234' -> 'bin iki yüz otuz dört'", () => numberWordsOp],
  amount_words: ["Tutarı yazıya çevirir: '123,45' -> 'yüz yirmi üç lira kırk beş kuruş' (amount_words:USD)",
    (a) => (v) => amountToWords(v, a || "TRY")],
  tckn: ["T.C. Kimlik No geçerli mi (true/false)", () => (v) => isValidTckn(v)],
  vkn: ["Vergi Kimlik No geçerli mi (true/false)", () => (v) => isValidVkn(v)],
  iban: ["IBAN'ı biçimlendirir, geçersizse boş", () => formatIban],
  phone: ["Telefonu +90... biçimine getirir, geçersizse boş", () => normalizePhone],
  plate: ["Plakayı '34 ABC 123' biçimine getirir, geçersizse boş", () => normalizePlate],
  sentences: ["Cümlelere böler, her cümle ayrı satırda (ayraç: 'sentences:|')",
    (a) => (v) => splitSentences(v).join(a || "\n")],
  clean: ["Metni düzene sokar: harf biçimi, kesme işareti, tırnak, boşluk (silmek için clean:url+kullanici+emoji, tek satır için clean:teksatir)",
    cleanOp],
  to_number: ["Yazıyı sayıya çevirir: 'bin iki yüz' -> '1200', 'yüz lira elli kuruş' -> '100.50' (to_number:USD)",
    toNumberOp],
  date: ["Tarihi YYYY-AA-GG yapar: '25 Aralık 2026' -> '2026-12-25', tarih değilse boş (date:uzun, date:kisa, date:tam)",
    dateOp],
  words: ["Kelimelere böler, noktalamayı atar (ayraç: 'words:|')",
    (a) => (v) => words(v).join(a || " ")],
  stopwords: ["Gereksiz kelimeleri atar: 'Bu kitap çok güzel' -> 'kitap güzel'",
    () => (v) => removeStopwords(v)],
};

export const ALIASES: Record<string, string> = {
  turkce: "deascii", "türkçe": "deascii", duzelt: "deascii", "düzelt": "deascii", maskele: "mask",
  kvkk: "mask", hece: "syllables", heceler: "syllables",
  kok: "lemma", "kök": "lemma", ekler: "segment", ek: "suffix", kucuk: "lower", "küçük": "lower",
  buyuk: "upper", "büyük": "upper", baslik: "title", "başlık": "title", yaziya: "number_words",
  "yazıya": "number_words", tutar: "amount_words", telefon: "phone", plaka: "plate",
  tc: "tckn", kimlik: "tckn", vergi: "vkn", sayi: "number_words", "sayı": "number_words",
  ingilizce: "ascii", link: "slug",
  cumle: "sentences", "cümle": "sentences", cumleler: "sentences", "cümleler": "sentences", temizle: "clean",
  sayiya: "to_number", "sayıya": "to_number", tarih: "date", kelime: "words", kelimeler: "words",
  gereksiz: "stopwords",
};
// Türkçe karakter yazmadan da: duzelt, kok, kucuk... (ve büyük harfle: KÖK)
const ALIASES_ASCII: Record<string, string> = Object.fromEntries(Object.entries(ALIASES).map(([k, v]) => [toAscii(k), v]));

const own = (o: object, k: string) => Object.prototype.hasOwnProperty.call(o, k);

export function splitSpec(spec: string): [string, string | null] {
  const at = spec.indexOf(":");
  const rawName = (at >= 0 ? spec.slice(0, at) : spec).trim().toLowerCase();
  const arg = at >= 0 ? spec.slice(at + 1) : "";
  const folded = toAscii(rawName);
  const name = own(ALIASES, rawName) ? ALIASES[rawName]! : own(ALIASES_ASCII, folded) ? ALIASES_ASCII[folded]! : rawName;
  if (!own(OPS, name)) throw new RangeError(`Bilinmeyen işlem: '${spec}'. Kullanılabilir işlemler: ${Object.keys(OPS).join(", ")}`);
  return [name, arg ? arg : null];
}

/** İşlem adından (ör. `"lemma"`, `"suffix:dative"`) bir fonksiyon döndürür. */
export function getOp(spec: string): OpFn {
  const [name, arg] = splitSpec(spec);
  return OPS[name]![1](arg);
}

function columnName(column: string, spec: string): string {
  const [name, arg] = splitSpec(spec);
  if (arg && ["suffix", "amount_words", "mask", "to_number", "date"].includes(name)) return `${column}_${name}_${arg.replace(/[+,]/g, "_")}`;
  return `${column}_${name}`;
}

export interface ProcessOptions {
  columns?: string[];
  ops?: string[];
  /** Sütuna özel işlemler: `[["yorum", "lemma"], ["ad", "suffix:dative"]]` */
  pairs?: [string, string][];
  inPlace?: boolean;
  format?: "csv" | "tsv" | "jsonl";
  encoding?: string;
  delimiter?: string;
  bom?: boolean;
  limit?: number;
  quiet?: boolean;
}

interface Target {
  column: string;
  fn: OpFn;
  target: string;
}

function plan(o: ProcessOptions): { targets: Target[]; columns: string[]; inPlace: boolean } {
  let pairs = o.pairs;
  if (!pairs) {
    if (!o.columns?.length) throw new RangeError("En az bir sütun seçin (columns / -c SÜTUN).");
    if (!o.ops?.length) throw new RangeError("En az bir işlem seçin (ops / --op İŞLEM).");
    pairs = o.columns.flatMap((c) => o.ops!.map((op): [string, string] => [c, op]));
  }
  if (!pairs.length) throw new RangeError("En az bir sütun ve işlem seçin.");
  const inPlace = !!o.inPlace;
  const cols = pairs.map(([c]) => c);
  if (inPlace && new Set(cols).size !== cols.length) throw new RangeError("in_place ile her sütuna tek işlem uygulanabilir.");
  return {
    targets: pairs.map(([c, op]) => ({ column: c, fn: getOp(op), target: inPlace ? c : columnName(c, op) })),
    columns: [...new Set(cols)],
    inPlace,
  };
}

function apply(fn: OpFn, value: unknown, errors: { n: number }): string | boolean | null {
  if (value === null || value === undefined || typeof value === "object") return null;
  const s = typeof value === "string" ? value : String(value);
  if (!s.trim()) return "";
  try {
    return fn(s);
  } catch (e) {
    if (e instanceof RangeError || e instanceof TypeError || e instanceof SyntaxError) {
      errors.n++;
      return null;
    }
    throw e;
  }
}

const csvCell = (v: string | boolean | null): string => (v === null ? "" : v === true ? "true" : v === false ? "false" : v);

// ---------------------------------------------------------------------------
// Okuma / yazma
// ---------------------------------------------------------------------------

const FORMATS: [string, "csv" | "tsv" | "jsonl"][] = [[".csv", "csv"], [".tsv", "tsv"], [".jsonl", "jsonl"], [".ndjson", "jsonl"]];

export function detectFormat(path: string): "csv" | "tsv" | "jsonl" {
  let p = path.toLowerCase();
  if (p.endsWith(".gz")) p = p.slice(0, -3);
  if (p.endsWith(".parquet")) throw new RangeError("Parquet desteği yalnızca Python sürümünde var: pip install 'turkce-kit[parquet]'");
  for (const [ext, fmt] of FORMATS) if (p.endsWith(ext)) return fmt;
  throw new RangeError(`Dosya biçimi anlaşılamadı: '${path}'. format: "csv" | "tsv" | "jsonl" verin.`);
}

function openIn(path: string): Readable {
  const raw: Readable = path === "-" ? process.stdin : createReadStream(path);
  return path.toLowerCase().endsWith(".gz") ? raw.pipe(createGunzip()) : raw;
}

function openOut(path: string): { stream: Writable; end: () => Promise<void> } {
  if (path === "-") return { stream: process.stdout, end: async () => {} };
  const file = createWriteStream(path);
  const stream: Writable = path.toLowerCase().endsWith(".gz") ? createGzip() : file;
  if (stream !== file) stream.pipe(file);
  return {
    stream,
    end: () => new Promise<void>((resolve, reject) => {
      file.on("finish", resolve);
      file.on("error", reject);
      stream.end();
    }),
  };
}

/** Girdiyi metin parçaları olarak okur; kodlamayı (UTF-8 / Windows-1254) ilk 64 KB'tan anlar. */
async function* decodeStream(input: Readable, encoding?: string): AsyncGenerator<string> {
  let decoder: TextDecoder | null = encoding ? new TextDecoder(normalizeEncoding(encoding)) : null;
  let pending: Buffer[] = [];
  let pendingLen = 0;
  for await (const chunk of input) {
    const buf = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk as string);
    if (!decoder) {
      pending.push(buf);
      pendingLen += buf.length;
      if (pendingLen < 1 << 16) continue;
      const all = Buffer.concat(pending);
      decoder = new TextDecoder(guessEncoding(all.subarray(0, 1 << 16)));
      pending = [];
      yield decoder.decode(all, { stream: true });
      continue;
    }
    yield decoder.decode(buf, { stream: true });
  }
  if (!decoder) {
    const all = Buffer.concat(pending);
    decoder = new TextDecoder(guessEncoding(all));
    yield decoder.decode(all, { stream: true });
  }
  yield decoder.decode();
}

function normalizeEncoding(enc: string): string {
  const e = enc.toLowerCase().replace(/_/g, "-");
  if (e === "cp1254" || e === "windows1254") return "windows-1254";
  if (e === "utf-8-sig" || e === "utf8") return "utf-8";
  return e;
}

function guessEncoding(head: Buffer): string {
  try {
    new TextDecoder("utf-8", { fatal: true }).decode(head);
    return "utf-8";
  } catch {
    // Yarım kalmış son karakteri yok say
    for (let cut = 1; cut <= 4 && cut < head.length; cut++) {
      try {
        new TextDecoder("utf-8", { fatal: true }).decode(head.subarray(0, head.length - cut));
        return "utf-8";
      } catch {
        /* devam */
      }
    }
    return "windows-1254"; // Türkçe Windows / eski Excel
  }
}

/** Python csv modülüyle aynı kurallarla (tırnak içinde satır sonu, "" kaçışı) satır üretir. */
async function* parseCsv(chunks: AsyncIterable<string>, delimiter: string): AsyncGenerator<string[]> {
  let row: string[] = [];
  let field = "";
  let state = 0; // 0: alan başı, 1: alan içi, 2: tırnak içi, 3: tırnak içinde tırnak
  let skipLf = false;
  let started = false; // satırda en az bir alan başladı mı
  for await (const text of chunks) {
    for (let i = 0; i < text.length; i++) {
      const c = text[i]!;
      if (skipLf) {
        skipLf = false;
        if (c === "\n") continue;
      }
      if (state === 2) {
        if (c === '"') state = 3;
        else field += c;
        continue;
      }
      if (state === 3) {
        if (c === '"') {
          field += '"';
          state = 2;
          continue;
        }
        state = 1;
        if (c !== delimiter && c !== "\n" && c !== "\r") {
          field += c;
          continue;
        }
      }
      if (c === delimiter) {
        row.push(field);
        field = "";
        state = 0;
        started = true;
      } else if (c === "\n" || c === "\r") {
        if (started || state !== 0) row.push(field);
        yield row;
        row = [];
        field = "";
        state = 0;
        started = false;
        if (c === "\r") skipLf = true;
      } else if (state === 0 && c === '"') {
        state = 2;
        started = true;
      } else {
        field += c;
        state = 1;
        started = true;
      }
    }
  }
  if (started || state !== 0 || field) {
    row.push(field);
    yield row;
  }
}

function csvLine(fields: string[], delimiter: string): string {
  if (fields.length === 1 && fields[0] === "") return '""\n';
  return fields.map((f) => (f.includes(delimiter) || f.includes('"') || f.includes("\n") || f.includes("\r")
    ? '"' + f.replace(/"/g, '""') + '"' : f)).join(delimiter) + "\n";
}

function sniffDelimiter(firstLine: string): string {
  let best = ",";
  let bestCount = 0;
  for (const d of [",", ";", "\t", "|"]) {
    const c = firstLine.split(d).length - 1;
    if (c > bestCount) {
      best = d;
      bestCount = c;
    }
  }
  return best;
}

/** Python'daki gibi ilk fiziksel satırı (ayraç tahmini için) okuyup akışı geri verir. */
async function peekFirstLine(chunks: AsyncGenerator<string>): Promise<[string, AsyncGenerator<string>]> {
  let buf = "";
  let done = false;
  while (!/[\r\n]/.test(buf)) {
    const r = await chunks.next();
    if (r.done) {
      done = true;
      break;
    }
    buf += r.value;
  }
  const m = /\r\n|\r|\n/.exec(buf);
  const first = m ? buf.slice(0, m.index + m[0].length) : buf;
  async function* rest(): AsyncGenerator<string> {
    if (buf) yield buf;
    if (!done) yield* chunks;
  }
  return [first, rest()];
}

async function write(stream: Writable, data: string): Promise<void> {
  if (!stream.write(data)) await new Promise<void>((r) => stream.once("drain", () => r()));
}

const fmt = (n: number): string => Math.round(n).toLocaleString("en-US").replace(/,/g, ".");

class Progress {
  start = Date.now();
  last = 0;
  rows = 0;
  constructor(private quiet: boolean) {}
  add(n: number) {
    this.rows += n;
    const now = Date.now();
    if (this.quiet || now - this.last < 1000 || now - this.start < 1000) return;
    this.last = now;
    process.stderr.write(`\r  ${fmt(this.rows)} satır işlendi (${fmt((this.rows * 1000) / (now - this.start))} satır/sn)`);
  }
  done() {
    if (!this.quiet && this.last) process.stderr.write("\r" + " ".repeat(60) + "\r");
  }
}

// ---------------------------------------------------------------------------
// İşleme
// ---------------------------------------------------------------------------

type Format = "csv" | "tsv" | "jsonl";

function resolveFormats(inputPath: string, outputPath: string, format?: Format): [Format, Format] {
  const inFmt = format ?? (inputPath !== "-" ? detectFormat(inputPath) : "csv");
  const outFmt = format ?? (outputPath !== "-" ? detectFormat(outputPath) : inFmt);
  if (inFmt !== outFmt && !(inFmt !== "jsonl" && outFmt !== "jsonl")) {
    throw new RangeError("Girdi ve çıktı aynı türde olmalı (CSV/TSV veya JSONL).");
  }
  if (inputPath !== "-" && outputPath !== "-" && existsSync(outputPath)) {
    const a = statSync(inputPath);
    const b = statSync(outputPath);
    if (a.dev === b.dev && a.ino === b.ino) {
      throw new RangeError("Çıktı dosyası girdi dosyasıyla aynı olamaz (girdi silinirdi). Başka bir -o adı verin.");
    }
  }
  return [inFmt, outFmt];
}

/**
 * Önce geçici dosyaya yazdırır, bitince adını değiştirir: hata olursa yarım dosya kalmaz,
 * aynı adlı eski bir çıktı da bozulmaz.
 */
async function atomic(outputPath: string, body: (out: Writable) => Promise<void>): Promise<void> {
  let work = outputPath;
  if (outputPath !== "-") {
    const base = basename(outputPath);
    const dot = base.indexOf(".");
    work = join(dirname(outputPath), `.${base}.${process.pid}.yarim${dot >= 0 ? base.slice(dot) : ""}`);
  }
  const out = openOut(work);
  let ok = false;
  try {
    await body(out.stream);
    ok = true;
  } finally {
    await out.end();
    if (work !== "-") {
      if (ok) renameSync(work, outputPath);
      else if (existsSync(work)) unlinkSync(work);
    }
  }
}

/** Boş olmayan satırlar (kırpılmış). */
async function* jsonLines(chunks: AsyncIterable<string>): AsyncGenerator<string> {
  let buf = "";
  for await (const text of chunks) {
    buf += text;
    const parts = buf.split(/\r\n|\r|\n/);
    buf = parts.pop()!;
    // "\r" parça sonunda kaldıysa ardından "\n" gelebilir; Python ile aynı bölme için tut
    if (text.endsWith("\r")) buf = parts.pop()! + "\r";
    for (const line of parts) if (line.trim()) yield line.trim();
  }
  if (buf.trim()) yield buf.trim();
}

function checkColumns(columns: string[], names: string[]): void {
  const missing = columns.filter((c) => !names.includes(c));
  if (missing.length) throw new RangeError(`Sütun bulunamadı: ${missing.join(", ")}. Dosyadaki sütunlar: ${names.join(", ")}`);
}

/** Başlığı okur, sütunların başlıkta olduğunu denetler. */
async function openCsv(chunks: AsyncGenerator<string>, inFmt: Format, delim: string | undefined, columns: string[]) {
  const [first, rest] = await peekFirstLine(chunks);
  const delimiter = delim ?? (inFmt === "tsv" ? "\t" : sniffDelimiter(first));
  const reader = parseCsv(rest, delimiter);
  const h = await reader.next();
  if (h.done || !h.value.length) throw new RangeError("Dosya boş.");
  const header = h.value;
  if (header[0]!.startsWith("\ufeff")) header[0] = header[0]!.slice(1);
  checkColumns(columns, header);
  return { reader, header, delimiter };
}

/**
 * Bir dosyadaki sütunlara işlemleri uygular ve sonucu yeni dosyaya yazar.
 * Biçim uzantıdan anlaşılır (`.csv`, `.tsv`, `.jsonl`, `.gz` sıkıştırma dahil).
 * İşlenemeyen hücreler (ör. geçersiz tutar) boş bırakılır ve `errors` içinde sayılır; `inPlace` ile
 * olduğu gibi kalır.
 */
export async function processFile(inputPath: string, outputPath: string, options: ProcessOptions): Promise<{ rows: number; errors: number }> {
  const p = plan(options);
  const [inFmt, outFmt] = resolveFormats(inputPath, outputPath, options.format);
  const progress = new Progress(options.quiet ?? true);
  const errors = { n: 0 };
  let rows = 0;
  const limit = options.limit ?? Infinity;
  const chunks = decodeStream(openIn(inputPath), options.encoding);
  await atomic(outputPath, async (out) => {
    if (inFmt === "jsonl") {
      for await (const line of jsonLines(chunks)) {
        if (rows >= limit) break;
        await write(out, processJsonLine(line, p, errors) + "\n");
        rows++;
        if (rows % 2000 === 0) progress.add(2000);
      }
    } else {
      const { reader, header, delimiter } = await openCsv(chunks, inFmt, options.delimiter, p.columns);
      const outDelim = outFmt === "tsv" ? "\t" : inFmt === "csv" ? delimiter : ",";
      const idx = p.targets.map((t) => header.indexOf(t.column));
      if (options.bom) await write(out, "﻿");
      await write(out, csvLine([...header, ...(p.inPlace ? [] : p.targets.map((t) => t.target))], outDelim));
      for await (const row of reader) {
        if (rows >= limit) break;
        const next = [...row];
        // eksik hücreli satırda sonuç yanlış sütuna kaymasın
        while (!p.inPlace && next.length < header.length) next.push("");
        const extra: string[] = [];
        p.targets.forEach((t, k) => {
          const ci = idx[k]!;
          const res = apply(t.fn, ci < row.length ? row[ci] : "", errors);
          if (p.inPlace) {
            // İşlenemeyen hücre (ör. geçersiz tutar) yerinde değiştirmede silinmez, olduğu gibi kalır.
            if (ci < next.length && res !== null) next[ci] = csvCell(res);
          } else extra.push(csvCell(res));
        });
        await write(out, csvLine([...next, ...extra], outDelim));
        rows++;
        if (rows % 2000 === 0) progress.add(2000);
      }
    }
  });
  progress.done();
  return { rows, errors: errors.n };
}

const dumps = (v: unknown): string => JSON.stringify(v);

/**
 * Üst düzey JSON nesnesini [ham anahtar, anahtar, ham değer] üçlülerine böler. Değerlerin metni
 * olduğu gibi korunur; böylece büyük sayılar ve 1.0 gibi biçimler bozulmaz.
 */
function members(text: string): [string, string, string][] {
  const out: [string, string, string][] = [];
  const n = text.length;
  let i = text.indexOf("{") + 1;
  const ws = (j: number) => {
    while (j < n && " \t\r\n".includes(text[j]!)) j++;
    return j;
  };
  const stringEnd = (j: number) => {
    j++;
    while (text[j] !== '"') j += text[j] === "\\" ? 2 : 1;
    return j + 1;
  };
  for (;;) {
    i = ws(i);
    if (text[i] === "}") return out;
    const kEnd = stringEnd(i);
    const keyRaw = text.slice(i, kEnd);
    i = ws(ws(kEnd) + 1);
    const start = i;
    let depth = 0;
    for (;;) {
      const c = text[i]!;
      if (c === '"') {
        i = stringEnd(i);
        continue;
      }
      if (c === "{" || c === "[") depth++;
      else if (c === "}" || c === "]") {
        if (depth === 0) break;
        depth--;
      } else if (c === "," && depth === 0) break;
      i++;
    }
    out.push([keyRaw, JSON.parse(keyRaw) as string, text.slice(start, i).replace(/[ \t\r\n]+$/, "")]);
    if (text[i] === ",") i++;
  }
}

/** Nesnenin yalnızca değişen alanlarını değiştirir, yenileri sona ekler. */
function rebuild(text: string, results: [string, unknown][]): string {
  const next = new Map(results);
  const ms = members(text).map(([kr, k, vr]): [string, string, string] => [kr, k, next.has(k) ? dumps(next.get(k)) : vr]);
  const present = new Set(ms.map(([, k]) => k));
  for (const [t, v] of results) {
    if (!present.has(t)) {
      ms.push([dumps(t), t, dumps(v)]);
      present.add(t);
    }
  }
  return "{" + ms.map(([kr, , vr]) => kr + ":" + vr).join(",") + "}";
}

function parseLine(line: string): Record<string, unknown> {
  let obj: unknown;
  try {
    obj = JSON.parse(line);
  } catch {
    throw new RangeError(`Geçersiz JSON satırı: ${JSON.stringify(line.slice(0, 60))}`);
  }
  if (obj === null || typeof obj !== "object" || Array.isArray(obj)) throw new RangeError("JSONL satırları nesne ({...}) olmalı");
  return obj as Record<string, unknown>;
}

/** Alanın değeri; 2^53'ten büyük tam sayılar yuvarlanmasın diye dosyadaki yazımıyla döner. */
function field(rec: Record<string, unknown>, name: string, line: string): unknown {
  if (!own(rec, name)) return null;
  const v = rec[name];
  if (typeof v === "number" && Number.isInteger(v) && !Number.isSafeInteger(v)) {
    const raw = members(line).filter(([, k]) => k === name).pop()?.[2];
    if (raw && /^-?[0-9]+$/.test(raw)) return raw;
  }
  return v;
}

function processJsonLine(stripped: string, p: ReturnType<typeof plan>, errors: { n: number }): string {
  const rec = parseLine(stripped);
  const results: [string, unknown][] = [];
  for (const t of p.targets) {
    const res = apply(t.fn, field(rec, t.column, stripped), errors);
    if (p.inPlace && res === null) continue; // olmayan, boş ya da işlenemeyen alan olduğu gibi kalır
    results.push([t.target, res]);
  }
  if (p.inPlace && !results.length) return stripped;
  if (!p.inPlace && stripped.endsWith("}") && !results.some(([t]) => own(rec, t))) {
    // Orijinal satırı bozmadan yeni alanları sona ekle (sayı biçimleri vb. korunur)
    const body = stripped.slice(0, -1).trimEnd();
    const sep = body.endsWith("{") ? "" : ",";
    return body + sep + results.map(([t, v]) => dumps(t) + ":" + dumps(v)).join(",") + "}";
  }
  return rebuild(stripped, results);
}

// ---------------------------------------------------------------------------
// Tekrarları ayıklama
// ---------------------------------------------------------------------------

const DUPLICATE_COLUMN = "duplicate_of";

function cellText(value: unknown): string {
  if (value === null || value === undefined) return "";
  return typeof value === "object" ? dumps(value) : String(value);
}

/** Görülen anahtarların özeti -> ilk geçtiği satır. Metinler değil kısa özetleri tutulur. */
class Seen {
  private first = new Map<string, number>();
  row = 0;
  constructor(private exact: boolean) {}
  /** Satır daha önce görüldüyse ilk geçtiği satırın numarası (1'den başlar), yoksa null. */
  check(values: unknown[]): number | null {
    this.row++;
    const texts = values.map(cellText);
    if (!texts.some((t) => trimWs(t))) return null; // boş hücreler birbirinin tekrarı sayılmaz
    const key = texts.map((t) => (this.exact ? t : dedupeKey(t))).join("\x1f");
    // utf16le: eşi olmayan vekil karakterler de birbirinden ayrı kalır
    const digest = createHash("sha256").update(Buffer.from(key, "utf16le")).digest("base64").slice(0, 16);
    const first = this.first.get(digest);
    if (first !== undefined) return first;
    this.first.set(digest, this.row);
    return null;
  }
}

export interface DedupeOptions {
  /** Bakılacak sütunlar; birden çok verilirse hepsi aynı olan satırlar tekrar sayılır. */
  columns: string[];
  /** Yalnızca harfi harfine aynı olanları tekrar say. */
  exact?: boolean;
  /** Satırları atma; `duplicate_of` sütununa ilk geçtiği satırın numarasını yaz. */
  mark?: boolean;
  format?: "csv" | "tsv" | "jsonl";
  encoding?: string;
  delimiter?: string;
  bom?: boolean;
  quiet?: boolean;
}

/**
 * Seçilen sütun(lar)ı tekrar eden satırları atar; ilk geçen satır kalır.
 *
 * Büyük/küçük harf, eksik Türkçe karakter, noktalama ve boşluk farkları yok sayılır ("Cok guzel" = "Çok güzel!").
 * Seçilen hücreleri boş olan satırlar tekrar sayılmaz.
 */
export async function dedupeFile(inputPath: string, outputPath: string, options: DedupeOptions): Promise<{ rows: number; duplicates: number }> {
  const { columns, mark = false } = options;
  if (!Array.isArray(columns) || !columns.length) throw new RangeError("En az bir sütun seçin (columns / -c SÜTUN).");
  const [inFmt, outFmt] = resolveFormats(inputPath, outputPath, options.format);
  const seen = new Seen(!!options.exact);
  const progress = new Progress(options.quiet ?? true);
  let duplicates = 0;
  const chunks = decodeStream(openIn(inputPath), options.encoding);
  await atomic(outputPath, async (out) => {
    if (inFmt === "jsonl") {
      for await (const line of jsonLines(chunks)) {
        const rec = parseLine(line);
        const first = seen.check(columns.map((c) => field(rec, c, line)));
        if (first !== null) duplicates++;
        if (seen.row % 2000 === 0) progress.add(2000);
        if (mark) await write(out, rebuild(line, [[DUPLICATE_COLUMN, first]]) + "\n");
        else if (first === null) await write(out, line + "\n");
      }
      return;
    }
    const { reader, header, delimiter } = await openCsv(chunks, inFmt, options.delimiter, columns);
    if (mark && header.includes(DUPLICATE_COLUMN)) throw new RangeError(`Dosyada zaten '${DUPLICATE_COLUMN}' sütunu var.`);
    const idx = columns.map((c) => header.indexOf(c));
    const outDelim = outFmt === "tsv" ? "\t" : inFmt === "csv" ? delimiter : ",";
    if (options.bom) await write(out, "\ufeff");
    await write(out, csvLine(mark ? [...header, DUPLICATE_COLUMN] : header, outDelim));
    for await (const row of reader) {
      const first = seen.check(idx.map((i) => row[i] ?? ""));
      if (first !== null) duplicates++;
      if (seen.row % 2000 === 0) progress.add(2000);
      if (mark) {
        while (row.length < header.length) row.push("");
        await write(out, csvLine([...row, first === null ? "" : String(first)], outDelim));
      } else if (first === null) await write(out, csvLine(row, outDelim));
    }
  });
  progress.done();
  return { rows: seen.row, duplicates };
}

// ---------------------------------------------------------------------------
// Veri özeti
// ---------------------------------------------------------------------------

const TURKISH = /[çğıöşüÇĞİÖŞÜ]/;
const WORD_RUN = new RegExp(`[^${WS}]+`, "g");

/** a / b, bir ondalığa yarım yukarı yuvarlanmış (kayan nokta hatası olmadan). */
export function tenths(a: number, b: number): number {
  return b ? Math.floor((a * 20 + b) / (2 * b)) / 10 : 0;
}

export interface ColumnProfile {
  column: string;
  filled: number;
  empty: number;
  duplicates: number;
  min_length: number;
  avg_length: number;
  max_length: number;
  avg_words: number;
  missing_turkish: number;
  pii_rows: number;
  pii: Record<string, number>;
}

class ColumnStats {
  filled = 0;
  duplicates = 0;
  chars = 0;
  words = 0;
  noTurkish = 0;
  piiRows = 0;
  shortest = Infinity;
  longest = 0;
  pii: Record<string, number> = {};
  seen = new Seen(false);

  add(value: unknown): void {
    const text = cellText(value);
    if (!trimWs(text)) return;
    this.filled++;
    let n = 0;
    for (const _ of text) n++; // karakter sayısı: emoji 2 değil 1 sayılır
    this.chars += n;
    this.words += text.match(WORD_RUN)!.length;
    this.shortest = Math.min(this.shortest, n);
    this.longest = Math.max(this.longest, n);
    if (this.seen.check([text]) !== null) this.duplicates++;
    if (!TURKISH.test(text) && deasciify(text) !== text) this.noTurkish++;
    const kinds = new Set(findPii(text).map((m) => m.type));
    if (kinds.size) this.piiRows++;
    for (const k of kinds) this.pii[k] = (this.pii[k] ?? 0) + 1;
  }

  result(column: string, rows: number): ColumnProfile {
    return {
      column,
      filled: this.filled,
      empty: rows - this.filled,
      duplicates: this.duplicates,
      min_length: this.filled ? this.shortest : 0,
      avg_length: tenths(this.chars, this.filled),
      max_length: this.longest,
      avg_words: tenths(this.words, this.filled),
      missing_turkish: this.noTurkish,
      pii_rows: this.piiRows,
      pii: Object.fromEntries(Object.keys(PII_TYPES).filter((k) => k in this.pii).map((k) => [k, this.pii[k]!])),
    };
  }
}

export interface ProfileOptions {
  columns?: string[];
  format?: "csv" | "tsv" | "jsonl";
  encoding?: string;
  delimiter?: string;
  limit?: number;
  quiet?: boolean;
}

/**
 * Dosyanın sütunlarını özetler; hiçbir şey yazmaz.
 *
 * Her sütun için: dolu/boş hücre, tekrar (`dedupeFile` ile atılacak satır), karakter uzunluğu, ortalama
 * kelime, Türkçe karakteri eksik yazılmış görünen ve kişisel veri içeren hücre sayısı.
 */
export async function profileFile(inputPath: string, options: ProfileOptions = {}): Promise<{ rows: number; columns: ColumnProfile[] }> {
  const columns = options.columns?.length ? options.columns : null;
  const fmtIn = options.format ?? (inputPath !== "-" ? detectFormat(inputPath) : "csv");
  const limit = options.limit ?? Infinity;
  const progress = new Progress(options.quiet ?? true);
  const chunks = decodeStream(openIn(inputPath), options.encoding);
  let rows = 0;
  if (fmtIn === "jsonl") {
    const stats = new Map((columns ?? []).map((c) => [c, new ColumnStats()]));
    for await (const line of jsonLines(chunks)) {
      if (rows >= limit) break;
      const rec = parseLine(line);
      // Object.keys sayı gibi görünen anahtarları öne alır; dosyadaki sıra korunsun
      for (const key of columns ? stats.keys() : new Set(members(line).map(([, k]) => k))) {
        if (!stats.has(key)) stats.set(key, new ColumnStats());
        stats.get(key)!.add(field(rec, key, line));
      }
      rows++;
      if (rows % 2000 === 0) progress.add(2000);
    }
    progress.done();
    return { rows, columns: [...stats].map(([c, st]) => st.result(c, rows)) };
  }
  const { reader, header } = await openCsv(chunks, fmtIn, options.delimiter, columns ?? []);
  const cells = (columns ? columns.map((c) => header.indexOf(c)) : header.map((_, i) => i))
    .map((i): [number, ColumnStats] => [i, new ColumnStats()]);
  for await (const row of reader) {
    if (rows >= limit) break;
    for (const [i, st] of cells) if (i < row.length) st.add(row[i]);
    rows++;
    if (rows % 2000 === 0) progress.add(2000);
  }
  progress.done();
  return { rows, columns: cells.map(([i, st]) => st.result(header[i]!, rows)) };
}

export { fmt as formatCount };
