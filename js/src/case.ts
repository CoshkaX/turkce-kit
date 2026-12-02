/** Metni Türkçe kurallarıyla küçük harfe çevirir. `"IŞIK" -> "ışık"` */
export function lower(text: string): string {
  return text
    .replace(/İ/g, "i")
    .replace(/İ/g, "i")
    .replace(/I/g, "ı")
    .toLowerCase();
}

/** Metni Türkçe kurallarıyla büyük harfe çevirir. `"istanbul" -> "İSTANBUL"` */
export function upper(text: string): string {
  return text.replace(/i/g, "İ").replace(/ı/g, "I").toUpperCase();
}

const WORD_START = /(^|[\s\-])(\S)/gu;

/**
 * Her kelimenin ilk harfini büyütür, gerisini küçültür.
 * Kesme işaretinden sonra büyütmez (`"istanbul'da" -> "İstanbul'da"`),
 * kısa çizgiden sonra büyütür (`"ali-ihsan" -> "Ali-İhsan"`).
 */
export function title(text: string): string {
  return lower(text).replace(WORD_START, (_m, before: string, ch: string) => before + upper(ch));
}

/** İki metni Türkçe kurallarıyla büyük/küçük harf ayırt etmeden karşılaştırır. */
export function equalsIgnoreCase(a: string, b: string): boolean {
  return lower(a) === lower(b);
}
