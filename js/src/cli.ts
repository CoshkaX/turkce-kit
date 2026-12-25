#!/usr/bin/env node
/**
 * turkce-kit komut satırı aracı (Node.js). Python sürümüyle aynı komutlar ve aynı çıktı.
 *
 *   turkce-kit duzelt "cok guzel"
 *   turkce-kit isle yorumlar.csv -c yorum --op kok
 */
import { readFileSync } from "node:fs";
import { ALIASES, OPS, dedupeFile, formatCount, getOp, processFile, profileFile, splitSpec, tenths } from "./dataset.js";
import { SUFFIXES, addSuffix } from "./morph.js";

const VERSION = "0.3.0";

const HELP = "kullanım: turkce-kit KOMUT [METİN...]\n\nTürkçe metin araçları. Her komutun Türkçe adı da çalışır (parantez içinde);\nTürkçe karakter yazmak gerekmez: duzelt = düzelt, kok = kök.\n\nMetin komutları (metin verilmezse satır satır girdi okunur, -d DOSYA ile dosyadan):\n  deascii (duzelt)     Türkçe karakterleri düzeltir: cok guzel -> çok güzel\n  lemma (kok)          kelimeleri köklerine indirir: kitaplarımızı -> kitap\n  segment (ekler)      kelimeleri kök ve eklerine ayırır: ev+ler+imiz+de\n  mask (kvkk)          kişisel verileri maskeler: TCKN, IBAN, telefon, e-posta...\n  syllables (hece)     hecelere ayırır: ki-tap-lar\n  suffix (ek)          kelimeye ek ekler: turkce-kit ek Ankara yonelme -> Ankara'ya\n  sentences (cumle)    cümlelere böler (Dr., vb., 3. sınıf gibi yerlerden bölmez)\n  clean (temizle)      harf biçimi, tırnak ve boşlukları düzeltir; temizle:url+kullanici+emoji siler\n  to_number (sayiya)   yazıyı sayıya çevirir: bin iki yüz -> 1200\n  date (tarih)         tarihi çevirir: 25 Aralık 2026 -> 2026-12-25 (tarih:uzun, tarih:kisa)\n  words (kelime)       kelimelere böler; stopwords (gereksiz): ve, bir, bu gibi kelimeleri atar\n  ...ve diğer bütün işlemler: yaziya, tutar, tc, vergi, iban, telefon, plaka,\n     kucuk, buyuk, baslik, ascii, slug (liste: turkce-kit islemler)\n\nDosya komutları (CSV, TSV, JSONL, Parquet; .gz de olur):\n  process (isle) DOSYA -c SÜTUN --op İŞLEM [-o ÇIKTI]\n                       çıktı verilmezse DOSYA_islenmis.csv gibi yanına yazılır\n  dedupe (tekrar) DOSYA -c SÜTUN [-o ÇIKTI]\n                       tekrar eden satırları atar (\"Cok guzel\" = \"Çok güzel!\")\n  profile (ozet) DOSYA [-c SÜTUN]\n                       sütunların özeti: boş, tekrar, uzunluk, eksik Türkçe karakter, kişisel veri\n  ops (islemler)       --op ile kullanılabilecek işlemleri listeler\n\nDiğer:\n  help (yardim)        bu yardımı gösterir; turkce-kit isle --help: dosya seçenekleri\n  --version (surum)    sürümü gösterir\n\nÖrnekler:\n  turkce-kit duzelt \"Cok guzel bir gun gecirdik\"\n  turkce-kit kok \"Kitaplarımızı okuyamadık\"\n  turkce-kit yaziya 1234\n  turkce-kit tc 10000000146\n  turkce-kit isle yorumlar.csv -c yorum --op duzelt,kvkk\n  turkce-kit isle musteriler.csv -c ad --op ek:yonelme -c tc --op tc\n  turkce-kit ozet yorumlar.csv\n  turkce-kit tekrar yorumlar.csv -c yorum\n\nKomut bulunamıyorsa (Windows): python -m turkce_kit KOMUT ...\n";

