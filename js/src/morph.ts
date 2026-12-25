/**
 * Türkçe biçimbilim: kök bulma, eklere ayırma ve ek ekleme.
 *
 * Yöntem: kelimenin başındaki her olası kök sözlükte aranır; kalan kısım Türkçe ek sırası
 * (isim ve fiil çekimi) ve ses kurallarıyla (ünlü uyumu, ünsüz benzeşmesi/yumuşaması,
 * kaynaştırma harfleri) birebir üretilebiliyorsa aday çözüm olur. Adaylar arasından ek
 * maliyetleri ve kök sıklığına göre en olası olan seçilir. Sözlük: Zemberek-NLP (Apache 2.0).
 *
 * Bu modül Python sürümüyle (python/src/turkce_kit/_morph.py) birebir aynı mantıkla
 * yazılmıştır; birinde yapılan değişiklik diğerine de uygulanmalıdır.
 */
import { lower, upper } from "./case.js";
import { FORMS_TXT, LEXICON_TSV } from "./lexicon-data.js";
import { numberToWords } from "./numbers.js";

const VOWELS = "aeıioöuüâîû";
const FOLD: Record<string, string> = { "â": "a", "î": "i", "û": "u" };
const FRONT = new Set(Array.from("eiöü"));
const ROUNDED = new Set(Array.from("oöuü"));
const VOICELESS = new Set(Array.from("fstkçşhp"));
const SOFTEN: Record<string, string> = { p: "b", "ç": "c", t: "d", k: "ğ", g: "ğ" };

const own = (o: object, k: string) => Object.prototype.hasOwnProperty.call(o, k);
const isVowel = (ch: string): boolean => ch !== "" && VOWELS.includes(ch);
const fold = (text: string): string => Array.from(text, (c) => FOLD[c] ?? c).join("");
const hasVowel = (text: string): boolean => Array.from(text).some((c) => VOWELS.includes(c));

const ASCII_FROM = "çğıöşüâîûÇĞİÖŞÜÂÎÛ";
const ASCII_TO = "cgiosuaiuCGIOSUAIU";
/** Türkçe harfleri ASCII karşılıklarına indirir (uzunluk değişmez). */
const toAsciiFold = (text: string): string => {
  let out = "";
  for (const c of text) {
    const k = ASCII_FROM.indexOf(c);
    out += k >= 0 ? ASCII_TO[k] : c;
  }
  return out;
};

function lastVowel(text: string): string {
  for (let i = text.length - 1; i >= 0; i--) {
    const c = text[i]!;
    if (VOWELS.includes(c)) return FOLD[c] ?? c;
  }
  return "e";
}

// ---------------------------------------------------------------------------
// Sözlük
// ---------------------------------------------------------------------------

interface Entry {
  lemma: string;
  stem: string;
  pos: string; // N isim, A sıfat, D zarf, V fiil, P zamir, M sayı, X çekimsiz
  flags: string;
  rank: number; // en sık 10.000 kelimedeki sırası, yoksa 0
  order: number;
}

interface Variant {
  entry: Entry;
  kind: string; // base | cons | alt | narrow | ybuf | pron | compound
  folded: boolean; // şapkasız yazımla eşleşti (millî <- milli)
}

let LEXICON: Map<string, Variant[]> | null = null;
let BY_LEMMA: Map<string, Entry[]> | null = null;

function soften(stem: string): string | null {
  if (stem.endsWith("nk")) return stem.slice(0, -1) + "g";
  const last = stem.slice(-1);
  return last in SOFTEN ? stem.slice(0, -1) + SOFTEN[last] : null;
}

function harmonicI(text: string): string {
  const v = lastVowel(text);
  if (FRONT.has(v)) return ROUNDED.has(v) ? "ü" : "i";
  return ROUNDED.has(v) ? "u" : "ı";
}

function build(): void {
  const index = new Map<string, Variant[]>();
  const byLemma = new Map<string, Entry[]>();
  const push = <T>(m: Map<string, T[]>, key: string, value: T) => {
    const list = m.get(key);
    if (list) list.push(value);
    else m.set(key, [value]);
  };
  const add = (text: string, entry: Entry, kind: string) => {
    push(index, text, { entry, kind, folded: false });
    const folded = fold(text);
    if (folded !== text) push(index, folded, { entry, kind, folded: true });
  };

  let order = 0;
  for (const line of LEXICON_TSV.split("\n")) {
    if (!line || line[0] === "#") continue;
    const cols = [...line.split("\t"), "", "", "", ""];
    const e: Entry = { lemma: cols[0]!, stem: cols[1] || lower(cols[0]!), pos: cols[2]!, flags: cols[3]!, rank: Number(cols[4] || 0), order };
    order++;
    push(byLemma, lower(e.lemma), e);
    const { stem, flags, pos } = e;
    if (flags.includes("c")) {
      add(lower(e.lemma), e, "base");
      add(stem, e, "compound");
      continue;
    }
    add(stem, e, flags.includes("v") || flags.includes("d") || flags.includes("2") ? "cons" : "base");
    if (flags.includes("v")) {
      const soft = soften(stem);
      if (soft) add(soft, e, "alt");
    }
    if (flags.includes("d") && stem.length >= 3 && isVowel(stem[stem.length - 2]!)) {
      add(stem.slice(0, -2) + stem.slice(-1), e, "alt");
    }
    if (flags.includes("2")) add(stem + stem.slice(-1), e, "alt");
    if (pos === "V" && stem.length >= 2 && "ae".includes(stem.slice(-1))) {
      const head = stem.slice(0, -1);
      add(head + harmonicI(hasVowel(head) ? head : stem), e, "narrow");
    }
    if (pos === "V" && (stem === "de" || stem === "ye")) add(stem[0] + "i", e, "ybuf");
    if (pos === "P" && (stem === "o" || stem === "bu" || stem === "şu")) add(stem + "n", e, "pron");
    if (pos === "P" && stem === "birbiri") add("birbir", e, "compound");
    if (stem === "su" || stem === "ne") add(stem + "y", e, "alt");
  }
  LEXICON = index;
  BY_LEMMA = byLemma;
}

function lexicon(): Map<string, Variant[]> {
  if (!LEXICON) build();
  return LEXICON!;
}

function byLemma(): Map<string, Entry[]> {
  if (!BY_LEMMA) build();
  return BY_LEMMA!;
}

// ---------------------------------------------------------------------------
// Ek gerçekleştirme (ses kuralları)
// ---------------------------------------------------------------------------

const TOKEN = /\([ynsI]\)|[AIDCK]|[a-zçğıöşü]/g;
const TOKENS = new Map<string, string[]>();

function tokens(template: string): string[] {
  let t = TOKENS.get(template);
  if (!t) {
    t = template.match(TOKEN) ?? [];
    TOKENS.set(template, t);
  }
  return t;
}

/**
 * Ek kalıbını önceki metne göre gerçekleştirir. `("lAr", "ev") -> "ler"`
 *
 * Kalıp harfleri: `A` a/e, `I` ı/i/u/ü, `D` d/t, `C` c/ç, `K` k (ünlüden önce ğ),
 * `(y)`, `(n)`, `(s)` ünlüden sonra eklenen kaynaştırma harfleri, `(I)` ünsüzden sonra eklenen ünlü.
 */
export function realize(template: string, prev: string, inverse = false): string {
  let out = "";
  for (const tok of tokens(template)) {
    const ctx = prev + out;
    const last = ctx.slice(-1);
    if (tok === "(y)" || tok === "(n)" || tok === "(s)") {
      if (isVowel(last)) out += tok[1];
    } else if (tok === "(I)" || tok === "I" || tok === "A") {
      if (tok === "(I)" && (last === "" || isVowel(last))) continue;
      const v = lastVowel(ctx);
      const front = FRONT.has(v) || (inverse && !hasVowel(out));
      if (tok === "A") out += front ? "e" : "a";
      else {
        const rounded = ROUNDED.has(v);
        out += front ? (rounded ? "ü" : "i") : rounded ? "u" : "ı";
      }
    } else if (tok === "D") out += VOICELESS.has(last) ? "t" : "d";
    else if (tok === "C") out += VOICELESS.has(last) ? "ç" : "c";
    else if (tok === "K") out += "k";
    else out += tok;
  }
  return out;
}

// ---------------------------------------------------------------------------
// Ek sırası (morfotaktik) ve ek maliyetleri
// ---------------------------------------------------------------------------

interface M {
  name: string;
  template: string;
  next: string;
  cost: number;
  deriv: boolean;
}

