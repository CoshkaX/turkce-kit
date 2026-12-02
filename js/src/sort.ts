import { lower } from "./case.js";

// Q, W, X Türk alfabesinde yok ama yabancı kelimeler için CLDR'deki yerlerine konur.
const ALPHABET = Array.from("abcçdefgğhıijklmnoöpqrsştuüvwxyz");
const LETTER_RANK = new Map<string, number>(ALPHABET.map((ch, i) => [ch, 100 + i]));
const ACCENT_FOLD: Record<string, string> = { "â": "a", "î": "i", "û": "u" };

export interface SortKey {
  primary: number[];
  case: number[];
  raw: number[];
}

function primaryOf(ch: string): number {
  const c = ACCENT_FOLD[ch] ?? ch;
  if (c >= "0" && c <= "9") return c.charCodeAt(0) - 48;
  const rank = LETTER_RANK.get(c);
  if (rank !== undefined) return rank;
  return 1000 + c.codePointAt(0)!;
}

/**
 * Sıralama anahtarı. Sıra: önce harfler (Türk alfabesi, â/î/û aksansız sayılır),
 * sonra küçük harf büyük harften önce gelir, en son karakter kodlarına bakılır.
 */
export function sortKey(text: string): SortKey {
  const chars = Array.from(text);
  // Karakter karakter küçültülür; böylece uzunluk değişmez ve Python sürümüyle birebir aynı olur.
  const low = chars.map((c) => Array.from(lower(c))[0] ?? c);
  return {
    primary: low.map(primaryOf),
    case: chars.map((c, i) => (c === low[i] ? 0 : 1)),
    raw: chars.map((c) => c.codePointAt(0)!),
  };
}

function compareArrays(a: number[], b: number[]): number {
  const n = Math.min(a.length, b.length);
  for (let i = 0; i < n; i++) {
    const x = a[i]!;
    const y = b[i]!;
    if (x !== y) return x < y ? -1 : 1;
  }
  return a.length === b.length ? 0 : a.length < b.length ? -1 : 1;
}

function compareKeys(a: SortKey, b: SortKey): number {
  return compareArrays(a.primary, b.primary) || compareArrays(a.case, b.case) || compareArrays(a.raw, b.raw);
}

/** `a` önce gelirse -1, eşitse 0, sonra gelirse 1 döner. `dizi.sort(compare)` ile kullanılabilir. */
export function compare(a: string, b: string): number {
  return compareKeys(sortKey(a), sortKey(b));
}

/** Metinleri Türk alfabesine göre sıralanmış yeni bir dizi olarak döndürür (girdiyi değiştirmez). */
export function sort(items: Iterable<string>, reverse = false): string[] {
  const keyed = Array.from(items, (s) => ({ s, k: sortKey(s) }));
  keyed.sort((x, y) => (reverse ? -1 : 1) * compareKeys(x.k, y.k));
  return keyed.map((x) => x.s);
}
