import { upper } from "./case.js";

function asText(value: unknown): string {
  if (typeof value === "string") return value.trim();
  if (typeof value === "number" && Number.isSafeInteger(value)) return String(value);
  if (typeof value === "bigint") return value.toString();
  return "";
}

const mod10 = (n: number) => ((n % 10) + 10) % 10;

/**
 * T.C. Kimlik Numarasının algoritmaya uygun olup olmadığını kontrol eder.
 * Yalnızca matematiksel kontrol yapar; numaranın gerçekten birine ait olduğunu doğrulamaz.
 */
export function isValidTckn(value: string | number | bigint): boolean {
  const s = asText(value);
  if (!/^[1-9][0-9]{10}$/.test(s)) return false;
  const d = Array.from(s, Number);
  const odd = d[0]! + d[2]! + d[4]! + d[6]! + d[8]!;
  const even = d[1]! + d[3]! + d[5]! + d[7]!;
  if (mod10(odd * 7 - even) !== d[9]) return false;
  return d.slice(0, 10).reduce((a, b) => a + b, 0) % 10 === d[10];
}

/** 10 haneli Vergi Kimlik Numarasının algoritmaya uygun olup olmadığını kontrol eder. */
export function isValidVkn(value: string | number | bigint): boolean {
  const s = asText(value);
  if (!/^[0-9]{10}$/.test(s)) return false;
  let total = 0;
  for (let i = 0; i < 9; i++) {
    const t = (Number(s[i]) + 9 - i) % 10;
    total += t === 9 ? 9 : (t * 2 ** (9 - i)) % 9;
  }
  return (10 - (total % 10)) % 10 === Number(s[9]);
}

function cleanIban(value: unknown): string {
  return typeof value === "string" ? value.replace(/\s+/g, "").toUpperCase() : "";
}

/**
 * IBAN'ı mod-97 ile doğrular. Boşluklar ve küçük harf kabul edilir.
 * TR IBAN'ları için ayrıca uzunluk (26) ve biçim kontrolü yapılır.
 */
export function isValidIban(value: string): boolean {
  const s = cleanIban(value);
  if (!/^[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}$/.test(s)) return false;
  if (s.startsWith("TR") && !/^TR[0-9]{24}$/.test(s)) return false;
  const rearranged = s.slice(4) + s.slice(0, 4);
  let remainder = 0;
  for (const ch of rearranged) {
    for (const digit of parseInt(ch, 36).toString()) {
      remainder = (remainder * 10 + Number(digit)) % 97;
    }
  }
  return remainder === 1;
}

/** Geçerli IBAN'ı 4'erli gruplar halinde yazar, geçersizse `null` döner. */
export function formatIban(value: string): string | null {
  if (!isValidIban(value)) return null;
  return cleanIban(value).match(/.{1,4}/g)!.join(" ");
}

const PLATE = /^([0-9]{2})([A-Z]{1,3})([0-9]{2,5})$/;
const PLATE_LETTERS = /^[ABCDEFGHIJKLMNOPRSTUVYZ]+$/;
const PLATE_DIGITS: Record<number, [number, number]> = { 1: [4, 5], 2: [3, 4], 3: [2, 3] };

/**
 * Türk araç plakasını `"34 ABC 123"` biçimine getirir, geçersizse `null` döner.
 * Kurallar: il kodu 01-81; 1 harf + 4-5 rakam, 2 harf + 3-4 rakam veya 3 harf + 2-3 rakam.
 * Q, W, X ve Türkçe karakterler plakada kullanılmaz.
 */
export function normalizePlate(value: string): string | null {
  if (typeof value !== "string") return null;
  const s = upper(value).replace(/[\s\-]+/g, "").replace(/İ/g, "I");
  const m = PLATE.exec(s);
  if (!m) return null;
  const [, city, letters, digits] = m as unknown as [string, string, string, string];
  const cityNo = Number(city);
  if (cityNo < 1 || cityNo > 81) return null;
  if (!PLATE_LETTERS.test(letters)) return null;
  const [lo, hi] = PLATE_DIGITS[letters.length]!;
  if (digits.length < lo || digits.length > hi) return null;
  return `${city} ${letters} ${digits}`;
}

/** Plakanın Türk plaka kurallarına uyup uymadığını döndürür. */
export function isValidPlate(value: string): boolean {
  return normalizePlate(value) !== null;
}

/**
 * Türkiye telefon numarasını E.164 biçimine (`+905321234567`) getirir, geçersizse `null` döner.
 * Ulusal numaranın 2, 3, 4, 5 veya 8 ile başlaması beklenir (sabit hat, GSM, 850 vb.).
 */
export function normalizePhone(value: string): string | null {
  if (typeof value !== "string") return null;
  let digits = value.replace(/[^0-9]/g, "");
  if (digits.startsWith("0090")) digits = digits.slice(2);
  let national: string;
  if (digits.length === 12 && digits.startsWith("90")) national = digits.slice(2);
  else if (digits.length === 11 && digits.startsWith("0")) national = digits.slice(1);
  else if (digits.length === 10) national = digits;
  else return null;
  if (!"23458".includes(national[0]!)) return null;
  return "+90" + national;
}

/** Telefon numarasının geçerli bir Türkiye numarası olup olmadığını döndürür. */
export function isValidPhone(value: string): boolean {
  return normalizePhone(value) !== null;
}