// Ek maliyetleri: metinde ne kadar sık görüldüklerine göre (düşük = sık).
const COST: Record<string, number> = {
  pl: 0.8, p1sg: 1.0, p2sg: 2.0, p3sg: 0.7, p1pl: 1.0, p2pl: 1.6, p3pl: 0.9,
  acc: 0.9, dat: 0.9, loc: 0.9, abl: 0.9, gen: 1.0, ins: 1.0, equ: 2.0, ki: 1.2,
  a1sg: 0.5, a2sg: 0.7, a1pl: 0.5, a2pl: 0.7, a3pl: 0.5,
  past: 0.9, evid: 1.0, cond: 1.2, while: 1.3, cop: 1.0,
  fut: 1.0, prog: 0.9, prog2: 1.2, necess: 1.2, opt: 1.6, aor: 1.0,
  imp2sg: 1.6, imp2pl: 1.5, imp3pl: 1.8, part: 1.0, dik: 1.0, vn: 1.1, inf: 1.0, ken: 1.3,
  neg: 1.0, abil: 1.0, negabil: 1.0, negprog: 1.0, negabilprog: 1.0, aorneg: 1.0,
  ip: 1.1, arak: 1.1, inca: 1.1, ali: 1.2, madan: 1.1, dikce: 1.1, maksizin: 1.3,
  asiya: 1.5, a: 1.8,
  pass: 1.3, caus: 1.5, recip: 2.0,
  ness: 2.5, with: 2.5, without: 2.5, agt: 2.5, agtv: 2.5, vnis: 2.5, like: 2.5, rel: 2.5, dim: 2.5, become: 2.5, make: 2.5,
};
const NOMINAL_COPULA_COST = 1.5; // isimden sonra ek-fiil (evdeydi, öğretmenim) daha seyrek

const m = (name: string, template: string, next: string, deriv = false, cost?: number): M => ({
  name, template, next, cost: cost ?? COST[name]!, deriv,
});
const ms = (items: [string, string][], next: string, deriv = false, cost?: number): M[] =>
  items.map(([n, t]) => m(n, t, next, deriv, cost));

const CASES_Y: [string, string][] = [["acc", "(y)I"], ["dat", "(y)A"], ["loc", "DA"], ["abl", "DAn"], ["gen", "(n)In"], ["ins", "(y)lA"], ["equ", "CA"]];
const CASES_N: [string, string][] = [["acc", "nI"], ["dat", "nA"], ["loc", "nDA"], ["abl", "nDAn"], ["gen", "nIn"], ["ins", "(y)lA"], ["equ", "nCA"]];
const POSS: [string, string][] = [["p1sg", "(I)m"], ["p2sg", "(I)n"], ["p1pl", "(I)mIz"], ["p2pl", "(I)nIz"]];
const POSS3: [string, string][] = [["p3sg", "(s)I"], ["p3pl", "lArI"]];
const PERS_A: [string, string][] = [["a1sg", "(y)Im"], ["a2sg", "sIn"], ["a1pl", "(y)Iz"], ["a2pl", "sInIz"]];
const PERS_B: [string, string][] = [["a1sg", "m"], ["a2sg", "n"], ["a1pl", "k"], ["a2pl", "nIz"], ["a3pl", "lAr"]];
// -lI, -sIz, -CI, -IcI ile türeyen kelimeler (önemli, evsiz, kitapçı, okuyucu) tanınır ama sözlük
// kuralı gereği kendi başına kelimedir: lemma() bu türetmeleri soymaz ("önemlidir" -> "önemli").
const NOM_DERIV: [string, string][] = [["ness", "lIK"], ["dim", "CIK"], ["with", "lI"], ["without", "sIz"], ["agt", "CI"],
  ["like", "sI"], ["rel", "sAl"]];
const KEPT_DERIV = new Set(["with", "without", "agt", "agtv", "like", "rel"]);
const NOM_TO_VERB: [string, string][] = [["become", "lAş"], ["make", "lA"]];
const CONVERBS: [string, string][] = [["ip", "(y)Ip"], ["arak", "(y)ArAK"], ["inca", "(y)IncA"], ["ali", "(y)AlI"], ["madan", "mAdAn"],
  ["dikce", "DIKçA"], ["maksizin", "mAksIzIn"], ["asiya", "(y)AsIyA"], ["a", "(y)A"]];

const nominalCopula = (): M[] => {
  const c = NOMINAL_COPULA_COST;
  return [m("past", "(y)DI", "PERS_B", false, c), m("evid", "(y)mIş", "PERS_A", false, c),
    m("cond", "(y)sA", "PERS_B", false, c), m("while", "(y)ken", "END", false, c), m("cop", "DIr", "END", false, c)];
};
const nominalPerson = (): M[] => ms(PERS_A, "PERS_DIR", false, NOMINAL_COPULA_COST);
const verbalTail = (): M[] => [...ms(PERS_A, "PERS_DIR"), m("a3pl", "lAr", "A3PL"), m("past", "(y)DI", "PERS_B", false, 0.8),
  m("evid", "(y)mIş", "PERS_A", false, 0.8), m("cond", "(y)sA", "PERS_B", false, 0.9), m("cop", "DIr", "END", false, 0.9)];

const S: Record<string, M[]> = {};
S.END = [];
S.PERS_A = [...ms(PERS_A, "PERS_DIR"), m("a3pl", "lAr", "A3PL")];
S.PERS_DIR = [m("cop", "DIr", "END")];
S.A3PL = [m("cop", "DIr", "END"), m("past", "DI", "END"), m("evid", "mIş", "END"), m("cond", "sA", "END")];
S.PERS_B = ms(PERS_B, "END");
S.CASE = [m("ki", "ki", "KI"), ...nominalCopula()];
S.CASE_END = nominalCopula();
S.KI = [m("pl", "lAr", "PL"), ...ms(CASES_N, "CASE_END"), ...nominalCopula()];
S.NOM = [m("pl", "lAr", "PL"), ...ms(POSS, "POSS"), ...ms(POSS3, "POSS3"), ...ms(CASES_Y.slice(2, 5), "CASE"),
  ...ms([...CASES_Y.slice(0, 2), ...CASES_Y.slice(5)], "CASE_END"), ...nominalPerson(),
  m("a3pl", "lAr", "A3PL", false, NOMINAL_COPULA_COST), ...nominalCopula(), ...ms(NOM_DERIV, "NOM", true),
  ...ms(NOM_TO_VERB, "VERB", true)];
S.PL = [...ms(POSS, "POSS"), m("p3sg", "I", "POSS3"), ...ms(CASES_Y.slice(2, 5), "CASE"),
  ...ms([...CASES_Y.slice(0, 2), ...CASES_Y.slice(5)], "CASE_END"), ...nominalPerson(), ...nominalCopula()];
S.POSS = [...ms(CASES_Y.slice(2, 5), "CASE"), ...ms([...CASES_Y.slice(0, 2), ...CASES_Y.slice(5)], "CASE_END"),
  ...nominalPerson(), ...nominalCopula()];
S.POSS3 = [...ms(CASES_N.slice(2, 5), "CASE"), ...ms([...CASES_N.slice(0, 2), ...CASES_N.slice(5)], "CASE_END"), ...nominalCopula()];
S.COMPOUND = [m("pl", "lAr", "PL"), ...ms(POSS, "POSS"), ...ms(POSS3, "POSS3")];
S.ADV = [m("ki", "ki", "KI"), ...nominalCopula()];
S.PRED = [...ms(PERS_A, "PERS_DIR"), m("a3pl", "lAr", "A3PL"), ...nominalCopula()];
S.TAM = verbalTail();
S.TAM_KEN = [...verbalTail(), m("while", "(y)ken", "END")];
S.PAST = [...ms(PERS_B, "END"), m("cond", "(y)sA", "PERS_B"), m("past", "(y)DI", "PERS_B")];
S.COND = [...ms(PERS_B, "END"), m("past", "(y)DI", "PERS_B"), m("evid", "(y)mIş", "PERS_A")];
S.OPT = [...ms([["a1sg", "(y)Im"], ["a2sg", "sIn"], ["a1pl", "lIm"], ["a2pl", "sInIz"], ["a3pl", "lAr"]], "END"),
  m("past", "(y)DI", "PERS_B")];
S.FUT = [...S.TAM_KEN, m("pl", "lAr", "PL"), ...ms(POSS, "POSS"), ...ms(POSS3, "POSS3")];
S.PART = [m("pl", "lAr", "PL"), ...ms(POSS, "POSS"), ...ms(POSS3, "POSS3"), ...ms(CASES_Y, "CASE"), ...nominalCopula()];
S.DIK = [m("pl", "lAr", "DIK_PL"), ...ms(POSS, "POSS"), ...ms(POSS3, "POSS3"), ...ms(CASES_Y.slice(2, 4), "CASE_END")];
S.DIK_PL = [...ms(POSS, "POSS"), m("p3sg", "I", "POSS3"), ...ms(CASES_Y, "CASE_END")];
S.INF = [...ms(CASES_Y, "CASE_END"), ...nominalCopula()];