const PROCESS_HELP = "kullanım: turkce-kit process DOSYA -c SÜTUN --op İŞLEM [-o ÇIKTI] [seçenekler]\n(Türkçe: turkce-kit isle ...)\n\nCSV/TSV/JSONL/Parquet dosyasındaki sütunları satır satır işler; büyük dosyalar belleğe alınmaz.\n\n  DOSYA                 girdi dosyası (- = standart girdi); .gz sıkıştırma desteklenir\n  -c, --column SÜTUN    işlenecek sütun başlığı (birden çok verilebilir)\n  --op İŞLEM            işlem; kendinden önceki sütunlara uygulanır. Virgülle birden çok:\n                        --op duzelt,kvkk (liste: turkce-kit islemler)\n  -o, --output ÇIKTI    çıktı dosyası (- = ekrana). Verilmezse: DOSYA_islenmis.uzantı\n  --in-place            yeni sütun eklemek yerine sütunun kendisini değiştir\n  --format BİÇİM        csv | tsv | jsonl | parquet (varsayılan: uzantıdan)\n  --encoding KODLAMA    girdi kodlaması (varsayılan: UTF-8, olmazsa Windows-1254)\n  --delimiter AYRAÇ     CSV ayracı (varsayılan: otomatik)\n  --bom                 çıktıya UTF-8 BOM ekle (Excel'de Türkçe karakterler için)\n  --workers N           paralel işçi sayısı (yalnız Python; varsayılan: 1)\n  --limit N             yalnızca ilk N satırı işle (deneme için)\n  -q, --quiet           ilerleme bilgisi yazma\n\nHer --op, kendinden önce yazılan -c sütun(lar)ına uygulanır:\n  -c yorum --op kok --op ekler -c ad --op ek:yonelme\n  -> yorum_lemma, yorum_segment, ad_suffix_yonelme sütunları eklenir\n\nÖrnekler:\n  turkce-kit isle yorumlar.csv -c yorum --op kok\n  turkce-kit isle yorumlar.csv -o temiz.csv -c yorum --op duzelt,kvkk\n  turkce-kit isle veri.jsonl.gz -c metin --op ekler --workers 8\n";

const DEDUPE_HELP = "kullanım: turkce-kit dedupe DOSYA -c SÜTUN [-o ÇIKTI] [seçenekler]\n(Türkçe: turkce-kit tekrar ...)\n\nSeçilen sütun(lar)ı tekrar eden satırları atar; ilk geçen satır kalır. Büyük/küçük harf, eksik\nTürkçe karakter, noktalama ve boşluk farkları yok sayılır: \"Cok guzel\" = \"Çok güzel!\"\nHücreleri boş olan satırlar tekrar sayılmaz.\n\n  DOSYA                 CSV, TSV, JSONL ya da Parquet dosyası (- = standart girdi); .gz olabilir\n  -c, --column SÜTUN    bakılacak sütun; birden çok verilirse hepsi aynı olan satırlar tekrar sayılır\n  -o, --output ÇIKTI    çıktı dosyası (- = ekrana). Verilmezse: DOSYA_tekrarsiz.uzantı\n  --exact (--tam)       yalnızca harfi harfine aynı olanları tekrar say\n  --mark (--isaretle)   satırları atma; duplicate_of sütununa ilk geçtiği satırın numarasını yaz\n  --format, --encoding, --delimiter, --bom, -q: turkce-kit isle --help ile aynı\n\nÖrnekler:\n  turkce-kit tekrar yorumlar.csv -c yorum\n  turkce-kit tekrar yorumlar.csv -c yorum --isaretle -o isaretli.csv\n";

