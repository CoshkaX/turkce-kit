/**
 * Yazıyla yazılmış sayı ve tutarları rakama çevirme (numberToWords ve amountToWords'ün tersi).
 * Python sürümüyle (_parse_numbers.py) birebir aynı mantıkla yazılmıştır.
 * Ara değerler yüzde bir hassasiyetle (kuruş) tam sayı (bigint) olarak tutulur; kayan nokta kullanılmaz.
 */
import { lower } from "./case.js";
import { WS, trimWs } from "./chars.js";
import { CURRENCIES, LIMIT, ONES, SCALES, TENS } from "./numbers.js";
import { toAscii } from "./text.js";

// Türler: d (1-9), t (10-90), h (yüz), s (bin ve üstü), z (sıfır), b (buçuk), y (yarım), m (ana birim),
// c (alt birim), - (eksi), v (ve), q (yalnız), n (Türk/ABD: para birimi adının başı), # (rakamla yazılmış)
type Kind = "d" | "t" | "h" | "s" | "z" | "b" | "y" | "m" | "c" | "-" | "v" | "q" | "n" | "#";
interface Token {
  kind: Kind;
  value: bigint;
  word: string;
}

const VOCAB = new Map<string, [Kind, bigint]>();
for (let i = 1; i < 10; i++) {
  VOCAB.set(ONES[i]!, ["d", BigInt(i)]);
  VOCAB.set(TENS[i]!, ["t", BigInt(i * 10)]);
}
for (let i = 1; i < SCALES.length; i++) VOCAB.set(SCALES[i]!, ["s", 1000n ** BigInt(i)]);
for (const [w, k] of [["yüz", "h"], ["sıfır", "z"], ["buçuk", "b"], ["yarım", "y"], ["eksi", "-"], ["yalnız", "q"],
  ["yalnızca", "q"], ["ve", "v"]] as [string, Kind][]) VOCAB.set(w, [k, 0n]);

const UNITS: Record<string, [string, string]> = {
  TRY: ["₺ tl try lira lirası", "kuruş krş kr"],
  USD: ["$ usd dolar doları", "sent cent"],
  EUR: ["€ eur avro euro", "sent cent"],
  GBP: ["£ gbp sterlin sterlini", "peni"],
};
const MAIN = new Map<string, string[]>();
const SUB = new Map<string, string[]>();
for (const [code, [main, sub]] of Object.entries(UNITS)) {
  for (const w of main.split(" ")) MAIN.set(w, [code]);
  for (const w of sub.split(" ")) SUB.set(w, [...(SUB.get(w) ?? []), code]);
}
const NATION = new Map([["türk", ["TRY"]], ["abd", ["USD"]], ["amerikan", ["USD"]], ["ingiliz", ["GBP"]]]);

// En uzun kelime önce: "altmış", "altı"dan önce denenir.
const ALL: [string, string][] = [...new Set([...VOCAB.keys(), ...MAIN.keys(), ...SUB.keys(), ...NATION.keys()])]
  .sort((a, b) => b.length - a.length || (a < b ? -1 : 1))
  .map((w) => [w, toAscii(w)]);
const DIGITS = /[0-9]+(?:,[0-9]{1,2})?/y;
const SPLIT = new RegExp(`[${WS}]+`);
const MAX_CHARS = 300;

const isDigit = (c: string | undefined) => c !== undefined && c >= "0" && c <= "9";

function fail(text: string): never {
  throw new RangeError(`Sayıya çevrilemedi: ${JSON.stringify(text)}`);
}

/** Türkçe karaktersiz yazımı da kabul eder: "uc" = "üç", "SIFIR" / "sifir". Ama "ön", "on" değildir. */
function matches(part: string, i: number, tr: string, ascii: string): boolean {
  if (i + tr.length > part.length) return false;
  for (let k = 0; k < tr.length; k++) {
    const ch = part[i + k];
    if (ch !== tr[k] && ch !== ascii[k] && !(ch === "ı" && tr[k] === "i")) return false;
  }
  return true;
}