const FINITE: M[] = [
  m("past", "DI", "PAST"), m("evid", "mIş", "TAM"), m("fut", "(y)AcAK", "FUT"), m("prog", "(I)yor", "TAM"),
  m("prog2", "mAktA", "TAM"), m("necess", "mAlI", "TAM"), m("opt", "(y)A", "OPT"), m("cond", "sA", "COND"),
  m("imp2sg", "sIn", "END"), m("imp2pl", "(y)In", "END"), m("imp2pl", "(y)InIz", "END"),
  m("imp3pl", "sInlAr", "END"), m("part", "(y)An", "PART"), m("dik", "DIK", "DIK"), m("vn", "mA", "PART"),
  m("inf", "mAK", "INF"), m("ken", "(y)ken", "END"),
  ...ms(CONVERBS, "END"),
];
S.VERB = [...FINITE, m("aor", "AOR", "TAM_KEN"), m("neg", "mA", "NEG"), m("abil", "(y)Abil", "VERB2"),
  m("negabil", "(y)AmA", "NEG"), m("negprog", "mIyor", "TAM"), m("negabilprog", "(y)AmIyor", "TAM"),
  m("pass", "PASS", "VERB", true), m("caus", "CAUS", "VERB", true), m("recip", "Iş", "VERB", true),
  m("agtv", "(y)IcI", "NOM", true), m("vnis", "(y)Iş", "NOM", true)];
S.VERB2 = [...FINITE, m("aor", "Ir", "TAM_KEN"), m("neg", "mA", "NEG"), m("negprog", "mIyor", "TAM")];
S.NEG = [...FINITE.filter((x) => x.name !== "prog" && x.name !== "ken"),
  m("aorneg", "z", "AORNEG"), m("a1sg", "m", "END"), m("a1pl", "yIz", "END")];
S.AORNEG = [...ms([PERS_A[1]!, PERS_A[3]!], "PERS_DIR"), m("a3pl", "lAr", "A3PL"), m("past", "DI", "PERS_B"),
  m("evid", "mIş", "PERS_A"), m("cond", "sA", "PERS_B"), m("while", "ken", "END")];

// Bu durumlarda kelime bitemez: -DIK ortacı iyelik ister (geldiği), birleşik isim iyelik ister.
const NON_FINAL = new Set(["COMPOUND", "DIK", "DIK_PL"]);
const START: Record<string, string> = { N: "NOM", A: "NOM", P: "NOM", M: "NOM", V: "VERB", D: "ADV", X: "END" };
// Çekimsiz sınıfta olup kişi ve ek-fiil alabilen kelimeler: değilim, değildi, değilse
const START_LEMMA: Record<string, string> = { "değil": "PRED" };
const startState = (e: Entry, kind: string): string =>
  kind === "compound" ? "COMPOUND" : own(START_LEMMA, e.lemma) ? START_LEMMA[e.lemma]! : START[e.pos]!;
// Sözlükte ayrı kelime olarak geçen çekimli biçimleri (içinde, olur, gelen...) çözmek için.
const LEXICALIZED_VERBAL = new Set(["past", "prog", "aor", "fut", "evid", "part", "inf", "vn", "dik", "aorneg", "necess"]);
const LEXICALIZED_PENALTY = 2.0;
const CASES = new Set(["acc", "dat", "loc", "abl", "gen", "ins", "equ"]);
const RARE_ROOT_COST = 0.8;
const NARROW_COST = 0.5;
const FOLDED_COST = 0.3;
const PROPER_COST = 0.5; // cümle başındaki "Olur" önce ol+ur olarak düşünülür, özel ad olarak değil
const BARE_VERB_COST = 2.0; // sık olmayan fiilin çekimsiz hali (emir) neredeyse hiç görülmez
const BARE_COMMON_VERB_COST = 1.2;

function dynamic(template: string, prev: string, bare: Entry | null): string {
  const last = prev.slice(-1);
  if (template === "AOR") {
    if (isVowel(last)) return "r";
    if (bare !== null) return bare.flags.includes("a") ? "Ar" : "Ir";
    return "Ir";
  }
  if (template === "PASS") {
    if (isVowel(last)) return "n";
    return last === "l" ? "In" : "Il";
  }
  if (template === "CAUS") {
    let vc = 0;
    for (const c of prev) if (VOWELS.includes(c)) vc++;
    if (isVowel(last) || ((last === "l" || last === "r") && vc > 1)) return "t";
    return "DIr";
  }
  return template;
}

type Found = [string[], string[], number, number];

const REALIZED = new Map<string, string>();

/** Ek gerçekleştirmeyi etkileyen tek bilgi: son ünlü ve son harf. Önbellek anahtarı için kısaltır. */
function context(prev: string): string {
  if (!prev) return "";
  const last = prev[prev.length - 1]!;
  if (isVowel(last)) return last;
  for (let i = prev.length - 2; i >= 0; i--) {
    if (VOWELS.includes(prev[i]!)) return prev[i]! + last;
  }
  return last;
}

function realizeCached(tpl: string, ctx: string, inverse: boolean): string {
  const key = tpl + "\u0000" + ctx + (inverse ? "1" : "0");
  let r = REALIZED.get(key);
  if (r === undefined) {
    r = realize(tpl, ctx, inverse);
    REALIZED.set(key, r);
  }
  return r;
}

/**
 * Kelimenin i'den sonrasını `state` durumundan başlayarak ek dizisi olarak çözümler. `asc` ise `word`
 * Türkçe karaktersiz (ASCII) yazılmıştır; ekler Türkçe üretilip ASCII karşılıkları karşılaştırılır.
 */
function walk(word: string, i: number, state: string, prev: string, inverse: boolean, bare: Entry | null,
  firstKind: string | null, depth: number, out: Found[], names: string[], segs: string[], cost: number,
  derivs: number, limit: number, asc = false): void {
  if (out.length >= limit || depth > 12) return;
  const n = word.length;
  if (i === n) {
    if (firstKind === "alt" || firstKind === "narrow" || firstKind === "ybuf" || firstKind === "pron" || NON_FINAL.has(state)) return;
    out.push([[...names], [...segs], cost, derivs]);
    return;
  }
  const ctx = context(prev);
  for (const mm of S[state]!) {
    const tpl = dynamic(mm.template, prev, bare);
    const surf = realizeCached(tpl, ctx, inverse);
    if (!surf) continue;
    const kFinal = tpl.endsWith("K");
    const options = kFinal ? [surf, surf.slice(0, -1) + "ğ"] : [surf];
    for (const s of options) {
      if (asc) {
        if (toAsciiFold(s) !== word.slice(i, i + s.length)) continue;
      } else if (!word.startsWith(s, i)) continue;
      const j = i + s.length;
      const nextIsVowel = j < n && isVowel(word[j]!);
      if (kFinal && (s.slice(-1) === "ğ") !== nextIsVowel) continue;
      if (firstKind !== null) {
        const head = s[0]!;
        if (firstKind === "alt" && !isVowel(head)) continue;
        if (firstKind === "cons" && isVowel(head)) continue;
        if (firstKind === "narrow" && !(mm.name === "prog" && s === "yor")) continue;
        if (firstKind === "ybuf" && !(tpl.startsWith("(y)") && head === "y")) continue;
      }
      names.push(mm.name);
      segs.push(s);
      walk(word, j, mm.next, prev + s, inverse && !hasVowel(s), null, null, depth + 1, out, names, segs,
        cost + mm.cost, derivs + (mm.deriv ? 1 : 0), limit, asc);
      names.pop();
      segs.pop();
    }
  }
}

/** Bir kelimenin olası bir çözümlemesi. */
export interface Analysis {
  lemma: string;
  pos: string;
  /** Ek adları, ör. `["pl", "p1pl", "loc"]` */
  morphemes: string[];
  /** Yüzey parçaları, ör. `["ev", "ler", "imiz", "de"]` */
  segments: string[];
  cost: number;
}

const IRREGULAR: Record<string, [string, string, number]> = { bana: ["ben", "dat", 2], sana: ["sen", "dat", 2] };

const ANALYZE_CACHE = new Map<string, Analysis[]>();
const CACHE_LIMIT = 200_000;

function cacheSet<T>(cache: Map<string, T>, key: string, value: T): T {
  if (cache.size >= CACHE_LIMIT) cache.clear();
  cache.set(key, value);
  return value;
}

// Bundan uzun "kelimeler" (metne gömülü base64 veri, boşluksuz yapıştırılmış metin) çözümlenmez; en uzun
// Türkçe kelimeler ve bitişik yazılmış sayılar bu sınırın altındadır.
const MAX_WORD = 100;
const tooLong = (word: string): boolean => word.length > MAX_WORD && Array.from(word).length > MAX_WORD;

const round6 = (x: number): number => Math.floor(x * 1e6 + 0.5);

type Cand = [number, number, number, number, Analysis, number];

