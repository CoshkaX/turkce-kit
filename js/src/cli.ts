#!/usr/bin/env node
/**
 * turkce-kit komut satırı aracı (Node.js). Python sürümüyle aynı komutlar ve aynı çıktı.
 *
 *   npx turkce-kit process girdi.csv -o cikti.csv -c yorum --op lemma --op segment
 */
import { ALIASES, OPS, formatCount, processFile } from "./dataset.js";
import { SUFFIXES, addSuffix, deasciify, lemmatizeText, segmentText } from "./morph.js";
import { maskPii } from "./pii.js";
import { hyphenate } from "./syllable.js";

const VERSION = "0.3.0";

const HELP = `kullanım: turkce-kit KOMUT ...

Türkçe metin araçları — büyük veri dosyaları için.

komutlar:
  process (isle)   CSV/TSV/JSONL dosyasındaki sütunları işler
  ops (islemler)   kullanılabilir işlemleri listeler
  lemma METİN      metni köklerine indirir
  segment METİN    metni kök ve eklerine ayırır
  deascii METİN    Türkçe karakterleri düzeltir: cok guzel -> çok güzel
  mask METİN       kişisel verileri maskeler (TCKN, IBAN, telefon...)
  syllables METİN  metni hecelerine ayırır
  suffix KELİME EK...  kelimeye ek ekler: turkce-kit suffix Ankara dative

process seçenekleri:
  GİRDİ                 girdi dosyası (- = stdin); .gz sıkıştırma desteklenir
  -o, --output ÇIKTI    çıktı dosyası (- = stdout)
  -c, --column SÜTUN    işlenecek sütun başlığı (birden çok verilebilir)
  --op İŞLEM            işlem; kendinden önceki sütunlara uygulanır
  --in-place            yeni sütun eklemek yerine sütunun kendisini değiştir
  --format BİÇİM        csv | tsv | jsonl (varsayılan: uzantıdan)
  --encoding KODLAMA    girdi kodlaması (varsayılan: UTF-8, olmazsa Windows-1254)
  --delimiter AYRAÇ     CSV ayracı (varsayılan: otomatik)
  --bom                 çıktıya UTF-8 BOM ekle (Excel'de Türkçe karakterler için)
  --limit N             yalnızca ilk N satırı işle
  -q, --quiet           ilerleme bilgisi yazma

Her --op, kendinden önce yazılan -c sütun(lar)ına uygulanır:
  -c yorum --op lemma --op segment -c ad --op suffix:dative
  -> yorum_lemma, yorum_segment, ad_suffix_dative sütunları eklenir

örnekler:
  turkce-kit process yorumlar.csv -o cikti.csv -c yorum --op lemma
  turkce-kit process veri.jsonl.gz -o cikti.jsonl.gz -c metin --op segment
  turkce-kit process musteriler.csv -o cikti.csv -c ad --op suffix:dative -c tc --op tckn
  turkce-kit process yorumlar.csv -o temiz.csv -c yorum --op deascii --op mask
`;

function fail(msg: string): never {
  process.stderr.write(`hata: ${msg}\n`);
  process.exit(2);
}

async function readStdin(): Promise<string> {
  let s = "";
  for await (const chunk of process.stdin) s += chunk;
  return s;
}

async function textCommand(args: string[], fn: (t: string) => string): Promise<void> {
  const text = args.length ? args.join(" ") : await readStdin();
  const lines = text.split(/\r\n|\r|\n/);
  if (lines.length > 1 && lines[lines.length - 1] === "") lines.pop();
  for (const line of lines.length ? lines : [""]) process.stdout.write(fn(line) + "\n");
}

