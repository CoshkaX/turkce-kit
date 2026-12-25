/**
 * Yeni metin modüllerinin ortak karakter sınıfları.
 *
 * Python ile JavaScript'in "boşluk" tanımları birbirinden farklıdır (ör. U+0085, U+FEFF); iki sürümün
 * aynı sonucu vermesi için sınıflar burada açıkça yazılır. python/src/turkce_kit/_chars.py ile aynıdır.
 */
export const NEWLINES = "\\n\\r\\v\\f\\x1c\\x1d\\x1e\\x85\\u2028\\u2029";
export const SPACES = " \\t\\x1f\\xa0\\u1680\\u2000-\\u200a\\u202f\\u205f\\u3000";
export const WS = NEWLINES + SPACES;

const WS_CHAR = new RegExp(`^[${WS}]$`);
const TRIM = new RegExp(`^[${WS}]+|[${WS}]+$`, "g");
const LETTER = /^\p{L}$/u;
const LETTERS = /^\p{L}+$/u;

export const isWs = (ch: string): boolean => WS_CHAR.test(ch);
export const trimWs = (s: string): string => s.replace(TRIM, "");
export const isLetter = (ch: string): boolean => LETTER.test(ch);
export const isLetters = (s: string): boolean => LETTERS.test(s);
export const isDigit = (ch: string): boolean => ch >= "0" && ch <= "9" && ch.length === 1;
export const isLower = (ch: string): boolean => ch !== ch.toUpperCase() && ch === ch.toLowerCase();
export const isUpper = (ch: string): boolean => ch !== ch.toLowerCase() && ch === ch.toUpperCase();
