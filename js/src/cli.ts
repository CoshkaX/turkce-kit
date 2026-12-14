#!/usr/bin/env node
/**
 * turkce-kit komut satırı aracı (Node.js). Python sürümüyle aynı komutlar ve aynı çıktı.
 *
 *   turkce-kit duzelt "cok guzel"
 *   turkce-kit isle yorumlar.csv -c yorum --op kok
 */
import { readFileSync } from "node:fs";
import { ALIASES, OPS, formatCount, getOp, processFile, splitSpec } from "./dataset.js";
import { SUFFIXES, addSuffix } from "./morph.js";

const VERSION = "0.2.2";

const HELP = "kullanım: turkce-kit KOMUT [METİN...]\n\nTürkçe metin araçları. Her komutun Türkçe adı da çalışır (parantez içinde);\nTürkçe karakter yazmak gerekmez: duzelt = düzelt, kok = kök.\n\nMetin komutları (metin verilmezse satır satır girdi okunur, -d DOSYA ile dosyadan):\n  deascii (duzelt)     Türkçe karakterleri düzeltir: cok guzel -> çok güzel\n  lemma (kok)          kelimeleri köklerine indirir: kitaplarımızı -> kitap\n  segment (ekler)      kelimeleri kök ve eklerine ayırır: ev+ler+imiz+de\n  mask (kvkk)          kişisel verileri maskeler: TCKN, IBAN, telefon, e-posta...\n  syllables (hece)     hecelere ayırır: ki-tap-lar\n  suffix (ek)          kelimeye ek ekler: turkce-kit ek Ankara yonelme -> Ankara'ya\n  ...ve diğer bütün işlemler: yaziya, tutar, tc, vergi, iban, telefon, plaka,\n     kucuk, buyuk, baslik, ascii, slug (liste: turkce-kit islemler)\n\nDosya komutları (CSV, TSV, JSONL, Parquet; .gz de olur):\n  process (isle) DOSYA -c SÜTUN --op İŞLEM [-o ÇIKTI]\n                       çıktı verilmezse DOSYA_islenmis.csv gibi yanına yazılır\n  ops (islemler)       --op ile kullanılabilecek işlemleri listeler\n\nDiğer:\n  help (yardim)        bu yardımı gösterir; turkce-kit isle --help: dosya seçenekleri\n  --version (surum)    sürümü gösterir\n\nÖrnekler:\n  turkce-kit duzelt \"Cok guzel bir gun gecirdik\"\n  turkce-kit kok \"Kitaplarımızı okuyamadık\"\n  turkce-kit yaziya 1234\n  turkce-kit tc 10000000146\n  turkce-kit isle yorumlar.csv -c yorum --op duzelt,kvkk\n  turkce-kit isle musteriler.csv -c ad --op ek:yonelme -c tc --op tc\n\nKomut bulunamıyorsa (Windows): python -m turkce_kit KOMUT ...\n";

