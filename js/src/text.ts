import { lower } from "./case.js";

const TR_ASCII: Record<string, string> = {
  "ç": "c", "Ç": "C",
  "ğ": "g", "Ğ": "G",
  "ı": "i", "İ": "I",
  "ö": "o", "Ö": "O",
  "ş": "s", "Ş": "S",
  "ü": "u", "Ü": "U",
  "â": "a", "Â": "A",
  "î": "i", "Î": "I",
  "û": "u", "Û": "U",
};
const TR_CHARS = /[çÇğĞıİöÖşŞüÜâÂîÎûÛ]/g;

/**
 * Yalnızca Türkçe harfleri ASCII karşılıklarına çevirir, büyük/küçük harfi korur.
 * `"Çağrı Işık" -> "Cagri Isik"`. Diğer karakterlere dokunmaz.
 */
export function toAscii(text: string): string {
  return text.replace(TR_CHARS, (ch) => TR_ASCII[ch]!);
}

/** URL dostu kısa ad üretir. `"İstanbul'da Çok Güzel!" -> "istanbulda-cok-guzel"` */
export function slugify(text: string, separator = "-"): string {
  let s = toAscii(lower(text.replace(/['’‘ʼ]/g, "")));
  s = s.normalize("NFKD").replace(/\p{M}/gu, "");
  s = s.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  return s ? s.split(/\s+/).join(separator) : "";
}