function tokens(text: string): Token[] {
  if (text.length > MAX_CHARS) throw new RangeError("Metin çok uzun");
  const s = trimWs(lower(text.normalize("NFC"))).replace(/[.!]+$/, "");
  const out: Token[] = [];
  for (const part of s.split(SPLIT)) {
    let i = 0;
    while (i < part.length) {
      if (i && ",-".includes(part[i]!) && !isDigit(part[i + 1]) && !",-".includes(part[i - 1]!)) {
        i++; // "yirmi-beş", "yüz lira, elli kuruş"
        continue;
      }
      DIGITS.lastIndex = i;
      const m = DIGITS.exec(part);
      if (m) {
        const [whole, frac = ""] = m[0].split(",") as [string, string?];
        out.push({ kind: "#", value: BigInt(whole) * 100n + BigInt((frac + "00").slice(0, 2)), word: m[0] });
        i += m[0].length;
        continue;
      }
      const hit = ALL.find(([tr, ascii]) => matches(part, i, tr, ascii));
      if (!hit) fail(text);
      const w = hit[0];
      const [kind, value] = VOCAB.get(w) ?? [MAIN.has(w) ? "m" : SUB.has(w) ? "c" : "n", 0n] as [Kind, bigint];
      out.push({ kind, value, word: w });
      i += w.length;
    }
  }
  return out;
}

/** 1000'den küçük grup: [yüzde bir cinsinden değer, sonraki konum, buçuk var mı]. */
function group(toks: Token[], start: number): [bigint, number, boolean] {
  let i = start;
  const kind = toks[i]?.kind;
  if (kind === "y") return [50n, i + 1, true]; // yarım milyon
  let value = 0n;
  if (kind === "#") {
    value = toks[i]!.value;
    i++;
    if (value % 100n === 0n && value >= 100n && value < 1000n && toks[i]?.kind === "h") { // 5 yüz
      i++;
      value *= 100n;
    }
    const half = value % 100n !== 0n;
    if (!half && toks[i]?.kind === "b") return [value + 50n, i + 1, true];
    return [value, i, half];
  }
  if (kind === "h") {
    value = 100n;
    i++;
  } else if (kind === "d" && toks[i + 1]?.kind === "h") {
    value = toks[i]!.value * 100n;
    i += 2;
  }
  if (toks[i]?.kind === "t") value += toks[i++]!.value;
  if (toks[i]?.kind === "d") value += toks[i++]!.value;
  value *= 100n;
  if (i > start && toks[i]?.kind === "b") return [value + 50n, i + 1, true];
  return [value, i, false];
}

/** En uzun sayıyı okur: [yüzde bir cinsinden değer, sonraki konum]. */
function readNumber(toks: Token[], start: number): [bigint, number] | null {
  let i = start;
  if (toks[i]?.kind === "z") return [0n, i + 1];
  let total = 0n;
  let last = LIMIT;
  while (i < toks.length) {
    const digits = toks[i]!.kind === "#";
    const [read, j, half] = group(toks, i);
    let value = read;
    if (toks[j]?.kind === "s") {
      const scale = toks[j]!.value;
      if (j === i) {
        if (scale !== 1000n) return null; // "milyon" tek başına yazılmaz, "bin" yazılır
        value = 100n;
      } else if (value <= 0n || value >= 100000n) return null;
      if (scale >= last) return null;
      total += value * scale;
      last = scale;
      i = j + 1;
      if (half) break; // "iki buçuk milyon" sayının sonudur
      continue;
    }
    if (j === i) break;
    if (digits && start !== i && (value >= 100000n || value === 0n)) return null;
    total += value;
    i = j;
    break;
  }
  return i === start ? null : [total, i];
}

function checkCurrency(tok: Token, currency: string, text: string): void {
  const codes = (tok.kind === "m" ? MAIN : tok.kind === "n" ? NATION : SUB).get(tok.word)!;
  if (!codes.includes(currency)) {
    throw new RangeError(`Metindeki para birimi istenen para birimiyle (${currency}) uyuşmuyor: ${JSON.stringify(text)}`);
  }
}

