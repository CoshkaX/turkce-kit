/**
 * Metin temizleme: Unicode biçimi, kesme işareti, tırnak, boşluk; isteğe bağlı URL, kullanıcı adı, emoji.
 * Python sürümüyle (_clean.py) birebir aynı mantıkla yazılmıştır.
 */
import { NEWLINES, SPACES } from "./chars.js";

const LETTER = "A-Za-z\\u00aa-\\u02af\\u0370-\\u03ff\\u0400-\\u052f";
// Görünmeyen karakterler: sıfır genişlikli boşluk, BOM, yumuşak tire, yön işaretleri
const INVISIBLE = /[\u00ad\u061c\u180e\u200b\u200c\u200e\u200f\u202a-\u202e\u2060-\u2064\u2066-\u206f\ufeff]/g;
const JOINER = new RegExp(`(?<=[${LETTER}])\\u200d`, "g");
const CONTROL = /[\x00-\x08\x0e-\x1b\x7f-\x84\x86-\x9f]/g;
const APOSTROPHE = /[’‘ʼ‛]/g;
const ACCENT_APOSTROPHE = new RegExp(`(?<=[${LETTER}0-9])[´\`](?=[${LETTER}])`, "g");
const QUOTE = /[“”„‟«»]/g;
const SPACE_RUN = new RegExp(`[${SPACES}]+`, "g");
const LINE_BREAK = new RegExp(`\\r\\n|[${NEWLINES}]`, "g");

const TAIL = "(?:'[A-Za-zçğıöşüÇĞİÖŞÜâîû]+)?"; // adrese gelen ek de silinir: site.com'dan
const URL_RE = new RegExp(
  `(?<![A-Za-z0-9])(?:[Hh][Tt][Tt][Pp][Ss]?://|[Ww][Ww][Ww]\\.)[^ \\n<>"']*[^ \\n<>"'.,;:!?…)\\]}]${TAIL}`, "g");
const MENTION = new RegExp(`(?<![A-Za-z0-9._%+@/-])@[A-Za-z0-9_]+(?:\\.[A-Za-z0-9_]+)*(?![A-Za-z0-9_@])${TAIL}`, "g");
const PICTO = "\\u231a\\u231b\\u2328\\u23cf\\u23e9-\\u23f3\\u23f8-\\u23fa\\u2600-\\u2775\\u2794-\\u27bf\\u2b05-\\u2b07"
  + "\\u2b1b\\u2b1c\\u2b50\\u2b55\\u{1f000}-\\u{1faff}";
const EMOJI = new RegExp(
  "(?:[0-9#*]\\ufe0f?\\u20e3|[\\u00a9\\u00ae\\u203c\\u2049\\u2122\\u2139\\u2190-\\u21ff\\u24c2\\u25a0-\\u25ff\\u2934\\u2935"
  + `\\u3030\\u303d\\u3297\\u3299]\\ufe0f|[${PICTO}])[${PICTO}\\ufe0e\\ufe0f\\u200d\\u20e3\\u{e0020}-\\u{e007f}]*`, "gu");

export interface CleanOptions {
  /** `http(s)://` ve `www.` ile başlayan adresleri siler (`site.com'dan` gibi ekiyle birlikte). */
  urls?: boolean;
  /** `@kullanıcı` adlarını siler; e-posta adreslerine dokunmaz. */
  mentions?: boolean;
  /** Emojileri siler. */
  emojis?: boolean;
  /** Satır sonlarını boşluğa çevirir. */
  singleLine?: boolean;
}

/** Harf + ayrı işaret biçimindeki yazımları tek harfe çevirir (NFC). */
function compose(text: string): string {
  // "İ".toLowerCase() "i" + U+0307 üretir; NFC bunu birleştirmez.
  return text.normalize("NFC").replace(/[iı]\u0307/g, "i");
}

/**
 * Metni düzene sokar. `"  Ankara’ya   gittik “dün” " -> "Ankara'ya gittik \"dün\""`
 *
 * Her zaman: harfler tek Unicode biçimine getirilir (NFC), kesme işaretleri `'` ve tırnaklar `"`
 * olur, görünmeyen karakterler silinir, fazla boşluklar teke iner. Satırlar ve paragraflar korunur.
 */
export function cleanText(text: string, options: CleanOptions = {}): string {
  let s = compose(text.replace(INVISIBLE, "").replace(CONTROL, ""));
  s = s.replace(JOINER, "").replace(APOSTROPHE, "'").replace(QUOTE, '"').replace(ACCENT_APOSTROPHE, "'");
  s = s.replace(LINE_BREAK, "\n").replace(SPACE_RUN, " ");
  if (options.urls) s = s.replace(URL_RE, " ");
  if (options.mentions) s = s.replace(MENTION, " ");
  if (options.emojis) s = s.replace(EMOJI, " ");
  if (options.singleLine) return s.split(/[ \n]+/).filter(Boolean).join(" ");
  return s.split("\n").map((line) => line.split(" ").filter(Boolean).join(" ")).join("\n")
    .replace(/\n{3,}/g, "\n\n").replace(/^\n+|\n+$/g, "");
}