function analyzeLower(word: string, capitalized = false): Analysis[] {
  if (tooLong(word)) return [];
  const key = (capitalized ? "1" : "0") + word;
  const hit = ANALYZE_CACHE.get(key);
  if (hit) return hit;
  if (Object.prototype.hasOwnProperty.call(IRREGULAR, word)) {
    const [lem, kase, cut] = IRREGULAR[word]!;
    return cacheSet(ANALYZE_CACHE, key, [{ lemma: lem, pos: "P", morphemes: [kase], segments: [word.slice(0, cut), word.slice(cut)], cost: 1.0 }]);
  }
  const lex = lexicon();
  const cands: Cand[] = [];
  for (let k = word.length; k > 0; k--) {
    const stemText = word.slice(0, k);
    const variants = lex.get(stemText);
    if (!variants) continue;
    for (const v of variants) {
      const e = v.entry;
      if (e.flags.includes("p") && !capitalized) continue;
      const start = startState(e, v.kind);
      const found: Found[] = [];
      walk(word, k, start, stemText, e.flags.includes("h"), e.pos === "V" ? e : null,
        v.kind === "base" || v.kind === "compound" ? null : v.kind, 0, found, [], [], 0.0, 0, 48);
      const rootCost = (e.rank ? 0.0 : RARE_ROOT_COST) + (v.kind === "narrow" ? NARROW_COST : 0.0)
        + (v.folded ? FOLDED_COST : 0.0) + (e.flags.includes("p") ? PROPER_COST : 0.0);
      for (const [names, segs, cost] of found) {
        let bareCost = 0.0;
        if (e.pos === "V" && names.length === 0) bareCost = e.rank ? BARE_COMMON_VERB_COST : BARE_VERB_COST;
        const total = cost + rootCost + bareCost;
        cands.push([total, e.rank || 10 ** 6, -k, e.order,
          { lemma: e.lemma, pos: e.pos, morphemes: names, segments: [stemText, ...segs], cost: total }, k]);
      }
    }
  }
  // Sözlükte ayrı kelime olarak geçen çekimli biçimler (içinde = iç+i+n+de, olur = ol+ur,
  // evin = ev+in) varsa ayrıştırılmış çözüm tercih edilir.
  for (const c of cands) {
    const a = c[4];
    const k = c[5];
    if (!"NADX".includes(a.pos) || a.lemma.slice(0, 1) !== a.lemma.slice(0, 1).toLowerCase()) continue;
    for (const d of cands) {
      const b = d[4];
      if (d[5] >= k || b.lemma === a.lemma) continue;
      let acc = b.segments[0]!;
      let idx = 0;
      while (acc.length < k && idx + 1 < b.segments.length) {
        idx++;
        acc += b.segments[idx]!;
      }
      if (acc.length !== k) continue;
      const used = b.morphemes.slice(0, idx);
      const verbal = b.pos === "V" && used.some((x) => LEXICALIZED_VERBAL.has(x));
      const p3 = b.pos !== "V" && used.some((x) => x === "p3sg" || x === "p3pl");
      const kase = b.pos !== "V" && used.some((x) => CASES.has(x)); // yalnızca isimler için
      const moreFrequent = d[1] < c[1]; // ayrıştırılmış kökün kendisi daha sık
      let hitRule: boolean;
      if (a.pos === "N") {
        const fin = b.pos === "V" && used.some((x) => LEXICALIZED_VERBAL.has(x) && x !== "inf" && x !== "vn" && x !== "part");
        hitRule = (fin && d[1] < 10 ** 6) ||
          (moreFrequent && ((verbal && b.pos === "V") || (b.pos === "N" && used.length === 1 && kase)));
      } else if (a.pos === "A") {
        hitRule = verbal || (p3 && moreFrequent);
      } else {
        hitRule = verbal || p3;
      }
      if (hitRule) {
        c[0] += LEXICALIZED_PENALTY;
        c[4] = { ...a, cost: c[0] };
        break;
      }
    }
  }
  cands.sort((x, y) => round6(x[0]) - round6(y[0]) || x[1] - y[1] || x[2] - y[2] || x[3] - y[3]);
  const seen = new Set<string>();
  const uniq: Analysis[] = [];
  for (const c of cands) {
    const a = c[4];
    const key2 = [a.lemma, a.pos, a.morphemes.join(","), a.segments.join(",")].join("|");
    if (!seen.has(key2)) {
      seen.add(key2);
      uniq.push(a);
    }
  }
  return cacheSet(ANALYZE_CACHE, key, uniq);
}

function guess(word: string): Analysis | null {
  // Sözlükte olmayan kelimeler için yalnızca isim çekim ekleriyle tahmin.
  if (tooLong(word) || /[\uD800-\uDFFF]/.test(word)) return null;
  let best: [number, number, Analysis] | null = null;
  for (let k = 3; k < word.length - 1; k++) {
    const root = word.slice(0, k);
    if (!hasVowel(root)) continue;
    const found: Found[] = [];
    walk(word, k, "NOM", root, false, null, null, 0, found, [], [], 0.0, 0, 16);
    for (const [names, segs, cost, derivs] of found) {
      if (derivs || names.length === 0) continue;
      if (best === null || names.length > best[0] || (names.length === best[0] && -k > best[1])) {
        best = [names.length, -k, { lemma: root, pos: "N", morphemes: names, segments: [root, ...segs], cost }];
      }
    }
  }
  return best ? best[2] : null;
}

function properRoot(name: string): string {
  // Kesme işaretinden önceki kısım iyelik ekli ortak isimse (Parkı'na, Ödülü'nü) eki atar.
  const found = analyzeLower(lower(name), false);
  const first = found[0];
  if (first && first.pos === "N") {
    const sig = first.morphemes.join(",");
    if (sig === "p3sg" || sig === "pl,p3sg" || sig === "p3pl") {
      const root = first.lemma;
      return root.length <= name.length ? Array.from(name)[0]! + root.slice(1) : name;
    }
  }
  return name;
}

// Kesme işareti olarak yazılan karakterler: ' ’ ‘ ʼ
const APOSTROPHES = ["'", "’", "‘", "ʼ"];

function properSplit(word: string): number {
  for (const sep of APOSTROPHES) {
    const k = word.indexOf(sep);
    if (k > 0) return k;
  }
  return -1;
}

const isCapitalized = (word: string): boolean => {
  const first = Array.from(word)[0] ?? "";
  return first !== lower(first);
};
const isWord = (word: string): boolean => /^\p{L}*$/u.test(word);

/**
 * Kelimenin olası çözümlemelerini en olasıdan başlayarak döndürür.
 * Sözlükte bulunmayan kelimeler için boş dizi döner.
 */
export function analyze(word: string): Analysis[] {
  const k = properSplit(word);
  if (k > 0) {
    const proper = word.slice(0, k);
    const rest = lower(word.slice(k + 1));
    const found: Found[] = [];
    walk(rest, 0, "NOM", lower(proper), false, null, null, 0, found, [], [], 0.0, 0, 8);
    found.sort((a, b) => a[2] - b[2]);
    const [names, segs] = found.length ? [found[0]![0], found[0]![1]] : [[], rest ? [rest] : []];
    return [{ lemma: proper, pos: "N", morphemes: names, segments: [proper, ...segs], cost: 0.0 }];
  }
  return [...analyzeLower(lower(word), isCapitalized(word))];
}

const LEMMA_CACHE = new Map<string, string>();

/**
 * Kelimenin sözlükteki kökünü (lemma) döndürür.
 *
 * `"kitaplarımızdan" -> "kitap"`, `"gidiyorlardı" -> "git"`, `"Ankara'ya" -> "Ankara"`.
 * Fiiller mastar eki olmadan döner (`"okuyacağım" -> "oku"`). Özel adlar büyük harfle döner.
 * Sözlükte olmayan kelimelerde isim çekim ekleri tahminle ayrılır, o da olmazsa kelimenin
 * küçük harfli hali döner.
 */
export function lemma(word: string): string {
  if (!word) return word;
  const hit = LEMMA_CACHE.get(word);
  if (hit !== undefined) return hit;
  return cacheSet(LEMMA_CACHE, word, computeLemma(word));
}

function computeLemma(word: string): string {
  const k = properSplit(word);
  if (k > 0) return properRoot(word.slice(0, k));
  const low = lower(word);
  const found = analyzeLower(low, isCapitalized(word));
  if (found.length) return derivedLemma(found[0]!);
  if (!isWord(word)) return low;
  if (Array.from(word).length >= 2 && word === upper(word)) return word; // bilinmeyen kısaltma (TL, NASA)
  const g = guess(low);
  if (g === null) return isCapitalized(word) ? word : low; // bilinmeyen özel ad (Ahmet) korunur
  return isCapitalized(word) ? word.slice(0, g.lemma.length) : g.lemma;
}