const PROCESS_HELP = "kullanım: turkce-kit process DOSYA -c SÜTUN --op İŞLEM [-o ÇIKTI] [seçenekler]\n(Türkçe: turkce-kit isle ...)\n\nCSV/TSV/JSONL/Parquet dosyasındaki sütunları satır satır işler; büyük dosyalar belleğe alınmaz.\n\n  DOSYA                 girdi dosyası (- = standart girdi); .gz sıkıştırma desteklenir\n  -c, --column SÜTUN    işlenecek sütun başlığı (birden çok verilebilir)\n  --op İŞLEM            işlem; kendinden önceki sütunlara uygulanır. Virgülle birden çok:\n                        --op duzelt,kvkk (liste: turkce-kit islemler)\n  -o, --output ÇIKTI    çıktı dosyası (- = ekrana). Verilmezse: DOSYA_islenmis.uzantı\n  --in-place            yeni sütun eklemek yerine sütunun kendisini değiştir\n  --format BİÇİM        csv | tsv | jsonl | parquet (varsayılan: uzantıdan)\n  --encoding KODLAMA    girdi kodlaması (varsayılan: UTF-8, olmazsa Windows-1254)\n  --delimiter AYRAÇ     CSV ayracı (varsayılan: otomatik)\n  --bom                 çıktıya UTF-8 BOM ekle (Excel'de Türkçe karakterler için)\n  --workers N           paralel işçi sayısı (yalnız Python; varsayılan: 1)\n  --limit N             yalnızca ilk N satırı işle (deneme için)\n  -q, --quiet           ilerleme bilgisi yazma\n\nHer --op, kendinden önce yazılan -c sütun(lar)ına uygulanır:\n  -c yorum --op kok --op ekler -c ad --op ek:yonelme\n  -> yorum_lemma, yorum_segment, ad_suffix_yonelme sütunları eklenir\n\nÖrnekler:\n  turkce-kit isle yorumlar.csv -c yorum --op kok\n  turkce-kit isle yorumlar.csv -o temiz.csv -c yorum --op duzelt,kvkk\n  turkce-kit isle veri.jsonl.gz -c metin --op ekler --workers 8\n";

const PROCESS = new Set(["process", "isle", "işle"]);
const OPS_CMD = new Set(["ops", "islemler", "işlemler"]);
const HELP_CMD = new Set(["-h", "--help", "help", "yardim", "yardım"]);
const VERSION_CMD = new Set(["-v", "--version", "version", "surum", "sürüm"]);

class CliError extends Error {}

/** yorumlar.csv -> yorumlar_islenmis.csv; veri.jsonl.gz -> veri_islenmis.jsonl.gz */
export function defaultOutput(path: string): string {
  if (path === "-") return "-";
  const cut = Math.max(path.lastIndexOf("/"), path.lastIndexOf("\\"));
  const head = path.slice(0, cut + 1);
  const name = path.slice(cut + 1);
  const gz = name.toLowerCase().endsWith(".gz");
  const base = gz ? name.slice(0, -3) : name;
  const dot = base.lastIndexOf(".");
  const [stem, ext] = dot > 0 ? [base.slice(0, dot), base.slice(dot + 1)] : [base, ""];
  return head + `${stem}_islenmis` + (ext ? `.${ext}` : "") + (gz ? name.slice(-3) : "");
}

interface ProcessArgs {
  input: string;
  steps: ["column" | "op", string][];
  o: Record<string, string | boolean | number>;
}

function parseProcess(args: string[]): ProcessArgs {
  const o: Record<string, string | boolean | number> = { "in-place": false, bom: false, quiet: false };
  const steps: ["column" | "op", string][] = [];
  let input: string | undefined;
  const need = (i: number, name: string): string => {
    if (i >= args.length) throw new CliError(`${name} bir değer ister`);
    return args[i]!;
  };
  for (let i = 0; i < args.length; i++) {
    const a = args[i]!;
    if (a === "-o" || a === "--output") o.output = need(++i, a);
    else if (a === "-c" || a === "--column") steps.push(["column", need(++i, a)]);
    else if (a === "--op") {
      for (const p of need(++i, a).split(",")) if (p.trim()) steps.push(["op", p.trim()]);
    } else if (a === "--format" || a === "--encoding" || a === "--delimiter") o[a.slice(2)] = need(++i, a);
    else if (a === "--workers" || a === "--limit" || a === "--chunk-size") {
      const v = need(++i, a);
      if (!/^[0-9]+$/.test(v)) throw new CliError(`${a} bir sayı ister: ${v}`);
      o[a.slice(2)] = Number(v);
    } else if (a === "--in-place" || a === "--bom") o[a.slice(2)] = true;
    else if (a === "-q" || a === "--quiet") o.quiet = true;
    else if (a.startsWith("-") && a !== "-") throw new CliError(`bilinmeyen seçenek: ${a} (seçenekler: turkce-kit isle --help)`);
    else if (input === undefined) input = a;
    else throw new CliError(`fazladan argüman: ${a}`);
  }
  if (input === undefined) throw new CliError("girdi dosyası verin. Örnek: turkce-kit isle yorumlar.csv -c yorum --op kok");
  if (!steps.some(([k]) => k === "column")) throw new CliError("-c SÜTUN verin. Örnek: turkce-kit isle yorumlar.csv -c yorum --op kok");
  if (!steps.some(([k]) => k === "op")) throw new CliError("--op İŞLEM verin (liste: turkce-kit islemler)");
  const f = o.format;
  if (f !== undefined && !["csv", "tsv", "jsonl", "parquet"].includes(f as string)) {
    throw new CliError(`--format csv, tsv, jsonl ya da parquet olmalı: ${f}`);
  }
  return { input, steps, o };
}

