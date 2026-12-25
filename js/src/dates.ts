/**
 * Türkçe tarihleri okuma ve yazma. Python sürümüyle (_dates.py) birebir aynı mantıkla yazılmıştır.
 */
import { lower } from "./case.js";
import { WS, trimWs } from "./chars.js";
import { toAscii } from "./text.js";

const MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"];
const DAYS = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"];
const MONTH_NO = new Map<string, number>();
MONTHS.forEach((name, i) => {
  const key = toAscii(lower(name));
  MONTH_NO.set(key, i + 1);
  MONTH_NO.set(key.slice(0, 3), i + 1);
});
const DAY_NAMES = new Set(DAYS.map((d) => toAscii(lower(d))));

export type DateStyle = "iso" | "short" | "long" | "full";
export const DATE_STYLES: readonly DateStyle[] = ["iso", "short", "long", "full"];
const STYLES = new Map<string, DateStyle>([
  ["iso", "iso"], ["short", "short"], ["long", "long"], ["full", "full"],
  ["kisa", "short"], ["uzun", "long"], ["tam", "full"], ["gunlu", "full"],
]);

const TIME = "(?:[ t][0-9]{1,2}[:.][0-9]{2}(?:[:.][0-9]{2}(?:[.,][0-9]{1,9})?)?(?: ?z| ?[+-][0-9]{2}:?[0-9]{2})?)?";
const YMD = new RegExp(`^([0-9]{4})([-/.])([0-9]{1,2})\\2([0-9]{1,2})${TIME}$`);
const DMY = new RegExp(`^([0-9]{1,2})([-/.])([0-9]{1,2})\\2([0-9]{4})${TIME}$`);
const NAMED = new RegExp(`^([0-9]{1,2})[ .-]{0,2}([a-z]+)[ .,-]{0,2}([0-9]{4})${TIME}$`);
const WS_RUN = new RegExp(`[${WS}]+`, "g");

function monthDays(y: number, m: number): number {
  if (m === 2) return y % 4 === 0 && (y % 100 !== 0 || y % 400 === 0) ? 29 : 28;
  return [4, 6, 9, 11].includes(m) ? 30 : 31;
}

function parse(text: string): [number, number, number] | null {
  if (text.length > 80) return null;
  let s = toAscii(lower(text.normalize("NFC")));
  s = trimWs(s).replace(/\.+$/, "").replace(WS_RUN, " ").replace(/[’‘ʼ]/g, "'").replace(/'[a-z]+$/, "");
  let words = s.split(" ");
  if (words.length > 1) { // "Cuma, 25 Aralık 2026" / "25 Aralık 2026 Cuma"
    if (DAY_NAMES.has(words[0]!.replace(/,+$/, ""))) words = words.slice(1);
    else if (DAY_NAMES.has(words[words.length - 1]!.replace(/^[(),]+|[(),]+$/g, ""))) {
      words = words.slice(0, -1);
      words[words.length - 1] = words[words.length - 1]!.replace(/,+$/, "");
    }
    s = words.join(" ");
  }
  let y: number;
  let mo: number;
  let d: number;
  let m: RegExpExecArray | null;
  if ((m = YMD.exec(s))) [y, mo, d] = [Number(m[1]), Number(m[3]), Number(m[4])];
  else if ((m = DMY.exec(s))) [d, mo, y] = [Number(m[1]), Number(m[3]), Number(m[4])];
  else {
    m = NAMED.exec(s);
    if (!m || !MONTH_NO.has(m[2]!)) return null;
    [d, mo, y] = [Number(m[1]), MONTH_NO.get(m[2]!)!, Number(m[3])];
  }
  if (y < 1000 || mo < 1 || mo > 12 || d < 1 || d > monthDays(y, mo)) return null;
  return [y, mo, d];
}

const pad = (n: number, size = 2) => String(n).padStart(size, "0");
const iso = ([y, m, d]: [number, number, number]) => `${pad(y, 4)}-${pad(m)}-${pad(d)}`;

/**
 * Türkçe yazılmış tarihi `YYYY-AA-GG` biçimine çevirir; tarih değilse `null`.
 *
 * `"25 Aralık 2026"`, `"25 Ara 2026 Cuma"`, `"25.12.2026"`, `"25/12/2026 14:30"` -> `"2026-12-25"`
 *
 * Gün önce, ay sonra okunur (Türkiye'deki gibi). Saat varsa atılır. İki basamaklı yıl belirsiz
 * olduğu için kabul edilmez.
 */
export function parseDate(text: string): string | null {
  const r = parse(text);
  return r && iso(r);
}

/** 0 = Pazartesi (Sakamoto yöntemi). */
function weekday(y: number, m: number, d: number): number {
  const t = [0, 3, 2, 5, 0, 3, 5, 1, 4, 6, 2, 4];
  const yy = m < 3 ? y - 1 : y;
  return (yy + Math.floor(yy / 4) - Math.floor(yy / 100) + Math.floor(yy / 400) + t[m - 1]! + d + 6) % 7;
}

export function dateStyle(style: string): DateStyle {
  const key = STYLES.get(toAscii(lower(style.trim())));
  if (!key) {
    throw new RangeError(`Bilinmeyen tarih biçimi: ${JSON.stringify(style)}. Desteklenenler: iso, short (kısa), long (uzun), full (tam)`);
  }
  return key;
}

/**
 * Tarihi istenen biçimde yazar; tarih değilse `null`. `"2026-12-25" -> "25 Aralık 2026"`
 *
 * Biçimler: `"long"` (uzun) 25 Aralık 2026, `"full"` (tam) 25 Aralık 2026 Cuma,
 * `"short"` (kısa) 25.12.2026, `"iso"` 2026-12-25.
 */
export function formatDate(text: string, style: DateStyle | (string & {}) = "long"): string | null {
  const key = dateStyle(style);
  const r = parse(text);
  if (!r) return null;
  const [y, m, d] = r;
  if (key === "iso") return iso(r);
  if (key === "short") return `${pad(d)}.${pad(m)}.${pad(y, 4)}`;
  const out = `${d} ${MONTHS[m - 1]} ${y}`;
  return key === "full" ? `${out} ${DAYS[weekday(y, m, d)]}` : out;
}
