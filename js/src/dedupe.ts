/**
 * Tekrar eden metinleri bulma. Python sürümüyle (_dedupe.py) birebir aynı mantıkla yazılmıştır.
 */
import { lower } from "./case.js";
import { trimWs } from "./chars.js";
import { cleanText } from "./clean.js";
import { deasciify } from "./morph.js";

// Anlamı değiştirmeyen noktalama. %, +, #, $, & ve emojiler bilerek yoktur: "C++" ile "C", "%5" ile "5" farklıdır.
const PUNCT = /[.,;:!?…"()\[\]{}<>*_~|/\\•·–—]/g;
const DASH = /(?<=[^ ])-|-(?![0-9])/g; // "-5" eksi beştir, "e-posta" ile "e posta" aynıdır
const SMILEY = /(?<![^ ])[:;=]-?([()dp])(?![^ ])/g;
const SMILEY_MARK: Record<string, string> = { ")": "\x01", "(": "\x02", d: "\x03", p: "\x04" }; // noktalama atılırken kaybolmasın

/**
 * Aynı sayılacak metinler için aynı anahtarı üretir. `"Cok guzel"` ve `"Çok güzel!"` -> `"çok güzel"`
 *
 * Büyük/küçük harf, eksik Türkçe karakter, noktalama, kesme işareti ve boşluk farkları yok sayılır.
 * Emoji, gülen yüz, sayı ve kelime farkları korunur.
 */
export function dedupeKey(text: string): string {
  const s = cleanText(text, { singleLine: true });
  const k = lower(deasciify(s))
    .replace(SMILEY, (_m, c: string) => SMILEY_MARK[c]!)
    .replace(/[\ufe0e\ufe0f']/g, "")
    .replace(PUNCT, " ")
    .replace(DASH, " ")
    .split(" ").filter(Boolean).join(" ");
  return k || s;
}

/**
 * Listedeki tekrarları atar, ilk geçeni bırakır. `["Cok guzel", "Çok güzel!", "Kötü"] -> ["Cok guzel", "Kötü"]`
 *
 * `exact: true` yalnızca harfi harfine aynı metinleri tekrar sayar. Boş metinler tekrar sayılmaz.
 */
export function dropDuplicates(texts: Iterable<string>, options: { exact?: boolean } = {}): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const text of texts) {
    if (trimWs(text)) {
      const key = options.exact ? text : dedupeKey(text);
      if (seen.has(key)) continue;
      seen.add(key);
    }
    out.push(text);
  }
  return out;
}