/** -lI, -sIz, -CI, -IcI türetmelerini koruyarak kök: önem+li+dir -> "önemli". */
function derivedLemma(a: Analysis): string {
  let last = -1;
  a.morphemes.forEach((name, i) => {
    if (KEPT_DERIV.has(name)) last = i;
  });
  if (last < 0) return a.lemma;
  return a.segments.slice(0, last + 2).join("");
}

/** Kelimeyi kök ve eklerine ayırır. `"evlerimizdekiler" -> ["ev", "ler", "imiz", "de", "ki", "ler"]` */
export function segment(word: string): string[] {
  if (!word) return [];
  const k = properSplit(word);
  if (k > 0) {
    const a = analyze(word)[0]!;
    const rest = word.slice(k + 1);
    const parts = [word.slice(0, k)];
    let pos = 0;
    for (const seg of a.segments.slice(1)) {
      parts.push(rest.slice(pos, pos + seg.length));
      pos += seg.length;
    }
    if (parts.length > 1) parts[1] = word[k]! + parts[1]!;
    return parts;
  }
  const low = lower(word);
  const found = analyzeLower(low, isCapitalized(word));
  const best = found.length ? found[0]! : isWord(word) && word !== upper(word) ? guess(low) : null;
  if (best === null) return [word];
  const parts: string[] = [];
  let pos = 0;
  for (const seg of best.segments) {
    parts.push(word.slice(pos, pos + seg.length));
    pos += seg.length;
  }
  return parts;
}

// ---------------------------------------------------------------------------
// Ek ekleme
// ---------------------------------------------------------------------------

/** Ek adı -> [normal kalıp, 3. kişi iyelikten sonraki kalıp] */
export const SUFFIXES: Readonly<Record<string, readonly [string, string]>> = Object.freeze({
  plural: ["lAr", "lAr"],
  accusative: ["(y)I", "nI"],
  dative: ["(y)A", "nA"],
  locative: ["DA", "nDA"],
  ablative: ["DAn", "nDAn"],
  genitive: ["(n)In", "nIn"],
  instrumental: ["(y)lA", "(y)lA"],
  equative: ["CA", "nCA"],
  p1sg: ["(I)m", "(I)m"],
  p2sg: ["(I)n", "(I)n"],
  p3sg: ["(s)I", "(s)I"],
  p1pl: ["(I)mIz", "(I)mIz"],
  p2pl: ["(I)nIz", "(I)nIz"],
  p3pl: ["lArI", "lArI"],
});
const ALIASES: Record<string, string> = {
  "çoğul": "plural", belirtme: "accusative", "yönelme": "dative", bulunma: "locative",
  "ayrılma": "ablative", ilgi: "genitive", tamlayan: "genitive", "vasıta": "instrumental",
  "araç": "instrumental", "eşitlik": "equative", benim: "p1sg", senin: "p2sg", onun: "p3sg",
  bizim: "p1pl", sizin: "p2pl", "onların": "p3pl",
};
// Türkçe karakter yazmadan da: yonelme, cogul, ayrilma...
const ALIASES_ASCII: Record<string, string> = Object.fromEntries(Object.entries(ALIASES).map(([k, v]) => [toAsciiFold(k), v]));
const LETTER_NAMES: Record<string, string> = {
  a: "a", b: "be", c: "ce", "ç": "çe", d: "de", e: "e", f: "fe", g: "ge", "ğ": "yumuşakge",
  h: "he", "ı": "ı", i: "i", j: "je", k: "ke", l: "le", m: "me", n: "ne", o: "o", "ö": "ö",
  p: "pe", q: "kü", r: "re", s: "se", "ş": "şe", t: "te", u: "u", "ü": "ü", v: "ve", w: "ve",
  x: "iks", y: "ye", z: "ze",
};
const NUMBER = /^%?[0-9]+([.,][0-9]+)*$/;

function pronounceable(s: string): boolean {
  if (!hasVowel(s)) return false;
  let run = 0;
  for (let i = 0; i < s.length; i++) {
    run = isVowel(s[i]!) ? 0 : run + 1;
    if (run >= 3 || (i === 1 && run === 2)) return false;
  }
  return !(!isVowel(s[s.length - 1]!) && !isVowel(s[s.length - 2]!));
}

function spoken(word: string): string {
  // Ek uyumu için kelimenin okunuşu: sayılar ve kısaltmalar.
  if (NUMBER.test(word)) {
    const parts = word.replace(/^%+/, "").split(/[.,]/);
    const last = parts[parts.length - 1]!;
    if (last.length > 18) return "bin";
    const words = numberToWords(BigInt(last)).split(" ");
    return words[words.length - 1]!;
  }
  const low = lower(word);
  if (word.length >= 2 && word === upper(word) && word !== low) {
    if (word.length <= 2 || !pronounceable(low)) return Array.from(low, (c) => (own(LETTER_NAMES, c) ? LETTER_NAMES[c] : c)).join("");
  }
  return low;
}

/**
 * Kelimeye Türkçe ses kurallarına uygun ek(ler) ekler.
 *
 * `addSuffix("Ankara", "dative") -> "Ankara'ya"`, `addSuffix("kitap", "accusative") -> "kitabı"`,
 * `addSuffix("ev", "plural", "p1pl", "locative") -> "evlerimizde"`.
 * Türkçe adlar da kabul edilir: `"yönelme"`, `"belirtme"`, `"bulunma"`...
 *
 * Özel adlar (büyük harfle başlayan), kısaltmalar ve sayılar kesme işaretiyle ayrılır:
 * `"Ahmet'e"`, `"THY'ye"`, `"NATO'ya"`, `"5'e"`. Tamamı büyük harfle yazılmış kelimelerde ek de büyük
 * harfle yazılır: `"KİTAP" -> "KİTABA"`, `"ANKARA" -> "ANKARA'YA"`.
 */
export function addSuffix(word: string, ...suffixes: string[]): string {
  if (!word || suffixes.length === 0) return word;
  let names: string[] = suffixes.map((s) => {
    const l = lower(s);
    const la = toAsciiFold(l);
    const key = own(ALIASES, l) ? ALIASES[l]! : own(ALIASES_ASCII, la) ? ALIASES_ASCII[la]! : s;
    if (!own(SUFFIXES, key)) throw new RangeError(`Bilinmeyen ek: ${JSON.stringify(s)}. Desteklenenler: ${Object.keys(SUFFIXES).join(", ")}`);
    return key;
  });

  const caps = allCapsKind(word);
  // Büyük harfle yazılmış cins isim: "KİTAP" -> "KİTAPLAR" (kesme işareti yok)
  if (caps === "common") return upper(addSuffix(lower(word), ...names));
  // Büyük harfle yazılmış özel ad: "ANKARA" -> "ANKARA'YA" (ek de büyük harfle)
  if (caps === "proper") {
    const cs = Array.from(word);
    return upper(addSuffix(cs[0]! + lower(cs.slice(1).join("")), ...names));
  }
  if (NUMBER.test(word) || isCapitalized(word)) {
    const ctx = spoken(word);
    let out = "";
    let afterP3 = false;
    for (const name of names) {
      out += realize(SUFFIXES[name]![afterP3 ? 1 : 0], ctx + out);
      afterP3 = name === "p3sg" || name === "p3pl";
    }
    return word + "'" + out;
  }

  const low = lower(word);
  if ((low === "ben" || low === "sen") && names[0] === "dative") return attach(low[0] + "ana", low, null, names.slice(1));
  const entries = (byLemma().get(low) ?? []).filter((e) => "NAPM".includes(e.pos) && !e.flags.includes("p"));
  if (!entries.length) return attach(low, low, null, names);
  const main = entries[entries.length > 1 ? mainEntry(low) : 0]!;
  return attach(stemOf(main, low), low, main, names);
}

// Sözlükte küçük harfle de geçen kısaltmalar (Zemberek kısaltma listesinden): bunlar kesme işareti alır.
const ACRONYMS = new Set(["NATO", "KOBİ", "GSMH"]);

/**
 * Tamamı büyük harfle yazılmış kelime: sözlükteki cins isim ("common"), özel ad ("proper") ya da
 * kısaltma / bilinmeyen (null: "THY'ye" gibi küçük harfli ek alır). 4 harften kısa yazımlar kısaltma sayılır.
 */
function allCapsKind(word: string): "common" | "proper" | null {
  if (Array.from(word).length < 4 || !/^\p{L}+$/u.test(word) || word !== upper(word) || ACRONYMS.has(word)) return null;
  const entries = byLemma().get(lower(word)) ?? [];
  if (entries.some((e) => e.flags.includes("p") && e.rank)) return "proper";
  if (entries.some((e) => "NAPM".includes(e.pos) && !e.flags.includes("p"))) return "common";
  if (entries.some((e) => e.flags.includes("p"))) return "proper";
  return null;
}

const stemOf = (e: Entry, low: string): string => (e.flags.includes("c") ? low : e.stem);

