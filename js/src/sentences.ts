/**
 * Metni cümlelere bölme. Python sürümüyle (_sentences.py) birebir aynı mantıkla yazılmıştır.
 */
import { lower } from "./case.js";
import { NEWLINES, isDigit, isLetter, isLetters, isLower, isUpper, isWs, trimWs } from "./chars.js";

const END = ".!?…";
const CLOSE = "\"'”’»)]}";
const OPEN = "\"'“‘„«([{";
const LINE = new RegExp(`[${NEWLINES}]+`);
const DIGITS = /^[0-9]+$/;
const ROMAN = /^[IVXLCDM]+$/;
const set = (s: string) => new Set(s.split(" "));

// Ardından her zaman ad, sayı ya da açıklama gelen kısaltmalar: cümle bitirmezler.
const ABBR = set("alb apt arş aş bkz blv bnb bulv bşk cad cd doç dr dt ecz hz korg krş ltd mah mh mim mr mrs ms müh no nr prof psk sk tel tuğg tümg tğm uzm vet yb yrd yy yzb çev örn öğr ütğm şti");
// Küçük harfle yazıldığında başka bir kelime ya da ölçü birimi olanlar yalnızca büyük harfle başlarsa kısaltmadır.
const ABBR_CAP = set("av ed gen gör haz jr mad md op org sf sn sok st yay ör");
// Cümle sonunda da bulunabilenler: yalnızca küçük harf gelirse cümle sürer.
const ABBR_END = set("ad bl cm dk g gr kg km lt m m.s m.ö mg ml mm s sa sn t vb vd vs yy");
// "geldi.Sonra" gibi boşluğu unutulmuş cümlelerde alan adı ve dosya uzantıları bölünmez.
const NOT_GLUED = set("ai app biz co com csv dev doc docx edu gov html info io jpg js net org pdf png py tr ts txt xls xlsx");

/** Metin küçük harfle başlıyorsa yazan büyük/küçük harfe dikkat etmiyor demektir. */
function isInformal(text: string): boolean {
  for (const ch of text) {
    if (isLower(ch)) return true;
    if (isUpper(ch)) return false;
  }
  return false;
}

/**
 * Metni cümlelere böler. `"Dr. Ali geldi. 3. sınıfı gördü." -> ["Dr. Ali geldi.", "3. sınıfı gördü."]`
 *
 * - Kısaltmalar (Dr., vb., T.C.), sıra sayıları (3. sınıf, II. Murat), tutarlar (1.250,50) ve
 *   alan adları (site.com) bölünmez.
 * - Satır sonu da cümle sonu sayılır.
 * - Baştan sona küçük harfle yazılmış yorumlarda noktadan sonra küçük harf gelse de bölünür.
 */
export function splitSentences(text: string): string[] {
  const informal = isInformal(text);
  const out: string[] = [];
  for (const line of text.split(LINE)) splitLine(Array.from(line), informal, out);
  return out;
}

function splitLine(line: string[], informal: boolean, out: string[]): void {
  const add = (piece: string) => {
    const p = trimWs(piece);
    if (p) out.push(p);
  };
  const n = line.length;
  let start = 0;
  let i = 0;
  let nxt = 0; // noktalamadan sonraki ilk harf ya da rakam (yalnızca ileri gider)
  while (i < n) {
    if (!END.includes(line[i]!)) {
      i++;
      continue;
    }
    let j = i;
    while (j < n && END.includes(line[j]!)) j++;
    let k = j;
    while (k < n && CLOSE.includes(line[k]!)) k++;
    nxt = Math.max(nxt, k);
    let following = "";
    while (nxt < n) {
      if (isLetter(line[nxt]!) || isDigit(line[nxt]!)) {
        following = line[nxt]!;
        break;
      }
      nxt++;
    }
    if (!following) break; // geriye yalnızca noktalama ya da emoji kaldı: cümleye aittir
    const split = isWs(line[k]!) ? isBoundary(line, i, j, k, following, informal) : k === j && isGlued(line, start, i, j);
    if (split) {
      add(line.slice(start, k).join(""));
      start = k;
    }
    i = k;
  }
  add(line.slice(start).join(""));
}

function wordBefore(line: string[], i: number): string {
  let a = i;
  while (a > 0 && !isWs(line[a - 1]!) && !OPEN.includes(line[a - 1]!)) a--;
  return line.slice(a, i).join("");
}

function isDotted(word: string): boolean {
  const parts = word.split(".");
  return parts.length > 1 && parts.every((p) => isLetters(p) && [...p].length <= 3);
}

/** line[i:j] noktalama, line[k] boşluk, following sonraki ilk harf: burada cümle biter mi? */
function isBoundary(line: string[], i: number, j: number, k: number, following: string, informal: boolean): boolean {
  const low = isLower(following);
  const marks = line.slice(i, j).join("");
  if (low && (!informal || k > j)) return false;
  if (marks !== ".") return !(low && ".…".includes(marks[0]!)); // "ama... neyse"
  const word = wordBefore(line, i);
  const w = lower(word);
  const size = Array.from(word).length; // 𝐀 gibi harfler bir karakter sayılsın
  if (ABBR.has(w) || (ABBR_CAP.has(w) && word.slice(0, 1) !== w.slice(0, 1))) return false;
  if (low && ABBR_END.has(w)) return false;
  if (size === 1 && (isUpper(word) || (isLetter(word) && isDigit(following)))) return false; // M. Kemal, s. 45, d. 1950
  if (isDotted(word) && !ABBR_END.has(w)) return false; // T.C., A.Ş.
  if (DIGITS.test(word)) {
    // 3. sınıf, 19. Yüzyıl; ama "1990. Sonra", "0532 123 45 67. Arayın", "yüzde 20. Bu"
    return !low && (word.length > 2 || afterNumber(line, i - size));
  }
  if (size > 1 && ROMAN.test(word)) return false; // II. Abdülhamit
  return true;
}

/** line[a:] ile başlayan sayının önünde başka bir sayı ya da "yüzde", "saat" mi var? */
function afterNumber(line: string[], a: number): boolean {
  let e = a;
  while (e > 0 && isWs(line[e - 1]!)) e--;
  const before = wordBefore(line, e);
  return e < a && (isDigit(before.slice(-1)) || ["yüzde", "saat"].includes(lower(before)));
}

/** "geldi.Sonra gitti": noktadan sonra boşluk unutulmuş mu? */
function isGlued(line: string[], start: number, i: number, j: number): boolean {
  const n = line.length;
  if (j + 1 >= n || !isUpper(line[j]!) || !isLower(line[j + 1]!)) return false;
  let a = i;
  while (a > start && isLetter(line[a - 1]!)) a--;
  const word = line.slice(a, i).join("");
  if (i - a < (line[i] === "." ? 3 : 2) || !isLower(line[i - 1]!) || ABBR.has(lower(word))) return false;
  if (a > start && !isWs(line[a - 1]!) && !OPEN.includes(line[a - 1]!)) return false; // www.site.Com, ali@site.Com, a/b.Dosya
  let e = j;
  while (e < n && isLetter(line[e]!)) e++;
  return !NOT_GLUED.has(lower(line.slice(j, e).join(""))) && line[e] !== "@" && line[e] !== "/";
}
