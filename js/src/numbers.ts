export const ONES = ["", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz"];
export const TENS = ["", "on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan"];
export const SCALES = ["", "bin", "milyon", "milyar", "trilyon", "katrilyon", "kentilyon"];
export const LIMIT = 10n ** BigInt(3 * SCALES.length); // 10^21

export const CURRENCIES: Readonly<Record<string, readonly [string, string]>> = Object.freeze({
  TRY: ["lira", "kuruş"],
  USD: ["dolar", "sent"],
  EUR: ["avro", "sent"],
  GBP: ["sterlin", "peni"],
});

function underThousand(n: number): string[] {
  const words: string[] = [];
  const hundreds = Math.floor(n / 100);
  const rest = n % 100;
  if (hundreds) {
    if (hundreds > 1) words.push(ONES[hundreds]!);
    words.push("yüz");
  }
  const tens = Math.floor(rest / 10);
  const ones = rest % 10;
  if (tens) words.push(TENS[tens]!);
  if (ones) words.push(ONES[ones]!);
  return words;
}

/**
 * Tam sayıyı Türkçe yazıya çevirir. `1234 -> "bin iki yüz otuz dört"`
 *
 * Mutlak değeri 10^21'den küçük tam sayıları destekler (kentilyona kadar).
 * 2^53'ten büyük sayılar için `bigint` verin (`9007199254740993n`).
 */
export function numberToWords(value: number | bigint): string {
  let n: bigint;
  if (typeof value === "bigint") n = value;
  else if (typeof value === "number" && Number.isSafeInteger(value)) n = BigInt(value);
  else if (typeof value === "number" && Number.isInteger(value)) {
    throw new RangeError("2^53'ten büyük sayılar için bigint kullanın");
  } else throw new TypeError("numberToWords yalnızca tam sayı (number veya bigint) kabul eder");

  if ((n < 0n ? -n : n) >= LIMIT) throw new RangeError("Sayı desteklenen aralığın dışında (|n| < 10^21)");
  if (n === 0n) return "sıfır";
  if (n < 0n) return "eksi " + numberToWords(-n);

  const groups: number[] = [];
  while (n > 0n) {
    groups.push(Number(n % 1000n));
    n /= 1000n;
  }
  const words: string[] = [];
  for (let i = groups.length - 1; i >= 0; i--) {
    const group = groups[i]!;
    if (!group) continue;
    if (i === 1 && group === 1) {
      words.push("bin"); // "bir bin" değil, "bin"
      continue;
    }
    words.push(...underThousand(group));
    if (i) words.push(SCALES[i]!);
  }
  return words.join(" ");
}

const GROUPED = /^[0-9]{1,3}(\.[0-9]{3})+$|^[0-9]{1,3}(,[0-9]{3})+$/;

interface ParsedAmount {
  negative: boolean;
  intDigits: string;
  fracDigits: string;
}

function invalid(text: unknown): never {
  throw new RangeError(`Geçersiz tutar: ${JSON.stringify(text)}`);
}

// Desteklenen en büyük tutar 21 basamaklı; çok uzun girdiler baştan reddedilir.
const MAX_AMOUNT_CHARS = 64;

// Tutarın başında ya da sonunda yazılabilen para birimi işaretleri: "100 TL", "₺1.250,50", "$5"
const MARKERS: Record<string, string[]> = {
  TRY: ["₺", "TL", "TRY", "LİRA", "LIRA"],
  USD: ["$", "USD", "DOLAR"],
  EUR: ["€", "EUR", "AVRO", "EURO"],
  GBP: ["£", "GBP", "STERLİN", "STERLIN"],
};
const escapeRe = (m: string) => m.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const MARKER_ALT = Object.values(MARKERS).flatMap((ms) => [...ms].sort((a, b) => b.length - a.length)).map(escapeRe).join("|");
const MARKER_RE = new RegExp(`^\\s*(${MARKER_ALT})?\\s*([\\s\\S]*?)\\s*(${MARKER_ALT})?\\s*$`, "i");
const upperTr = (s: string) => s.replace(/i/g, "İ").replace(/ı/g, "I").toUpperCase();

function stripMarker(text: string, currency: string): string {
  const m = MARKER_RE.exec(text);
  if (!m) return text;
  for (const mark of [m[1], m[3]]) {
    if (!mark) continue;
    const code = Object.keys(MARKERS).find((c) => MARKERS[c]!.includes(mark.toUpperCase()) || MARKERS[c]!.includes(upperTr(mark)))!;
    if (code !== currency) {
      throw new RangeError(`Tutardaki para birimi (${code}) istenen para birimiyle (${currency}) uyuşmuyor: ${JSON.stringify(text)}`);
    }
  }
  return m[2]!;
}

function parseAmountString(text: string, currency = "TRY"): ParsedAmount {
  if (text.length > MAX_AMOUNT_CHARS) throw new RangeError("Tutar metni çok uzun");
  let s = stripMarker(text, currency).trim().replace(/[ \u00a0\u202f]/g, "");
  let negative = false;
  if (s && "+-".includes(s[0]!)) {
    negative = s[0] === "-";
    s = s.slice(1);
  }
  if (!s || !/^[0-9.,]+$/.test(s)) invalid(text);

  const lastDot = s.lastIndexOf(".");
  const lastComma = s.lastIndexOf(",");
  const count = (ch: string) => s.split(ch).length - 1;
  let decSep: string | null;
  if (lastDot >= 0 && lastComma >= 0) decSep = lastDot > lastComma ? "." : ",";
  else if (lastComma >= 0) decSep = count(",") === 1 ? "," : null;
  else if (lastDot >= 0) decSep = count(".") === 1 ? "." : null;
  else decSep = null;

  let intPart = s;
  let fracPart = "";
  if (decSep) {
    const at = s.lastIndexOf(decSep);
    intPart = s.slice(0, at);
    fracPart = s.slice(at + 1);
    if (!/^[0-9]+$/.test(fracPart)) invalid(text);
  }
  if (!/^[0-9]+$/.test(intPart)) {
    if (!GROUPED.test(intPart) || (decSep && intPart.includes(decSep))) invalid(text);
    intPart = intPart.replace(/[.,]/g, "");
  }
  return { negative, intDigits: intPart, fracDigits: fracPart };
}

function parseAmountNumber(value: number): ParsedAmount {
  if (!Number.isFinite(value)) invalid(value);
  // En kısa ondalık gösterimi kullanılır (Python'daki repr(float) ile aynı).
  const m = /^(-?)([0-9]+)(?:\.([0-9]+))?(?:e([+-][0-9]+))?$/.exec(String(value));
  if (!m) invalid(value);
  let digits = m[2]! + (m[3] ?? "");
  let point = m[2]!.length + Number(m[4] ?? 0);
  if (point < 0) {
    digits = "0".repeat(-point) + digits;
    point = 0;
  }
  if (point > digits.length) digits += "0".repeat(point - digits.length);
  return { negative: m[1] === "-", intDigits: digits.slice(0, point) || "0", fracDigits: digits.slice(point) };
}

/**
 * Para tutarını Türkçe yazıya çevirir (faturalardaki "yalnız ..." satırı için).
 * `"123,45" -> "yüz yirmi üç lira kırk beş kuruş"`
 *
 * - Metin girdide hem `1.234,56` (Türkçe) hem `1,234.56` biçimi anlaşılır.
 *   Tek ayraç varsa ondalık ayracı sayılır (`"1.000"` = bir lira; bin için `"1.000,00"` yazın).
 * - Başta ya da sonda para birimi yazılabilir: `"100 TL"`, `"₺1.250,50"`, `"$5"` (USD ile).
 * - Kuruşlar 2 basamağa yarım yukarı yuvarlanır.
 * - Kesin sonuç için `number` yerine metin verin.
 */
export function amountToWords(amount: string | number | bigint, currency = "TRY"): string {
  const code = String(currency).toUpperCase();
  const units = Object.prototype.hasOwnProperty.call(CURRENCIES, code) ? CURRENCIES[code] : undefined;
  if (!units) {
    throw new RangeError(`Bilinmeyen para birimi: ${JSON.stringify(currency)}. Desteklenen: ${Object.keys(CURRENCIES).join(", ")}`);
  }
  const [mainUnit, subUnit] = units;

  let parsed: ParsedAmount;
  if (typeof amount === "string") parsed = parseAmountString(amount, code);
  else if (typeof amount === "number") parsed = parseAmountNumber(amount);
  else if (typeof amount === "bigint") {
    parsed = { negative: amount < 0n, intDigits: (amount < 0n ? -amount : amount).toString(), fracDigits: "" };
  } else throw new TypeError("Geçersiz tutar türü");

  const frac = (parsed.fracDigits + "000").slice(0, 3);
  let cents = BigInt(parsed.intDigits) * 100n + BigInt(frac.slice(0, 2));
  if (Number(frac[2]) >= 5) cents += 1n; // yarım yukarı (sıfırdan uzağa)

  const whole = cents / 100n;
  const sub = cents % 100n;
  const parts: string[] = [];
  if (whole) parts.push(`${numberToWords(whole)} ${mainUnit}`);
  if (sub) parts.push(`${numberToWords(sub)} ${subUnit}`);
  if (!parts.length) return `sıfır ${mainUnit}`;
  return (parsed.negative ? "eksi " : "") + parts.join(" ");
}