const PROFILE_HELP = "kullanım: turkce-kit profile DOSYA [-c SÜTUN] [seçenekler]\n(Türkçe: turkce-kit ozet ...)\n\nSütunları özetler; dosyayı değiştirmez. -c verilmezse bütün sütunlara bakılır.\n\n  DOSYA                 CSV, TSV, JSONL ya da Parquet dosyası (- = standart girdi); .gz olabilir\n  -c, --column SÜTUN    özetlenecek sütun (birden çok verilebilir)\n  --json                sonucu JSON olarak yaz\n  --limit N             yalnızca ilk N satıra bak\n  --format, --encoding, --delimiter, -q: turkce-kit isle --help ile aynı\n\nÖrnekler:\n  turkce-kit ozet yorumlar.csv\n  turkce-kit ozet yorumlar.csv -c yorum --json\n";

const PROCESS = new Set(["process", "isle", "işle"]);
const DEDUPE = new Set(["dedupe", "tekrar", "tekrarlar"]);
const PROFILE = new Set(["profile", "ozet", "özet"]);
const OPS_CMD = new Set(["ops", "islemler", "işlemler"]);
const HELP_CMD = new Set(["-h", "--help", "help", "yardim", "yardım"]);
const VERSION_CMD = new Set(["-v", "--version", "version", "surum", "sürüm"]);

class CliError extends Error {}

/** yorumlar.csv -> yorumlar_islenmis.csv; veri.jsonl.gz -> veri_islenmis.jsonl.gz */
export function defaultOutput(path: string, suffix = "_islenmis"): string {
  if (path === "-") return "-";
  const cut = Math.max(path.lastIndexOf("/"), path.lastIndexOf("\\"));
  const head = path.slice(0, cut + 1);
  const name = path.slice(cut + 1);
  const gz = name.toLowerCase().endsWith(".gz");
  const base = gz ? name.slice(0, -3) : name;
  const dot = base.lastIndexOf(".");
  const [stem, ext] = dot > 0 ? [base.slice(0, dot), base.slice(dot + 1)] : [base, ""];
  return head + `${stem}${suffix}` + (ext ? `.${ext}` : "") + (gz ? name.slice(-3) : "");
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
    if (stats.errors) msg += ` — ${formatCount(stats.errors)} hücre işlenemedi ve ${o["in-place"] ? "olduğu gibi" : "boş"} bırakıldı`;
    process.stderr.write(msg + (output !== "-" ? ` → ${output}` : "") + "\n");
  }
  return 0;
}

type Values = Record<string, string>;

/** dedupe ve profile için argümanlar. */
function parseFileArgs(args: string[], values: Values, flags: Values, command: string) {
  const o: Record<string, string | undefined> = {};
  const on = new Set<string>();
  const columns: string[] = [];
  let input: string | undefined;
  const has = (m: Values, k: string) => Object.prototype.hasOwnProperty.call(m, k);
  for (let i = 0; i < args.length; i++) {
    const a = args[i]!;
    if (a === "-c" || a === "--column" || has(values, a)) {
      if (++i >= args.length) throw new CliError(`${a} bir değer ister`);
      if (has(values, a)) o[values[a]!] = args[i]!;
      else columns.push(args[i]!);
    } else if (has(flags, a)) on.add(flags[a]!);
    else if (a.startsWith("-") && a !== "-") throw new CliError(`bilinmeyen seçenek: ${a} (seçenekler: turkce-kit ${command} --help)`);
    else if (input === undefined) input = a;
    else throw new CliError(`fazladan argüman: ${a}`);
  }
  if (input === undefined) throw new CliError(`girdi dosyası verin. Örnek: turkce-kit ${command} yorumlar.csv -c yorum`);
  if (o.format !== undefined && !["csv", "tsv", "jsonl", "parquet"].includes(o.format)) {
    throw new CliError(`--format csv, tsv, jsonl ya da parquet olmalı: ${o.format}`);
  }
  if (o.format === "parquet") throw new CliError("Parquet yalnız Python sürümünde desteklenir");
  return { input, columns, o, on, format: o.format as "csv" | "tsv" | "jsonl" | undefined };
}

