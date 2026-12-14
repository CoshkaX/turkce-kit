/**
 * Türkçe heceleme: "kitaplarımız" -> ki-tap-la-rı-mız.
 *
 * Kurallar: her hecede bir ünlü bulunur. İki ünlü arasında
 * - ünsüz yoksa ünlüler ayrılır (sa-at, ai-le),
 * - bir ünsüz varsa sonraki heceye geçer (ki-tap),
 * - iki ünsüz varsa araya girilir (kar-deş),
 * - üç ya da daha fazla ünsüz varsa son ünsüz sonraki heceye geçer (Türk-çe); son iki ünsüz yabancı
 *   kökenli kelimelerdeki bir başlangıç kümesiyse (tr, pr, kr, bl...) ikisi birlikte geçer (kon-trol, e-lek-trik).
 *
 * Bu modül Python sürümüyle (python/src/turkce_kit/_syllable.py) birebir aynı mantıkla yazılmıştır.
 */
import { lower } from "./case.js";
import { wordSpanList } from "./morph.js";

const VOWELS = new Set(Array.from("aeıioöuüâîû"));
const ONSETS = new Set(["tr", "pr", "kr", "br", "dr", "gr", "fr", "pl", "bl", "kl", "fl", "gl"]);
const APOSTROPHES = new Set(["'", "’", "‘", "ʼ"]);

/**
 * Kelimeyi hecelerine ayırır. `"kitaplarımız" -> ["ki", "tap", "la", "rı", "mız"]`
 * Kesme işareti önceki hecede kalır: `"Ankara'ya" -> ["An", "ka", "ra'", "ya"]`.
 * Ünlüsü olmayan (THY) ya da harf dışı karakter içeren parçalar bölünmez.
 */
export function syllables(word: string): string[] {
  if (!word) return [];
  const chars = Array.from(word);
  const letters = chars.filter((c) => !APOSTROPHES.has(c));
  if (!letters.every((c) => /\p{L}/u.test(c))) return [word];
  const low = letters.map((c) => Array.from(lower(c))[0] ?? c);
  const vowels: number[] = [];
  low.forEach((c, i) => {
    if (VOWELS.has(c)) vowels.push(i);
  });
  if (vowels.length < 2) return [word];
  const cuts: number[] = [];
  for (let k = 0; k + 1 < vowels.length; k++) {
    const v1 = vowels[k]!;
    const v2 = vowels[k + 1]!;
    const n = v2 - v1 - 1;
    if (n === 0) cuts.push(v2);
    else if (n <= 2) cuts.push(v2 - 1);
    else if (ONSETS.has(low.slice(v2 - 2, v2).join(""))) cuts.push(v2 - 2);
    else cuts.push(v2 - 1);
  }
  // Harf konumlarını özgün kelimedeki konumlara çevir (kesme işaretleri önceki hecede kalır)
  const positions: number[] = [];
  chars.forEach((c, i) => {
    if (!APOSTROPHES.has(c)) positions.push(i);
  });
  const parts: string[] = [];
  let start = 0;
  for (const cut of cuts) {
    const end = positions[cut]!;
    parts.push(chars.slice(start, end).join(""));
    start = end;
  }
  parts.push(chars.slice(start).join(""));
  return parts;
}

/** Metindeki her kelimeyi hecelerine ayırır; boşluk ve noktalama korunur. `"Kitaplarımızı okuduk." -> "Ki-tap-la-rı-mı-zı o-ku-duk."` */
export function hyphenate(text: string, separator = "-"): string {
  const ch = Array.from(text);
  let out = "";
  let last = 0;
  for (const [start, end] of wordSpanList(ch)) {
    out += ch.slice(last, start).join("") + syllables(ch.slice(start, end).join("")).join(separator);
    last = end;
  }
  return out + ch.slice(last).join("");
}