function pairsOf(steps: ["column" | "op", string][]): [string, string][] {
  const pairs: [string, string][] = [];
  let cols: string[] = [];
  let ops: string[] = [];
  for (const [kind, value] of steps) {
    if (kind === "column") {
      if (ops.length) {
        for (const c of cols) for (const op of ops) pairs.push([c, op]);
        cols = [];
        ops = [];
      }
      cols.push(value);
    } else {
      if (!cols.length) throw new CliError(`--op ${value} için önce sütun verin: -c SÜTUN --op ${value}`);
      ops.push(value);
    }
  }
  if (cols.length && !ops.length) throw new CliError(`Şu sütun(lar) için işlem verilmedi: ${cols.join(", ")}. Örnek: -c ${cols[0]} --op lemma`);
  for (const c of cols) for (const op of ops) pairs.push([c, op]);
  return pairs;
}

async function processCommand(args: string[]): Promise<number> {
  if (args.includes("-h") || args.includes("--help")) {
    process.stdout.write(PROCESS_HELP);
    return 0;
  }
  const { input, steps, o } = parseProcess(args);
  const output = (o.output as string | undefined) || defaultOutput(input);
  const t = Date.now();
  const quiet = !!o.quiet;
  if (o.format === "parquet") throw new CliError("Parquet yalnız Python sürümünde desteklenir");
  const stats = await processFile(input, output, {
    pairs: pairsOf(steps),
    inPlace: !!o["in-place"],
    format: o.format as "csv" | "tsv" | "jsonl" | undefined,
    encoding: o.encoding as string | undefined,
    delimiter: o.delimiter as string | undefined,
    bom: !!o.bom,
    limit: o.limit as number | undefined,
    quiet,
  });
  if (!quiet) {
    let msg = `✓ ${formatCount(stats.rows)} satır, ${((Date.now() - t) / 1000).toFixed(1).replace(".", ",")} sn`;
    if (stats.errors) msg += ` — ${formatCount(stats.errors)} hücre işlenemedi ve boş bırakıldı`;
    process.stderr.write(msg + (output !== "-" ? ` → ${output}` : "") + "\n");
  }
  return 0;
}

function opsCommand(): number {
  const byOp: Record<string, string[]> = {};
  for (const [k, v] of Object.entries(ALIASES)) (byOp[v] ??= []).push(k);
  let s = "İşlemler (komut olarak da kullanılır: turkce-kit İŞLEM METİN):\n";
  for (const [name, [desc]] of Object.entries(OPS)) {
    const tr = byOp[name] ?? [];
    s += `  ${name}${tr.length ? ` (${tr.join(", ")})` : ""}\n      ${desc}\n`;
  }
  s += "\nEk adları (ek:...): " + Object.keys(SUFFIXES).join(", ")
    + "\n  Türkçe: çoğul, belirtme, yönelme, bulunma, ayrılma, ilgi, vasıta, eşitlik,"
    + " benim, senin, onun, bizim, sizin, onların\n";
  process.stdout.write(s);
  return 0;
}

const cell = (v: string | boolean | null): string => (v === null ? "" : v === true ? "true" : v === false ? "false" : v);