async function processCommand(args: string[]): Promise<void> {
  const steps: ["column" | "op", string][] = [];
  const o: Record<string, string | boolean> = {};
  let input: string | undefined;
  const need = (i: number, name: string) => {
    if (i >= args.length) fail(`${name} bir değer ister`);
    return args[i]!;
  };
  for (let i = 0; i < args.length; i++) {
    const a = args[i]!;
    if (a === "-o" || a === "--output") o.output = need(++i, a);
    else if (a === "-c" || a === "--column") steps.push(["column", need(++i, a)]);
    else if (a === "--op") steps.push(["op", need(++i, a)]);
    else if (a === "--format" || a === "--encoding" || a === "--delimiter" || a === "--limit") o[a.slice(2)] = need(++i, a);
    else if (a === "--in-place" || a === "--bom") o[a.slice(2)] = true;
    else if (a === "-q" || a === "--quiet") o.quiet = true;
    else if (a === "--workers") {
      need(++i, a); // Node sürümü tek çekirdekle çalışır
    } else if (a.startsWith("-") && a !== "-") fail(`bilinmeyen seçenek: ${a}`);
    else if (input === undefined) input = a;
    else fail(`fazladan argüman: ${a}`);
  }
  if (input === undefined) fail("girdi dosyası verin");
  if (!o.output) fail("-o/--output ÇIKTI verin");
  if (!steps.some(([k]) => k === "column")) fail("-c/--column SÜTUN verin");
  if (!steps.some(([k]) => k === "op")) fail("--op İŞLEM verin (liste: turkce-kit ops)");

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
      if (!cols.length) fail(`--op ${value} için önce sütun verin: -c SÜTUN --op ${value}`);
      ops.push(value);
    }
  }
  if (cols.length && !ops.length) fail(`Şu sütun(lar) için işlem verilmedi: ${cols.join(", ")}. Örnek: -c ${cols[0]} --op lemma`);
  for (const c of cols) for (const op of ops) pairs.push([c, op]);

  const t = Date.now();
  const quiet = !!o.quiet;
  const stats = await processFile(input, o.output as string, {
    pairs,
    inPlace: !!o["in-place"],
    format: o.format as "csv" | "tsv" | "jsonl" | undefined,
    encoding: o.encoding as string | undefined,
    delimiter: o.delimiter as string | undefined,
    bom: !!o.bom,
    limit: o.limit !== undefined ? Number(o.limit) : undefined,
    quiet,
  });
  if (!quiet) {
    let msg = `✓ ${formatCount(stats.rows)} satır, ${((Date.now() - t) / 1000).toFixed(1).replace(".", ",")} sn`;
    if (stats.errors) msg += ` — ${formatCount(stats.errors)} hücre işlenemedi ve boş bırakıldı`;
    process.stderr.write(msg + (o.output !== "-" ? ` → ${o.output}` : "") + "\n");
  }
}

async function main(argv: string[]): Promise<void> {
  const [cmd, ...args] = argv;
  switch (cmd) {
    case "process":
    case "isle":
    case "işle":
      return processCommand(args);
    case "ops":
    case "islemler":
    case "işlemler":
      process.stdout.write("İşlemler (--op):\n");
      for (const [name, [desc]] of Object.entries(OPS)) process.stdout.write(`  ${name.padEnd(14)} ${desc}\n`);
      process.stdout.write("\nTürkçe adlar: " + Object.entries(ALIASES).map(([k, v]) => `${k}=${v}`).join(", ") + "\n");
      process.stdout.write("Ek adları (suffix:...): " + Object.keys(SUFFIXES).join(", ") + "\n");
      return;
    case "lemma":
      return textCommand(args, (t) => lemmatizeText(t));
    case "segment":
      return textCommand(args, (t) => segmentText(t));
    case "deascii":
      return textCommand(args, (t) => deasciify(t));
    case "mask":
      return textCommand(args, (t) => maskPii(t));
    case "syllables":
      return textCommand(args, (t) => hyphenate(t));
    case "suffix":
      if (args.length < 2) fail("kullanım: turkce-kit suffix KELİME EK...");
      process.stdout.write(addSuffix(args[0]!, ...args.slice(1)) + "\n");
      return;
    case "--version":
      process.stdout.write(`turkce-kit ${VERSION}\n`);
      return;
    default:
      process.stdout.write(HELP);
      if (cmd !== "-h" && cmd !== "--help") process.exitCode = 1;
  }
}

main(process.argv.slice(2)).catch((e: unknown) => {
  if (e instanceof RangeError || e instanceof TypeError || e instanceof SyntaxError || (e as { code?: string })?.code === "ENOENT") {
    fail(e instanceof Error ? e.message : String(e));
  }
  throw e;
});