const MAIN_ENTRY_CACHE = new Map<string, number>();

/**
 * Eş yazımlı kökler (hal: hali / halli / halı): belirtme hâli metinde en sık geçen ve kökü bu kelime
 * olarak çözümlenen kayıt seçilir; hiçbiri bilinmiyorsa sözlükteki ilk kayıt.
 */
function mainEntry(low: string): number {
  const hit = MAIN_ENTRY_CACHE.get(low);
  if (hit !== undefined) return hit;
  const entries = (byLemma().get(low) ?? []).filter((e) => "NAPM".includes(e.pos) && !e.flags.includes("p"));
  const probes = entries.map((e) => attach(stemOf(e, low), low, e, ["accusative"]));
  let best = 0;
  if (new Set(probes).size > 1) {
    const f = forms();
    const score = (out: string): number => {
      const r = f.get(out);
      if (r === undefined) return 10 ** 9;
      const found = analyzeLower(out, false);
      return found.length && found[0]!.lemma === low ? r : 10 ** 9;
    };
    let bestScore = score(probes[0]!);
    probes.forEach((p, i) => {
      const sc = score(p);
      if (sc < bestScore) {
        best = i;
        bestScore = sc;
      }
    });
  }
  if (MAIN_ENTRY_CACHE.size > 20000) MAIN_ENTRY_CACHE.clear();
  MAIN_ENTRY_CACHE.set(low, best);
  return best;
}

function attach(start: string, low: string, entry: Entry | null, names: string[]): string {
  let text = start;
  const flags = entry ? entry.flags : "";
  let inverse = flags.includes("h");
  let afterP3 = false;
  names.forEach((name, i) => {
    let tpl = SUFFIXES[name]![afterP3 ? 1 : 0];
    if (i === 0 && entry !== null) {
      if (entry.pos === "P" && (low === "o" || low === "bu" || low === "şu")) {
        text = low + "n";
        tpl = tpl.replace("(y)", "").replace("(n)", "");
      } else if ((low === "su" || low === "ne") && ["(y)", "(n)", "(s)"].includes(tpl.slice(0, 3)) && name !== "dative") {
        text = low + "y";
        tpl = tpl.slice(3);
      } else {
        const s = realize(tpl, text, inverse);
        if (s && isVowel(s[0]!)) {
          if (flags.includes("v")) text = soften(text) ?? text;
          if (flags.includes("d") && text.length >= 3 && isVowel(text[text.length - 2]!)) text = text.slice(0, -2) + text.slice(-1);
          if (flags.includes("2")) text = text + text.slice(-1);
        }
      }
    }
    const s = realize(tpl, text, inverse);
    if (hasVowel(s)) inverse = false;
    text += s;
    afterP3 = name === "p3sg" || name === "p3pl";
  });
  return text;
}

// ---------------------------------------------------------------------------
// Metin düzeyinde işlemler (dataset'ler için)
// ---------------------------------------------------------------------------

const isLetter = (ch: string | undefined): boolean => ch !== undefined && /[\p{L}\p{M}]/u.test(ch);
const isDigit = (ch: string | undefined): boolean => ch !== undefined && ch >= "0" && ch <= "9";
const isSpace = (ch: string): boolean => (/\s/u.test(ch) && ch !== "﻿") || "\x1c\x1d\x1e\x1f\x85".includes(ch);

export type TokenKind = "word" | "number" | "punct";

/**
 * Metni `[tür, parça]` dizisine böler. Tür: `"word"`, `"number"` veya `"punct"`.
 * Kesme işaretli ekler kelimeyle birlikte kalır: `"Ankara'ya"`, `"2023'te"`.
 */
export function tokenize(text: string): [TokenKind, string][] {
  const ch = Array.from(text);
  const out: [TokenKind, string][] = [];
  const n = ch.length;
  let i = 0;
  while (i < n) {
    const c = ch[i]!;
    if (isSpace(c)) {
      i++;
      continue;
    }
    const start = i;
    if (isLetter(c) || isDigit(c)) {
      const kind: TokenKind = isLetter(c) ? "word" : "number";
      if (kind === "word") {
        while (i < n && isLetter(ch[i])) i++;
      } else {
        while (i < n && isDigit(ch[i])) i++;
        while (i + 1 < n && (ch[i] === "." || ch[i] === ",") && isDigit(ch[i + 1])) {
          i++;
          while (i < n && isDigit(ch[i])) i++;
        }
      }
      if (i + 1 < n && APOSTROPHES.includes(ch[i]!) && isLetter(ch[i + 1])) {
        i++;
        while (i < n && isLetter(ch[i])) i++;
      }
      out.push([kind, ch.slice(start, i).join("")]);
    } else {
      out.push(["punct", c]);
      i++;
    }
  }
  return out;
}

/**
 * Metindeki her kelimeyi köküne indirip boşlukla birleştirir.
 * `"Kitaplarımızı okuyamadık." -> "kitap oku"`. Sayılar korunur (eki atılır), noktalama varsayılan olarak atılır.
 */
export function lemmatizeText(text: string, keepPunctuation = false): string {
  const parts: string[] = [];
  for (const [kind, tok] of tokenize(text)) {
    if (kind === "word") parts.push(lemma(tok));
    else if (kind === "number") {
      const k = properSplit(tok);
      parts.push(k > 0 ? tok.slice(0, k) : tok);
    } else if (keepPunctuation) parts.push(tok);
  }
  return parts.join(" ");
}

/**
 * Metindeki her kelimeyi kök ve eklerine ayırır; noktalama korunur.
 * `"Evlerimizde kaldık." -> "Ev+ler+imiz+de kal+dı+k ."`
 * Yapay zekâ tokenizer eğitimi ve biçimbilim farkındalıklı ön işleme için.
 */
export function segmentText(text: string, separator = "+"): string {
  return tokenize(text)
    .map(([kind, tok]) => (kind === "word" ? segment(tok).join(separator) : tok))
    .join(" ");
}

// ---------------------------------------------------------------------------
// Türkçe karakter düzeltme: "cok guzel" -> "çok güzel"
// ---------------------------------------------------------------------------

let ASCII_INDEX: Map<string, [string, Variant][]> | null = null;
const AMBIGUOUS = new Set(Array.from("cgiosuCGIOSU"));

function asciiIndex(): Map<string, [string, Variant][]> {
  if (!ASCII_INDEX) {
    const idx = new Map<string, [string, Variant][]>();
    for (const [text, variants] of lexicon()) {
      const key = toAsciiFold(text);
      let lst = idx.get(key);
      if (!lst) {
        lst = [];
        idx.set(key, lst);
      }
      for (const v of variants) lst.push([text, v]);
    }
    ASCII_INDEX = idx;
  }
  return ASCII_INDEX;
}

let FORMS: Map<string, number> | null = null;
const FORM_BONUS = 3.0; // en sık biçimler listesinde olan yazım (başında > basında) için

function forms(): Map<string, number> {
  if (!FORMS) {
    const words = FORMS_TXT.split("\n").filter((w) => w && w[0] !== "#");
    FORMS = new Map(words.map((w, i) => [w, i]));
  }
  return FORMS;
}

function formBonus(surface: string): number {
  const f = forms();
  const rank = f.get(surface);
  if (rank === undefined) return 0.0;
  return FORM_BONUS * (1.0 - rank / f.size);
}

let FORM_LEMMA_RANK: Map<string, number> | null = null;

/** Sık biçimler listesindeki her kelimenin kökü -> en sık biçiminin sırası (oturuyor -> otur). */
function formLemmaRank(): Map<string, number> {
  if (!FORM_LEMMA_RANK) {
    const out = new Map<string, number>();
    for (const [w, i] of forms()) {
      const found = analyzeLower(w, false);
      if (found.length && !out.has(found[0]!.lemma)) out.set(found[0]!.lemma, i + 1);
    }
    FORM_LEMMA_RANK = out;
  }
  return FORM_LEMMA_RANK;
}

function lemmaRank(lem: string): number {
  const ranks = (byLemma().get(lower(lem)) ?? []).map((e) => e.rank).filter((r) => r);
  const fr = formLemmaRank().get(lem);
  if (fr !== undefined) ranks.push(fr);
  return ranks.length ? Math.min(...ranks) : 10 ** 6;
}

/** ASCII yazılmış kelimenin (küçük harf) Türkçe ek kurallarına uyan tüm yazımları. */
function surfaceCandidates(word: string, capitalized: boolean): string[] {
  const idx = asciiIndex();
  const out = new Set<string>();
  for (let k = word.length; k > 0; k--) {
    const entries = idx.get(word.slice(0, k));
    if (!entries) continue;
    for (const [text, v] of entries) {
      const e = v.entry;
      if (e.flags.includes("p") && !capitalized) continue;
      const found: Found[] = [];
      walk(word, k, startState(e, v.kind), text, e.flags.includes("h"), e.pos === "V" ? e : null,
        v.kind === "base" || v.kind === "compound" ? null : v.kind, 0, found, [], [], 0.0, 0, 24, true);
      for (const [, segs] of found) out.add(text + segs.join(""));
    }
  }
  return [...out];
}