/** Yüzde bir cinsinden değer. currency null ise para birimi kabul edilmez. */
function parse(text: string, toks: Token[], currency: string | null): bigint {
  let i = 0;
  if (toks[i]?.kind === "q") i++;
  const negative = toks[i]?.kind === "-";
  if (negative) i++;
  const r = readNumber(toks, i) ?? fail(text);
  let value = r[0];
  i = r[1];
  if (value >= LIMIT * 100n) throw new RangeError("Sayı desteklenen aralığın dışında (|n| < 10^21)");
  if (currency !== null && i < toks.length) {
    if (toks[i]!.kind === "c") {
      checkCurrency(toks[i]!, currency, text);
      if (value % 100n) fail(text);
      value /= 100n;
      i++;
    } else {
      if (toks[i]!.kind === "n") checkCurrency(toks[i++]!, currency, text);
      if (toks[i]?.kind !== "m") fail(text);
      checkCurrency(toks[i++]!, currency, text);
      if (i < toks.length) {
        if (toks[i]!.kind === "v") i++;
        const s = readNumber(toks, i);
        if (!s || value % 100n) fail(text);
        const sub = s[0];
        i = s[1];
        if (sub % 100n || sub >= 10000n || toks[i]?.kind !== "c") fail(text);
        checkCurrency(toks[i++]!, currency, text);
        value += sub / 100n;
      }
    }
  }
  if (i !== toks.length) fail(text);
  return negative ? -value : value;
}

function integer(text: string, toks: Token[]): bigint {
  const value = parse(text, toks, null);
  if (value % 100n) throw new RangeError(`Tam sayı değil: ${JSON.stringify(text)}`);
  return value / 100n;
}

function amount(text: string, toks: Token[], currency: string): string {
  const value = parse(text, toks, currency);
  const a = value < 0n ? -value : value;
  return `${value < 0n ? "-" : ""}${a / 100n}.${String(a % 100n).padStart(2, "0")}`;
}

/**
 * Yazıyla yazılmış tam sayıyı rakama çevirir. `"bin iki yüz otuz dört" -> 1234`
 *
 * Bitişik (`"yüzyirmiüç"`), Türkçe karaktersiz (`"uc yuz"`) ve karışık (`"3 milyon 200 bin"`,
 * `"iki buçuk milyon"`, `"1,5 milyon"`) yazımlar da anlaşılır. Sayı olmayan ya da kurala uymayan metin
 * `RangeError` verir. Sonuç 2^53'ten büyükse `bigint` döner.
 */
export function wordsToNumber(text: string): number | bigint {
  const v = integer(text, tokens(text));
  const n = Number(v);
  return Number.isSafeInteger(n) ? n : v;
}

export function currencyCode(currency: string): string {
  const code = currency.toUpperCase();
  if (!Object.prototype.hasOwnProperty.call(CURRENCIES, code)) {
    throw new RangeError(`Bilinmeyen para birimi: ${JSON.stringify(currency)}. Desteklenen: ${Object.keys(CURRENCIES).join(", ")}`);
  }
  return code;
}

/**
 * Yazıyla yazılmış tutarı sayıya çevirir. `"yüz lira elli kuruş" -> "100.50"`
 *
 * Kuruş kaybı olmaması için metin döner. `"Yalnız yüz TL"`, `"üç buçuk lira"`, `"5 bin lira"` da olur.
 * Başka bir para birimi yazıyorsa hata verir.
 */
export function wordsToAmount(text: string, currency = "TRY"): string {
  return amount(text, tokens(text), currencyCode(currency));
}

/** Dataset işlemi: para birimi varsa tutar ("100.50"), yoksa tam sayı ("1234"). */
export function toNumberText(text: string, currency = "TRY"): string {
  const toks = tokens(text);
  if (toks.some((t) => "mcn".includes(t.kind))) return amount(text, toks, currency);
  return String(integer(text, toks));
}
