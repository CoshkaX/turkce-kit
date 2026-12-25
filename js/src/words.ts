/**
 * Kelimelere bölme ve gereksiz kelimeleri (stopword) ayıklama.
 * Python sürümüyle (_words.py) birebir aynı mantıkla yazılmıştır.
 */
import { lower } from "./case.js";
import { tokenize } from "./morph.js";
import { toAscii } from "./text.js";

/** Olumsuzluk bildirenler (değil, yok, hiç) ve "var" bilerek yoktur: çıkarılırsa cümlenin anlamı ters döner. */
export const STOPWORDS: ReadonlySet<string> = new Set(
  ("acaba ama ancak artık aslında az bana bazen bazı bazıları belki ben benden beni benim beri "
    + "bile bir biraz biri birkaç birçok birşey biz bizden bize bizi bizim bu buna bunda bundan "
    + "bunlar bunları bunların bunu bunun burada böyle böylece da daha de defa diye diğer dolayı en "
    + "fakat falan filan gibi göre hala hangi hatta hem henüz hep hepsi her herhangi herkes herkesin "
    + "hâlâ ile ise için işte kadar karşın kendi kendine kendini ki kim kime kimi kimse madem "
    + "mi mu mü mı nasıl ne neden nedenle nerde nerede nereye neyse niye niçin o olan "
    + "olarak ona ondan onlar onlardan onları onların onu onun orada oysa pek rağmen sadece sanki sen "
    + "senden seni senin siz sizden size sizi sizin sonra tabii tüm ve veya ya yani yine "
    + "yoksa zaten zira çok çünkü öyle üzere şayet şey şeyi şeyler şimdi şu şuna şunda şundan "
    + "şunlar şunu şunun şöyle").split(" "),
);
// Türkçe karaktersiz yazılmış biçimler de atılır (icin, cok); "su", "iste", "sunu" gibi başka kelime olanlar hariç.
const NOT_ASCII = new Set("su suna sunda sundan sunu sunun iste".split(" "));
const ASCII = new Set([...STOPWORDS].map(toAscii).filter((w) => !NOT_ASCII.has(w)));

/** Metni kelimelerine böler, noktalamayı atar. `"Ankara'ya gittik, 2 gün kaldık." -> ["Ankara'ya", "gittik", "2", "gün", "kaldık"]` */
export function words(text: string): string[] {
  return tokenize(text).filter(([kind]) => kind !== "punct").map(([, tok]) => tok);
}

/**
 * Gereksiz kelimeleri ve noktalamayı atar. `"Bu kitap çok güzel ve ucuz." -> "kitap güzel ucuz"`
 *
 * "değil", "yok", "hiç" gibi olumsuzluk bildiren kelimeler korunur. Kendi listenizi `stopwords` ile verin.
 */
export function removeStopwords(text: string, stopwords?: Iterable<string>): string {
  const own = stopwords ? new Set([...stopwords].map(lower)) : null;
  return words(text).filter((w) => {
    const l = lower(w);
    return own ? !own.has(l) : !STOPWORDS.has(l) && !ASCII.has(l);
  }).join(" ");
}