/** Türkçe yazımı (küçük harf) özgün kelimenin büyük/küçük harf düzenine getirir. */
function restoreCase(original: string, turkish: string): string {
  const o = Array.from(original);
  const t = Array.from(turkish);
  const n = Math.min(o.length, t.length);
  let out = "";
  for (let i = 0; i < n; i++) out += o[i] !== lower(o[i]!) ? upper(t[i]!) : t[i];
  return out;
}

/** Karaktersiz metinde büyük I, İ de olabilir; bu yüzden I -> i (sonra ASCII karşılaştırılır). */
const asciiLower = (word: string): string => lower(word.replace(/I/g, "i"));

function bestSurface(original: string, capitalized: boolean): string | null {
  if (tooLong(original)) return null;
  const low = asciiLower(original);
  const asc = toAsciiFold(low);
  const lowC = Array.from(low);
  const ascC = Array.from(asc);
  let best: [number, number, number, string] | null = null;
  for (const surf of surfaceCandidates(asc, capitalized)) {
    const sC = Array.from(surf);
    if (sC.length !== lowC.length) continue;
    // Girdide zaten Türkçe olan harfler korunmalı ("cok güzel" -> "güzel" değişmez)
    if (lowC.some((o, i) => o !== ascC[i] && o !== sC[i])) continue;
    const found = analyzeLower(surf, capitalized);
    if (!found.length) continue;
    // Girdide olmayan şapka eklenmez (milli -> milli, millî değil)
    const out = sC.map((t, i) => ("âîû".includes(lowC[i]!) ? t : FOLD[t] ?? t)).join("");
    const score = found[0]!.cost - formBonus(out);
    // Eşitlikte Türkçe harfi çok olan yazım (kır > kir, başak > basak): ASCII metinde daha olası
    const outC = Array.from(out);
    const changed = ascC.filter((o, i) => o !== outC[i]).length;
    const key: [number, number, number, string] = [Math.floor(score * 1e6 + 0.5), lemmaRank(found[0]!.lemma), -changed, out];
    if (best === null || lessKey(key, best)) best = key;
  }
  return best ? best[3] : null;
}

function lessKey(a: [number, number, number, string], b: [number, number, number, string]): boolean {
  for (let i = 0; i < 3; i++) if (a[i] !== b[i]) return (a[i] as number) < (b[i] as number);
  return a[3] < b[3];
}

const DEASCII_CACHE = new Map<string, string>();
const isAlphaWord = (w: string): boolean => /^\p{L}*$/u.test(w);

/**
 * Türkçe karakterleri eksik yazılmış tek bir kelimeyi düzeltir. `"gecirdik" -> "geçirdik"`
 * Büyük/küçük harf korunur (`"ISIK" -> "IŞIK"`, `"Istanbul" -> "İstanbul"`). Sözlükte karşılığı
 * bulunamayan kelimeler olduğu gibi döner.
 */
export function deasciifyWord(word: string): string {
  if (!word || !Array.from(word).some((c) => AMBIGUOUS.has(c))) return word;
  const hit = DEASCII_CACHE.get(word);
  if (hit !== undefined) return hit;
  return cacheSet(DEASCII_CACHE, word, computeDeasciify(word));
}

function computeDeasciify(word: string): string {
  const k = properSplit(word);
  if (k > 0) {
    const root = word.slice(0, k);
    const rest = word.slice(k + 1);
    const fixedRoot = deasciifyWord(root);
    if (!rest || !isAlphaWord(rest)) return fixedRoot + word.slice(k);
    const found: Found[] = [];
    const lowRest = asciiLower(rest);
    const lowC = Array.from(lowRest);
    const ascC = Array.from(toAsciiFold(lowRest));
    walk(toAsciiFold(lowRest), 0, "NOM", spokenRoot(fixedRoot), false, null, null, 0, found, [], [], 0.0, 0, 8, true);
    let best: [number, string] | null = null;
    for (const [, segs, cost] of found) {
      const surf = segs.join("");
      const sC = Array.from(surf);
      if (lowC.some((o, i) => o !== ascC[i] && o !== sC[i])) continue;
      if (best === null || cost < best[0]) best = [cost, surf];
    }
    return fixedRoot + word[k] + (best ? restoreCase(rest, best[1]) : rest);
  }
  if (!isAlphaWord(word)) return word;
  let surf = bestSurface(word, isCapitalized(word));
  if (surf === null) surf = numeralCompound(asciiLower(word));
  return surf ? restoreCase(word, surf) : word;
}

/** Ek uyumu için kökün okunuşu: ünlüsüz kısaltmalar harf adıyla okunur (TCK -> "tcka", CHP -> "chpe"). */
function spokenRoot(root: string): string {
  const low = lower(root);
  const lc = Array.from(low);
  const lastC = lc[lc.length - 1];
  if (root === upper(root) && !lc.some((c) => "aeıioöuü".includes(c)) && lastC !== undefined && /^\p{L}$/u.test(lastC)) {
    return low + (lastC === "k" ? "a" : "e");
  }
  return low;
}

// Bitişik yazılmış sayılar (onbeş, ikiyüzkırkyedi, ikibinüç): ASCII yazım -> Türkçe yazım
const NUMERALS: Record<string, string> = {
  bir: "bir", iki: "iki", uc: "üç", dort: "dört", bes: "beş", alti: "altı", yedi: "yedi", sekiz: "sekiz",
  dokuz: "dokuz", on: "on", yirmi: "yirmi", otuz: "otuz", kirk: "kırk", elli: "elli", altmis: "altmış",
  yetmis: "yetmiş", seksen: "seksen", doksan: "doksan", yuz: "yüz", bin: "bin", milyon: "milyon", milyar: "milyar",
};
const NUMERAL_VALUES = Object.values(NUMERALS);

/** Bitişik sayı: baştaki parçalar sayı kelimesi, son parça ekli bir sayı olabilir (onbeşinci). */
function numeralCompound(low: string): string | null {
  if (tooLong(low)) return null;
  const asc = toAsciiFold(low);
  const ascC = Array.from(asc);
  const n = ascC.length;
  const go = (i: number, parts: number): string | null => {
    for (let k = Math.min(n, i + 6); k > i + 1; k--) {
      const tr = Object.prototype.hasOwnProperty.call(NUMERALS, ascC.slice(i, k).join("")) ? NUMERALS[ascC.slice(i, k).join("")]! : undefined;
      if (tr === undefined) continue;
      if (k === n) return parts >= 1 ? tr : null;
      const rest = go(k, parts + 1);
      if (rest !== null) return tr + rest;
    }
    if (parts >= 1 && i < n) {
      const last = bestSurface(ascC.slice(i).join(""), false);
      if (last !== null && NUMERAL_VALUES.some((t) => last.startsWith(t))) return last;
    }
    return null;
  };
  const out = go(0, 0);
  if (out === null) return null;
  const outC = Array.from(out);
  const lowC = Array.from(low);
  if (outC.length !== n) return null;
  if (lowC.some((o, i) => o !== ascC[i] && o !== outC[i])) return null;
  return out;
}

/** tokenize() ile aynı kurallarla kelime parçalarının [başlangıç, bitiş) konumları (karakter dizisi üzerinde). */
export function wordSpanList(ch: string[]): [number, number][] {
  const spans: [number, number][] = [];
  const n = ch.length;
  let i = 0;
  while (i < n) {
    const c = ch[i]!;
    if (isLetter(c)) {
      const start = i;
      while (i < n && isLetter(ch[i])) i++;
      if (i + 1 < n && APOSTROPHES.includes(ch[i]!) && isLetter(ch[i + 1])) {
        i++;
        while (i < n && isLetter(ch[i])) i++;
      }
      spans.push([start, i]);
    } else if (isDigit(c)) {
      while (i < n && isDigit(ch[i])) i++;
      while (i + 1 < n && (ch[i] === "." || ch[i] === ",") && isDigit(ch[i + 1])) {
        i++;
        while (i < n && isDigit(ch[i])) i++;
      }
      if (i + 1 < n && APOSTROPHES.includes(ch[i]!) && isLetter(ch[i + 1])) {
        i++;
        while (i < n && isLetter(ch[i])) i++;
      }
    } else i++;
  }
  return spans;
}

const QUESTION = /^m[iu](s[iu]n|y[iu]m|y[iu]z|s[iu]n[iu]z|yd[iu]|yd[iu]m|yd[iu]n|yd[iu]k|yd[iu]n[iu]z|yd[iu]lar|ym[iu]s|d[iu]r)?$/;