const FILE_VALUES: Values = { "--format": "format", "--encoding": "encoding", "--delimiter": "delimiter" };
const FILE_FLAGS: Values = { "-q": "quiet", "--quiet": "quiet" };

async function dedupeCommand(args: string[]): Promise<number> {
  if (args.includes("-h") || args.includes("--help")) {
    process.stdout.write(DEDUPE_HELP);
    return 0;
  }
  const { input, columns, o, on, format } = parseFileArgs(args, { ...FILE_VALUES, "-o": "output", "--output": "output" },
    { ...FILE_FLAGS, "--exact": "exact", "--tam": "exact", "--mark": "mark", "--isaretle": "mark", "--bom": "bom" }, "tekrar");
  if (!columns.length) throw new CliError("-c SÜTUN verin. Örnek: turkce-kit tekrar yorumlar.csv -c yorum");
  const mark = on.has("mark");
  const output = o.output || defaultOutput(input, mark ? "_isaretli" : "_tekrarsiz");
  const stats = await dedupeFile(input, output, {
    columns, mark, format, exact: on.has("exact"), bom: on.has("bom"), encoding: o.encoding, delimiter: o.delimiter, quiet: on.has("quiet"),
  });
  if (!on.has("quiet")) {
    process.stderr.write(`✓ ${formatCount(stats.rows)} satırdan ${formatCount(stats.duplicates)} tekrar ${mark ? "işaretlendi" : "atıldı"}`
      + (output !== "-" ? ` → ${output}` : "") + "\n");
  }
  return 0;
}

const PII_NAMES: Values = { email: "e-posta", iban: "IBAN", card: "kart", tckn: "TCKN", phone: "telefon", plate: "plaka", vkn: "VKN" };

function decimal(x: number): string {
  const [whole, frac] = String(x).split(".") as [string, string?];
  return formatCount(Number(whole)) + (frac ? `,${frac}` : "");
}

async function profileCommand(args: string[]): Promise<number> {
  if (args.includes("-h") || args.includes("--help")) {
    process.stdout.write(PROFILE_HELP);
    return 0;
  }
  const { input, columns, o, on, format } = parseFileArgs(args, { ...FILE_VALUES, "--limit": "limit" }, { ...FILE_FLAGS, "--json": "json" }, "ozet");
  if (o.limit !== undefined && !/^[0-9]+$/.test(o.limit)) throw new CliError(`--limit bir sayı ister: ${o.limit}`);
  const r = await profileFile(input, {
    columns, format, encoding: o.encoding, delimiter: o.delimiter, limit: o.limit === undefined ? undefined : Number(o.limit), quiet: on.has("quiet"),
  });
  if (on.has("json")) {
    process.stdout.write(JSON.stringify(r, null, 2) + "\n");
    return 0;
  }
  let s = `${formatCount(r.rows)} satır, ${r.columns.length} sütun\n`;
  for (const c of r.columns) {
    const n = c.filled;
    const share = (x: number) => (x ? `${formatCount(x)} (%${decimal(tenths(x * 100, n))})` : "0");
    s += `\n${c.column}\n  dolu: ${formatCount(n)}, boş: ${formatCount(c.empty)}\n`;
    if (!n) continue;
    const kinds = Object.entries(c.pii).map(([k, v]) => `${PII_NAMES[k]} ${formatCount(v)}`).join(", ");
    s += `  tekrar: ${share(c.duplicates)}\n`
      + `  uzunluk: ortalama ${decimal(c.avg_length)} karakter (en az ${formatCount(c.min_length)},`
      + ` en çok ${formatCount(c.max_length)}), ${decimal(c.avg_words)} kelime\n`
      + `  Türkçe karakteri eksik: ${share(c.missing_turkish)}\n`
      + `  kişisel veri: ${share(c.pii_rows)}${kinds ? `: ${kinds}` : ""}\n`;
  }
  process.stdout.write(s);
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
  if (DEDUPE.has(low)) return dedupeCommand(args);
  if (PROFILE.has(low)) return profileCommand(args);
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