async function readStdin(): Promise<string> {
  const parts: Buffer[] = [];
  for await (const chunk of process.stdin) parts.push(typeof chunk === "string" ? Buffer.from(chunk) : (chunk as Buffer));
  return decode(Buffer.concat(parts));
}

/** UTF-8 (BOM'lu ya da BOM'suz); olmazsa Windows-1254 (eski Türkçe Windows dosyaları). */
function decode(data: Uint8Array): string {
  try {
    return new TextDecoder("utf-8", { fatal: true }).decode(data);
  } catch {
    return new TextDecoder("windows-1254").decode(data);
  }
}

/** Python str.splitlines() ile aynı satır bölme (sondaki boş satır sayılmaz). */
function splitLines(text: string): string[] {
  const lines = text.split(/\r\n|[\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029]/);
  if (lines.length && lines[lines.length - 1] === "") lines.pop();
  return lines;
}

/** Metin argümanları; -d/--dosya DOSYA ile dosyadan; hiçbiri yoksa standart girdiden (satır satır). */
async function readText(args: string[]): Promise<string[]> {
  const files: string[] = [];
  const words: string[] = [];
  for (let i = 0; i < args.length; i++) {
    const a = args[i]!;
    if (a === "-d" || a === "--dosya" || a === "--file") {
      if (i + 1 >= args.length) throw new CliError(`${a} bir dosya adı ister`);
      files.push(args[++i]!);
    } else words.push(a);
  }
  if (files.length) {
    const lines: string[] = [];
    for (const f of files) lines.push(...splitLines(decode(readFileSync(f))));
    return words.length ? [...lines, words.join(" ")] : lines;
  }
  if (words.length) return [words.join(" ")];
  const lines = splitLines(await readStdin());
  return lines.length ? lines : [""];
}

async function opCommand(spec: string, args: string[]): Promise<number> {
  const fn = getOp(spec);
  let failed = 0;
  const lines = await readText(args);
  let out = "";
  lines.forEach((line, n) => {
    let v = "";
    try {
      v = cell(fn(line));
    } catch (e) {
      if (!(e instanceof RangeError || e instanceof TypeError)) throw e;
      process.stderr.write(`hata (satır ${n + 1}): ${e.message}\n`);
      failed++;
    }
    out += v + "\n";
  });
  process.stdout.write(out);
  return failed ? 2 : 0;
}

async function run(argv: string[]): Promise<number> {
  if (!argv.length) {
    process.stdout.write(HELP);
    return 1;
  }
  const [cmd, ...args] = argv as [string, ...string[]];
  const low = cmd.toLowerCase();
  if (HELP_CMD.has(low)) {
    process.stdout.write(HELP);
    return 0;
  }
  if (VERSION_CMD.has(low)) {
    process.stdout.write(`turkce-kit ${VERSION}\n`);
    return 0;
  }
  if (PROCESS.has(low)) return processCommand(args);
  if (OPS_CMD.has(low)) return opsCommand();
  let name: string;
  let arg: string | null;
  try {
    [name, arg] = splitSpec(cmd);
  } catch {
    throw new CliError(`bilinmeyen komut: '${cmd}'. Komutlar için: turkce-kit yardim`);
  }
  if (name === "suffix" && arg === null) {
    if (args.length < 2) throw new CliError("kullanım: turkce-kit ek KELİME EK... Örnek: turkce-kit ek Ankara yonelme");
    process.stdout.write(addSuffix(args[0]!, ...args.slice(1)) + "\n");
    return 0;
  }
  return opCommand(cmd, args);
}

run(process.argv.slice(2)).then(
  (code) => {
    process.exitCode = code;
  },
  (e: unknown) => {
    const known = e instanceof CliError || e instanceof RangeError || e instanceof TypeError || e instanceof SyntaxError
      || (e as { code?: string })?.code === "ENOENT";
    if (!known) throw e;
    process.stderr.write(`hata: ${e instanceof Error ? e.message : String(e)}\n`);
    process.exitCode = 2;
  },
);