/** Ayrı yazılan soru eki (mi, misin, miydi...) önceki kelimeye uyar: geldin mi, yaptın mı. */
function questionParticle(word: string, prev: string): string | null {
  if (!prev || !/^[A-Za-z]+$/.test(word)) return null;
  const low = word.toLowerCase();
  if (!QUESTION.test(low)) return null;
  let template = Array.from(low, (c) => ("iu".includes(c) ? "I" : "ae".includes(c) ? "A" : c)).join("");
  if (template.endsWith("ymIs")) template = template.slice(0, -1) + "ş";
  return restoreCase(word, realize(template, lower(prev)));
}

const ASCII_SPACE = new Set([" ", "\t", "\n", "\r", "\f", "\v"]);
const SENTENCE_END = new Set([".", "!", "?", "\n"]);
const KNOWN_CACHE = new Map<string, boolean>();

/** Kelime Türkçe olarak (karaktersiz yazımıyla) tanınıyor mu? */
function knownAscii(word: string): boolean {
  const hit = KNOWN_CACHE.get(word);
  if (hit !== undefined) return hit;
  let w = word;
  const k = properSplit(w);
  if (k > 0) w = w.slice(0, k);
  const res = isAlphaWord(w) && bestSurface(w, isCapitalized(w)) !== null;
  return cacheSet(KNOWN_CACHE, word, res);
}

/**
 * Türkçe karakterleri eksik yazılmış metni düzeltir; boşluk ve noktalama korunur.
 * `"Cok guzel bir gun gecirdik, Istanbul'da hava sicakti." -> "Çok güzel bir gün geçirdik, İstanbul'da hava sıcaktı."`
 *
 * - Birden çok doğru yazım varsa (aci: acı / açı) en sık kullanılanı seçilir; su/şu, on/ön, yani/yanı gibi sık
 *   belirsizliklerde sonraki kelimeye bakılır. Ayrı yazılan soru eki önceki kelimeye uydurulur (geldin mi,
 *   yaptın mı). Bitişik sayılar (onbes -> onbeş) da düzeltilir.
 * - Cümle zaten Türkçe karakterlerle yazılmışsa kendi haliyle geçerli ASCII kelimeler değişmez.
 * - Zaten Türkçe karakterle yazılmış harfler değişmez; tanınmayan kelimelere dokunulmaz.
 * - E-posta ve web adresleri, tek harflik kelimeler ve kelimelerinin çoğu Türkçe olarak tanınmayan
 *   cümleler (ör. İngilizce) olduğu gibi bırakılır.
 */
export function deasciify(text: string): string {
  const ch = Array.from(text);
  const slice = (a: number, b: number) => ch.slice(a, b).join("");
  // E-posta / web adresi içeren parçalar (ASCII boşluklarla ayrılmış)
  const skip: [number, number][] = [];
  for (let i = 0; i < ch.length;) {
    if (ASCII_SPACE.has(ch[i]!)) {
      i++;
      continue;
    }
    let j = i;
    while (j < ch.length && !ASCII_SPACE.has(ch[j]!)) j++;
    const chunk = slice(i, j);
    if (chunk.includes("@") || chunk.includes("://") || chunk.includes("www.")) skip.push([i, j]);
    i = j;
  }
  let at = 0; // skip ve kelimeler konuma göre sıralı: tek geçişte elenir
  const spans = wordSpanList(ch).filter(([a]) => {
    while (at < skip.length && skip[at]![1] <= a) at++;
    return !(at < skip.length && skip[at]![0] <= a);
  });
  // Cümle cümle: kelimelerin yarısından azı Türkçe tanınıyorsa (en az 3 kelimelik cümlede) dokunma.
  const keep = spans.map(() => true);
  const typed = spans.map(() => false); // cümle zaten Türkçe karakterle yazılmış
  let group: number[] = [];
  let last = 0;
  const withSentinel: [number, number][] = [...spans, [ch.length, ch.length]];
  withSentinel.forEach(([a, b], idx) => {
    if (idx === spans.length || ch.slice(last, a).some((c) => SENTENCE_END.has(c))) {
      const words = group.filter((i) => spans[i]![1] - spans[i]![0] > 1);
      if (words.length >= 3) {
        const known = words.filter((i) => knownAscii(slice(spans[i]![0], spans[i]![1]))).length;
        if (known * 2 < words.length) for (const i of group) keep[i] = false;
      }
      // Kelimelerin en az dörtte biri (en az 2) Türkçe harf içeriyorsa metin Türkçe klavyeyle yazılmıştır:
      // ASCII kelime kendi haliyle geçerliyse (su, oturuyor) değiştirilmez.
      const tr = words.filter((i) => ch.slice(spans[i]![0], spans[i]![1]).some((c) => TURKISH_CHARS.has(c))).length;
      if (tr >= 2 && tr * 4 >= words.length) for (const i of group) typed[i] = true;
      group = [];
    }
    if (idx < spans.length) {
      group.push(idx);
      last = b;
    }
  });
  const fixedWords: string[] = [];
  last = 0;
  let prev = "";
  spans.forEach(([start, end], idx) => {
    const gap = slice(last, start);
    const word = slice(start, end);
    let fixed = word;
    if (keep[idx] && end - start > 1 && !(typed[idx] && validAsIs(word))) {
      const q = prev && last && !gap.trim() ? questionParticle(word, prev) : null;
      fixed = q !== null ? q : deasciifyWord(word);
    }
    fixedWords.push(fixed);
    prev = fixed;
    last = end;
  });
  // Bağlama bakan küçük kurallar (su/şu, on/ön, yani/yanı): sonraki kelimeye göre
  spans.forEach(([start, end], i) => {
    if (!keep[i] || end - start > 4 || typed[i]) return;
    let nxt: string | null = null;
    if (i + 1 < spans.length && !ch.slice(end, spans[i + 1]![0]).some((c) => SENTENCE_END.has(c))) nxt = fixedWords[i + 1]!;
    const alt = contextChoice(slice(start, end), nxt);
    if (alt !== null) fixedWords[i] = alt;
  });
  const parts: string[] = [];
  last = 0;
  spans.forEach(([start, end], i) => {
    parts.push(slice(last, start), fixedWords[i]!);
    last = end;
  });
  parts.push(slice(last, ch.length));
  return parts.join("");
}

const TURKISH_CHARS = new Set(Array.from("çğıöşüÇĞİÖŞÜ"));

/** Kelime yazıldığı haliyle (ASCII) geçerli bir Türkçe kelime mi? */
function validAsIs(word: string): boolean {
  if (!/^\p{L}+$/u.test(word) || Array.from(word).some((c) => TURKISH_CHARS.has(c))) return false;
  return analyzeLower(asciiLower(word), isCapitalized(word)).length > 0;
}

// "ön" ancak bu kelimelerden önce (ön plan, ön sıra, ön koşul...); öbür durumlarda sayı "on"
const ON_FRONT = ["plan", "sira", "sart", "kosul", "yargi", "hazirlik", "odeme", "gorusme", "secim", "inceleme",
  "calisma", "kapi", "cam", "bahce", "ayak", "koltuk", "taraf", "cephe", "soz", "kayit", "izin",
  "rapor", "bilgi", "test", "onay", "eleme", "teker", "deger", "gorus", "kosu", "hat", "yuz",
  "kol", "dis", "ic", "safha", "asama", "hesap", "protokol", "anlasma", "lisans"];
// Sonraki kelime bunlardan biriyse "su" (su ile, su gibi, su ve ...); "şu" işaret sıfatıdır
const SU_NEXT = new Set(["ve", "ile", "gibi", "da", "de", "icin", "ya", "veya", "yoksa", "bile", "mi", "ki", "dahi"]);

/** Tek başına belirsiz birkaç sık kelimede sonraki kelimeye bakarak seçim yapar. */
function contextChoice(word: string, nxt: string | null): string | null {
  if (!/^[A-Za-z]+$/.test(word)) return null;
  const low = word.toLowerCase();
  const n = nxt ? toAsciiFold(asciiLower(nxt)) : null;
  let choice: string;
  if (low === "yani") choice = n === "sira" || n === "sirada" ? "yanı" : "yani";
  else if (low === "on") choice = n && ON_FRONT.some((p) => n.startsWith(p)) ? "ön" : "on";
  else if (low === "su") {
    if (n === null || SU_NEXT.has(n)) choice = "su";
    else {
      const found = /^\p{L}+$/u.test(nxt!) ? analyzeLower(lower(nxt!), isCapitalized(nxt!)) : [];
      // "su" sonrası fiil (su içtim) ya da iyelikli isim (su bardağı); "şu" ise ismi niteler (şu an)
      const a = found[0];
      choice = a && (a.pos === "V" || a.morphemes.some((m) => m === "p3sg" || m === "p3pl")) ? "su" : "şu";
    }
  } else return null;
  return restoreCase(word, choice);
}
