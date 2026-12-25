"""Türkçe biçimbilim: kök bulma, eklere ayırma ve ek ekleme.

Yöntem: kelimenin başındaki her olası kök sözlükte aranır; kalan kısım Türkçe
ek sırası (isim ve fiil çekimi) ve ses kurallarıyla (ünlü uyumu, ünsüz
benzeşmesi/yumuşaması, kaynaştırma harfleri) birebir üretilebiliyorsa aday
çözüm olur. Adaylar arasından ek maliyetleri ve kök sıklığına göre en olası
olan seçilir. Sözlük: Zemberek-NLP (Apache 2.0).

Bu modül TypeScript sürümüyle (js/src/morph.ts) birebir aynı mantıkla yazılmıştır;
birinde yapılan değişiklik diğerine de uygulanmalıdır.
"""

import math
import re
from functools import lru_cache
from typing import Dict, List, NamedTuple, Optional, Tuple

from ._case import lower, upper
from ._numbers import number_to_words

__all__ = ["Analysis", "analyze", "lemma", "segment", "add_suffix", "SUFFIXES", "tokenize", "lemmatize_text",
           "segment_text", "deasciify", "deasciify_word"]

VOWELS = "aeıioöuüâîû"
_FOLD = {"â": "a", "î": "i", "û": "u"}
_FRONT = set("eiöü")
_ROUNDED = set("oöuü")
_VOICELESS = set("fstkçşhp")
_SOFTEN = {"p": "b", "ç": "c", "t": "d", "k": "ğ", "g": "ğ"}


def _is_vowel(ch: str) -> bool:
    return ch != "" and ch in VOWELS


def _fold(text: str) -> str:
    return "".join(_FOLD.get(c, c) for c in text)


def _last_vowel(text: str) -> str:
    for i in range(len(text) - 1, -1, -1):
        if text[i] in VOWELS:
            return _FOLD.get(text[i], text[i])
    return "e"


def _has_vowel(text: str) -> bool:
    return any(c in VOWELS for c in text)


_ASCII_TABLE = str.maketrans("çğıöşüâîûÇĞİÖŞÜÂÎÛ", "cgiosuaiuCGIOSUAIU")


def _ascii(text: str) -> str:
    """Türkçe harfleri ASCII karşılıklarına indirir (uzunluk değişmez)."""
    return text.translate(_ASCII_TABLE)


# ---------------------------------------------------------------------------
# Sözlük
# ---------------------------------------------------------------------------


class Entry(NamedTuple):
    lemma: str
    stem: str
    pos: str  # N isim, A sıfat, D zarf, V fiil, P zamir, M sayı, X çekimsiz
    flags: str
    rank: int  # en sık 10.000 kelimedeki sırası, yoksa 0
    order: int


class Variant(NamedTuple):
    entry: Entry
    kind: str  # base | cons | alt | narrow | ybuf | pron | compound
    folded: bool = False  # şapkasız yazımla eşleşti (millî <- milli)


_LEXICON: Optional[Dict[str, List[Variant]]] = None
_BY_LEMMA: Optional[Dict[str, List[Entry]]] = None


def _load_text() -> str:
    from importlib import resources

    return resources.files("turkce_kit").joinpath("data/lexicon.tsv").read_text("utf-8")


def _soften(stem: str) -> Optional[str]:
    if stem.endswith("nk"):
        return stem[:-1] + "g"
    last = stem[-1:]
    if last in _SOFTEN:
        return stem[:-1] + _SOFTEN[last]
    return None


def _harmonic_i(text: str) -> str:
    v = _last_vowel(text)
    if v in _FRONT:
        return "ü" if v in _ROUNDED else "i"
    return "u" if v in _ROUNDED else "ı"


def _build() -> None:
    global _LEXICON, _BY_LEMMA
    index: Dict[str, List[Variant]] = {}
    by_lemma: Dict[str, List[Entry]] = {}

    def add(text: str, entry: Entry, kind: str) -> None:
        index.setdefault(text, []).append(Variant(entry, kind))
        folded = _fold(text)
        if folded != text:
            index.setdefault(folded, []).append(Variant(entry, kind, True))

    order = 0
    for line in _load_text().split("\n"):
        if not line or line[0] == "#":
            continue
        cols = line.split("\t") + ["", "", "", ""]
        e = Entry(cols[0], cols[1] or lower(cols[0]), cols[2], cols[3], int(cols[4] or 0), order)
        order += 1
        by_lemma.setdefault(lower(e.lemma), []).append(e)
        stem, flags, pos = e.stem, e.flags, e.pos
        if "c" in flags:
            add(lower(e.lemma), e, "base")
            add(stem, e, "compound")
            continue
        add(stem, e, "cons" if ("v" in flags or "d" in flags or "2" in flags) else "base")
        if "v" in flags:
            soft = _soften(stem)
            if soft:
                add(soft, e, "alt")
        if "d" in flags and len(stem) >= 3 and _is_vowel(stem[-2]):
            add(stem[:-2] + stem[-1], e, "alt")
        if "2" in flags:
            add(stem + stem[-1], e, "alt")
        if pos == "V" and len(stem) >= 2 and stem[-1] in "ae":
            add(stem[:-1] + _harmonic_i(stem[:-1] if _has_vowel(stem[:-1]) else stem), e, "narrow")
        if pos == "V" and stem in ("de", "ye"):
            add(stem[0] + "i", e, "ybuf")
        if pos == "P" and stem in ("o", "bu", "şu"):
            add(stem + "n", e, "pron")
        if pos == "P" and stem == "birbiri":
            add("birbir", e, "compound")
        if stem in ("su", "ne"):
            add(stem + "y", e, "alt")
    _LEXICON, _BY_LEMMA = index, by_lemma


def _lexicon() -> Dict[str, List[Variant]]:
    if _LEXICON is None:
        _build()
    return _LEXICON  # type: ignore[return-value]


def _by_lemma() -> Dict[str, List[Entry]]:
    if _BY_LEMMA is None:
        _build()
    return _BY_LEMMA  # type: ignore[return-value]


# ---------------------------------------------------------------------------
# Ek gerçekleştirme (ses kuralları)
# ---------------------------------------------------------------------------

_TOKEN = re.compile(r"\([ynsI]\)|[AIDCK]|[a-zçğıöşü]")
_TOKENS: Dict[str, Tuple[str, ...]] = {}


def _tokens(template: str) -> Tuple[str, ...]:
    t = _TOKENS.get(template)
    if t is None:
        t = _TOKENS[template] = tuple(_TOKEN.findall(template))
    return t


def realize(template: str, prev: str, inverse: bool = False) -> str:
    """Ek kalıbını önceki metne göre gerçekleştirir. ``("lAr", "ev") -> "ler"``

    Kalıp harfleri: ``A`` a/e, ``I`` ı/i/u/ü, ``D`` d/t, ``C`` c/ç, ``K`` k (ünlüden önce ğ),
    ``(y)``, ``(n)``, ``(s)`` ünlüden sonra eklenen kaynaştırma harfleri, ``(I)`` ünsüzden sonra eklenen ünlü.
    ``inverse``: kök ters uyumluysa (saat -> saate) ve henüz ünlü eklenmediyse ön ünlü kullanılır.
    """
    out = ""
    for tok in _tokens(template):
        ctx = prev + out
        last = ctx[-1:] if ctx else ""
        if tok == "(y)" or tok == "(n)" or tok == "(s)":
            if _is_vowel(last):
                out += tok[1]
        elif tok == "(I)" or tok == "I" or tok == "A":
            if tok == "(I)" and (last == "" or _is_vowel(last)):
                continue
            v = _last_vowel(ctx)
            front = v in _FRONT or (inverse and not _has_vowel(out))
            if tok == "A":
                out += "e" if front else "a"
            else:
                rounded = v in _ROUNDED
                out += ("ü" if rounded else "i") if front else ("u" if rounded else "ı")
        elif tok == "D":
            out += "t" if last in _VOICELESS else "d"
        elif tok == "C":
            out += "ç" if last in _VOICELESS else "c"
        elif tok == "K":
            out += "k"
        else:
            out += tok
    return out


# ---------------------------------------------------------------------------
# Ek sırası (morfotaktik) ve ek maliyetleri
# ---------------------------------------------------------------------------


class M(NamedTuple):
    name: str
    template: str
    next: str
    cost: float
    deriv: bool = False


# Ek maliyetleri: metinde ne kadar sık görüldüklerine göre (düşük = sık).
COST = {
    "pl": 0.8, "p1sg": 1.0, "p2sg": 2.0, "p3sg": 0.7, "p1pl": 1.0, "p2pl": 1.6, "p3pl": 0.9,
    "acc": 0.9, "dat": 0.9, "loc": 0.9, "abl": 0.9, "gen": 1.0, "ins": 1.0, "equ": 2.0, "ki": 1.2,
    "a1sg": 0.5, "a2sg": 0.7, "a1pl": 0.5, "a2pl": 0.7, "a3pl": 0.5,
    "past": 0.9, "evid": 1.0, "cond": 1.2, "while": 1.3, "cop": 1.0,
    "fut": 1.0, "prog": 0.9, "prog2": 1.2, "necess": 1.2, "opt": 1.6, "aor": 1.0,
    "imp2sg": 1.6, "imp2pl": 1.5, "imp3pl": 1.8, "part": 1.0, "dik": 1.0, "vn": 1.1, "inf": 1.0, "ken": 1.3,
    "neg": 1.0, "abil": 1.0, "negabil": 1.0, "negprog": 1.0, "negabilprog": 1.0, "aorneg": 1.0,
    "ip": 1.1, "arak": 1.1, "inca": 1.1, "ali": 1.2, "madan": 1.1, "dikce": 1.1, "maksizin": 1.3,
    "asiya": 1.5, "a": 1.8,
    "pass": 1.3, "caus": 1.5, "recip": 2.0,
    "ness": 2.5, "with": 2.5, "without": 2.5, "agt": 2.5, "agtv": 2.5, "vnis": 2.5, "like": 2.5, "rel": 2.5, "dim": 2.5, "become": 2.5, "make": 2.5,
}
NOMINAL_COPULA_COST = 1.5  # isimden sonra ek-fiil (evdeydi, öğretmenim) daha seyrek


def _m(name: str, template: str, nxt: str, deriv: bool = False, cost: Optional[float] = None) -> M:
    return M(name, template, nxt, COST[name] if cost is None else cost, deriv)


def _ms(items, nxt, deriv=False, cost=None):
    return [_m(n, t, nxt, deriv, cost) for n, t in items]


CASES_Y = [("acc", "(y)I"), ("dat", "(y)A"), ("loc", "DA"), ("abl", "DAn"), ("gen", "(n)In"), ("ins", "(y)lA"), ("equ", "CA")]
CASES_N = [("acc", "nI"), ("dat", "nA"), ("loc", "nDA"), ("abl", "nDAn"), ("gen", "nIn"), ("ins", "(y)lA"), ("equ", "nCA")]
POSS = [("p1sg", "(I)m"), ("p2sg", "(I)n"), ("p1pl", "(I)mIz"), ("p2pl", "(I)nIz")]
POSS3 = [("p3sg", "(s)I"), ("p3pl", "lArI")]
PERS_A = [("a1sg", "(y)Im"), ("a2sg", "sIn"), ("a1pl", "(y)Iz"), ("a2pl", "sInIz")]
PERS_B = [("a1sg", "m"), ("a2sg", "n"), ("a1pl", "k"), ("a2pl", "nIz"), ("a3pl", "lAr")]
# -lI, -sIz, -CI, -IcI ile türeyen kelimeler (önemli, evsiz, kitapçı, okuyucu) tanınır ama sözlük
# kuralı gereği kendi başına kelimedir: lemma() bu türetmeleri soymaz ("önemlidir" -> "önemli").
NOM_DERIV = [("ness", "lIK"), ("dim", "CIK"), ("with", "lI"), ("without", "sIz"), ("agt", "CI"),
             ("like", "sI"), ("rel", "sAl")]
_KEPT_DERIV = {"with", "without", "agt", "agtv", "like", "rel"}
NOM_TO_VERB = [("become", "lAş"), ("make", "lA")]
CONVERBS = [("ip", "(y)Ip"), ("arak", "(y)ArAK"), ("inca", "(y)IncA"), ("ali", "(y)AlI"), ("madan", "mAdAn"),
            ("dikce", "DIKçA"), ("maksizin", "mAksIzIn"), ("asiya", "(y)AsIyA"), ("a", "(y)A")]


def _nominal_copula() -> List[M]:
    c = NOMINAL_COPULA_COST
    return [_m("past", "(y)DI", "PERS_B", cost=c), _m("evid", "(y)mIş", "PERS_A", cost=c),
            _m("cond", "(y)sA", "PERS_B", cost=c), _m("while", "(y)ken", "END", cost=c),
            _m("cop", "DIr", "END", cost=c)]


def _nominal_person() -> List[M]:
    return _ms(PERS_A, "PERS_DIR", cost=NOMINAL_COPULA_COST)


def _verbal_tail() -> List[M]:
    return (_ms(PERS_A, "PERS_DIR") + [_m("a3pl", "lAr", "A3PL"), _m("past", "(y)DI", "PERS_B", cost=0.8),
                                       _m("evid", "(y)mIş", "PERS_A", cost=0.8), _m("cond", "(y)sA", "PERS_B", cost=0.9),
                                       _m("cop", "DIr", "END", cost=0.9)])


S: Dict[str, List[M]] = {}
S["END"] = []
S["PERS_A"] = _ms(PERS_A, "PERS_DIR") + [_m("a3pl", "lAr", "A3PL")]
S["PERS_DIR"] = [_m("cop", "DIr", "END")]
S["A3PL"] = [_m("cop", "DIr", "END"), _m("past", "DI", "END"), _m("evid", "mIş", "END"), _m("cond", "sA", "END")]
S["PERS_B"] = _ms(PERS_B, "END")
S["CASE"] = [_m("ki", "ki", "KI")] + _nominal_copula()
S["CASE_END"] = _nominal_copula()
S["KI"] = [_m("pl", "lAr", "PL")] + _ms(CASES_N, "CASE_END") + _nominal_copula()
S["NOM"] = ([_m("pl", "lAr", "PL")] + _ms(POSS, "POSS") + _ms(POSS3, "POSS3") + _ms(CASES_Y[2:5], "CASE")
            + _ms(CASES_Y[:2] + CASES_Y[5:], "CASE_END") + _nominal_person()
            + [_m("a3pl", "lAr", "A3PL", cost=NOMINAL_COPULA_COST)]
            + _nominal_copula() + _ms(NOM_DERIV, "NOM", True) + _ms(NOM_TO_VERB, "VERB", True))
S["PL"] = (_ms(POSS, "POSS") + [_m("p3sg", "I", "POSS3")] + _ms(CASES_Y[2:5], "CASE")
           + _ms(CASES_Y[:2] + CASES_Y[5:], "CASE_END") + _nominal_person() + _nominal_copula())
S["POSS"] = _ms(CASES_Y[2:5], "CASE") + _ms(CASES_Y[:2] + CASES_Y[5:], "CASE_END") + _nominal_person() + _nominal_copula()
S["POSS3"] = _ms(CASES_N[2:5], "CASE") + _ms(CASES_N[:2] + CASES_N[5:], "CASE_END") + _nominal_copula()
S["COMPOUND"] = [_m("pl", "lAr", "PL")] + _ms(POSS, "POSS") + _ms(POSS3, "POSS3")
S["ADV"] = [_m("ki", "ki", "KI")] + _nominal_copula()
S["PRED"] = _ms(PERS_A, "PERS_DIR") + [_m("a3pl", "lAr", "A3PL")] + _nominal_copula()
S["TAM"] = _verbal_tail()
S["TAM_KEN"] = _verbal_tail() + [_m("while", "(y)ken", "END")]
S["PAST"] = _ms(PERS_B, "END") + [_m("cond", "(y)sA", "PERS_B"), _m("past", "(y)DI", "PERS_B")]
S["COND"] = _ms(PERS_B, "END") + [_m("past", "(y)DI", "PERS_B"), _m("evid", "(y)mIş", "PERS_A")]
S["OPT"] = _ms([("a1sg", "(y)Im"), ("a2sg", "sIn"), ("a1pl", "lIm"), ("a2pl", "sInIz"), ("a3pl", "lAr")], "END") + [
    _m("past", "(y)DI", "PERS_B")]
S["FUT"] = S["TAM_KEN"] + [_m("pl", "lAr", "PL")] + _ms(POSS, "POSS") + _ms(POSS3, "POSS3")
S["PART"] = [_m("pl", "lAr", "PL")] + _ms(POSS, "POSS") + _ms(POSS3, "POSS3") + _ms(CASES_Y, "CASE") + _nominal_copula()
S["DIK"] = [_m("pl", "lAr", "DIK_PL")] + _ms(POSS, "POSS") + _ms(POSS3, "POSS3") + _ms(CASES_Y[2:4], "CASE_END")
S["DIK_PL"] = _ms(POSS, "POSS") + [_m("p3sg", "I", "POSS3")] + _ms(CASES_Y, "CASE_END")
S["INF"] = _ms(CASES_Y, "CASE_END") + _nominal_copula()

_FINITE = [
    _m("past", "DI", "PAST"), _m("evid", "mIş", "TAM"), _m("fut", "(y)AcAK", "FUT"), _m("prog", "(I)yor", "TAM"),
    _m("prog2", "mAktA", "TAM"), _m("necess", "mAlI", "TAM"), _m("opt", "(y)A", "OPT"), _m("cond", "sA", "COND"),
    _m("imp2sg", "sIn", "END"), _m("imp2pl", "(y)In", "END"), _m("imp2pl", "(y)InIz", "END"),
    _m("imp3pl", "sInlAr", "END"), _m("part", "(y)An", "PART"), _m("dik", "DIK", "DIK"), _m("vn", "mA", "PART"),
    _m("inf", "mAK", "INF"), _m("ken", "(y)ken", "END"),
] + _ms(CONVERBS, "END")
S["VERB"] = (_FINITE + [_m("aor", "AOR", "TAM_KEN"), _m("neg", "mA", "NEG"), _m("abil", "(y)Abil", "VERB2"),
                        _m("negabil", "(y)AmA", "NEG"), _m("negprog", "mIyor", "TAM"), _m("negabilprog", "(y)AmIyor", "TAM"),
                        _m("pass", "PASS", "VERB", True), _m("caus", "CAUS", "VERB", True),
                        _m("recip", "Iş", "VERB", True), _m("agtv", "(y)IcI", "NOM", True),
                        _m("vnis", "(y)Iş", "NOM", True)])
S["VERB2"] = _FINITE + [_m("aor", "Ir", "TAM_KEN"), _m("neg", "mA", "NEG"), _m("negprog", "mIyor", "TAM")]
S["NEG"] = [m for m in _FINITE if m.name not in ("prog", "ken")] + [
    _m("aorneg", "z", "AORNEG"), _m("a1sg", "m", "END"), _m("a1pl", "yIz", "END")]
S["AORNEG"] = _ms(PERS_A[1:2] + PERS_A[3:], "PERS_DIR") + [_m("a3pl", "lAr", "A3PL"), _m("past", "DI", "PERS_B"),
                                                           _m("evid", "mIş", "PERS_A"), _m("cond", "sA", "PERS_B"),
                                                           _m("while", "ken", "END")]

# Bu durumlarda kelime bitemez: -DIK ortacı iyelik ister (geldiği), birleşik isim iyelik ister.
_NON_FINAL = {"COMPOUND", "DIK", "DIK_PL"}
_START = {"N": "NOM", "A": "NOM", "P": "NOM", "M": "NOM", "V": "VERB", "D": "ADV", "X": "END"}
# Çekimsiz sınıfta olup kişi ve ek-fiil alabilen kelimeler: değilim, değildi, değilse
_START_LEMMA = {"değil": "PRED"}
# Sözlükte ayrı kelime olarak geçen çekimli biçimleri (içinde, olur, gelen...) çözmek için.
_LEXICALIZED_VERBAL = {"past", "prog", "aor", "fut", "evid", "part", "inf", "vn", "dik", "aorneg", "necess"}
_LEXICALIZED_PENALTY = 2.0
_CASES = {"acc", "dat", "loc", "abl", "gen", "ins", "equ"}
_RARE_ROOT_COST = 0.8
_NARROW_COST = 0.5
_FOLDED_COST = 0.3
_PROPER_COST = 0.5  # cümle başındaki "Olur" önce ol+ur olarak düşünülür, özel ad olarak değil
_BARE_VERB_COST = 2.0  # sık olmayan fiilin çekimsiz hali (emir) neredeyse hiç görülmez
_BARE_COMMON_VERB_COST = 1.2


def _dynamic(template: str, prev: str, bare: Optional[Entry]) -> str:
    last = prev[-1:] if prev else ""
    if template == "AOR":
        if _is_vowel(last):
            return "r"
        if bare is not None:
            return "Ar" if "a" in bare.flags else "Ir"
        return "Ir"
    if template == "PASS":
        if _is_vowel(last):
            return "n"
        return "In" if last == "l" else "Il"
    if template == "CAUS":
        vc = sum(1 for c in prev if c in VOWELS)
        if _is_vowel(last) or (last in ("l", "r") and vc > 1):
            return "t"
        return "DIr"
    return template


_REALIZED: Dict[Tuple[str, str, bool], str] = {}


def _context(prev: str) -> str:
    """Ek gerçekleştirmeyi etkileyen tek bilgi: son ünlü ve son harf. Önbellek anahtarı için kısaltır."""
    if not prev:
        return ""
    last = prev[-1]
    if _is_vowel(last):
        return last
    for i in range(len(prev) - 2, -1, -1):
        if prev[i] in VOWELS:
            return prev[i] + last
    return last


def _realize_cached(tpl: str, ctx: str, inverse: bool) -> str:
    key = (tpl, ctx, inverse)
    r = _REALIZED.get(key)
    if r is None:
        r = _REALIZED[key] = realize(tpl, ctx, inverse)
    return r


def _walk(word: str, i: int, state: str, prev: str, inverse: bool, bare: Optional[Entry], first_kind: Optional[str],
          depth: int, out: list, names: list, segs: list, cost: float, derivs: int, limit: int, asc: bool = False) -> None:
    """Kelimenin i'den sonrasını ``state`` durumundan başlayarak ek dizisi olarak çözümler.

    ``asc=True`` ise ``word`` Türkçe karaktersiz (ASCII) yazılmıştır; ekler Türkçe üretilip
    ASCII karşılıkları karşılaştırılır (Türkçe karakter düzeltme için).
    """
    if len(out) >= limit or depth > 12:
        return
    n = len(word)
    if i == n:
        if first_kind in ("alt", "narrow", "ybuf", "pron") or state in _NON_FINAL:
            return
        out.append((tuple(names), tuple(segs), cost, derivs))
        return
    ctx = _context(prev)
    for m in S[state]:
        tpl = _dynamic(m.template, prev, bare)
        surf = _realize_cached(tpl, ctx, inverse)
        if not surf:
            continue
        k_final = tpl.endswith("K")
        for s in ((surf, surf[:-1] + "ğ") if k_final else (surf,)):
            if asc:
                if _ascii(s) != word[i:i + len(s)]:
                    continue
            elif not word.startswith(s, i):
                continue
            j = i + len(s)
            next_is_vowel = j < n and _is_vowel(word[j])
            if k_final and (s[-1] == "ğ") != next_is_vowel:
                continue
            if first_kind is not None:
                head = s[0]
                if first_kind == "alt" and not _is_vowel(head):
                    continue
                if first_kind == "cons" and _is_vowel(head):
                    continue
                if first_kind == "narrow" and not (m.name == "prog" and s == "yor"):
                    continue
                if first_kind == "ybuf" and not (tpl.startswith("(y)") and head == "y"):
                    continue
            names.append(m.name)
            segs.append(s)
            _walk(word, j, m.next, prev + s, inverse and not _has_vowel(s), None, None, depth + 1, out, names, segs,
                  cost + m.cost, derivs + (1 if m.deriv else 0), limit, asc)
            names.pop()
            segs.pop()


class Analysis(NamedTuple):
    """Bir kelimenin olası bir çözümlemesi."""

    lemma: str
    pos: str
    morphemes: Tuple[str, ...]  # ek adları, ör. ("pl", "p1pl", "loc")
    segments: Tuple[str, ...]  # yüzey parçaları, ör. ("ev", "ler", "imiz", "de")
    cost: float


# Bundan uzun "kelimeler" (metne gömülü base64 veri, boşluksuz yapıştırılmış metin) çözümlenmez; en uzun
# Türkçe kelimeler ve bitişik yazılmış sayılar bu sınırın altındadır.
_MAX_WORD = 100

_IRREGULAR = {"bana": ("ben", "dat", 2), "sana": ("sen", "dat", 2)}


@lru_cache(maxsize=200_000)
def _analyze_lower(word: str, capitalized: bool = False) -> Tuple[Analysis, ...]:
    if word in _IRREGULAR:
        lem, case, cut = _IRREGULAR[word]
        return (Analysis(lem, "P", (case,), (word[:cut], word[cut:]), 1.0),)
    if len(word) > _MAX_WORD:
        return ()
    lex = _lexicon()
    cands = []  # [maliyet, sıklık, -kök uzunluğu, sözlük sırası, Analysis, kök uzunluğu]
    for k in range(len(word), 0, -1):
        variants = lex.get(word[:k])
        if not variants:
            continue
        stem_text = word[:k]
        for v in variants:
            e = v.entry
            if "p" in e.flags and not capitalized:
                continue
            start = "COMPOUND" if v.kind == "compound" else _START_LEMMA.get(e.lemma, _START[e.pos])
            found: list = []
            _walk(word, k, start, stem_text, "h" in e.flags, e if e.pos == "V" else None,
                  None if v.kind in ("base", "compound") else v.kind, 0, found, [], [], 0.0, 0, 48)
            root_cost = ((0.0 if e.rank else _RARE_ROOT_COST) + (_NARROW_COST if v.kind == "narrow" else 0.0)
                         + (_FOLDED_COST if v.folded else 0.0) + (_PROPER_COST if "p" in e.flags else 0.0))
            for names, segs, cost, _ in found:
                bare = 0.0
                if e.pos == "V" and not names:
                    bare = _BARE_COMMON_VERB_COST if e.rank else _BARE_VERB_COST
                total = cost + root_cost + bare
                cands.append([total, e.rank or 10**6, -k, e.order,
                              Analysis(e.lemma, e.pos, names, (stem_text,) + segs, total), k])
    # Sözlükte ayrı kelime olarak geçen çekimli biçimler (içinde = iç+i+n+de, olur = ol+ur,
    # evin = ev+in) varsa ayrıştırılmış çözüm tercih edilir.
    for c in cands:
        a, k = c[4], c[5]
        if a.pos not in "NADX" or a.lemma[:1] != a.lemma[:1].lower():
            continue
        for d in cands:
            b = d[4]
            if d[5] >= k or b.lemma == a.lemma:
                continue
            acc, idx = b.segments[0], 0
            while len(acc) < k and idx + 1 < len(b.segments):
                idx += 1
                acc += b.segments[idx]
            if len(acc) != k:
                continue
            used = b.morphemes[:idx]
            verbal = b.pos == "V" and any(x in _LEXICALIZED_VERBAL for x in used)
            p3 = b.pos != "V" and any(x in ("p3sg", "p3pl") for x in used)
            case = b.pos != "V" and any(x in _CASES for x in used)  # yalnızca isimler için
            more_frequent = d[1] < c[1]  # ayrıştırılmış kökün kendisi daha sık
            if a.pos == "N":
                fin = b.pos == "V" and any(x in _LEXICALIZED_VERBAL - {"inf", "vn", "part"} for x in used)
                hit = (fin and d[1] < 10**6) or (more_frequent and ((verbal and b.pos == "V") or (b.pos == "N" and len(used) == 1 and case)))
            elif a.pos == "A":
                hit = verbal or (p3 and more_frequent)
            else:
                hit = verbal or p3
            if hit:
                c[0] += _LEXICALIZED_PENALTY
                c[4] = a._replace(cost=c[0])
                break
    # TypeScript sürümüyle aynı yuvarlama (kayan nokta farkları sıralamayı bozmasın)
    cands.sort(key=lambda c: (math.floor(c[0] * 1e6 + 0.5), c[1], c[2], c[3]))
    seen = set()
    uniq = []
    for c in cands:
        a = c[4]
        key = (a.lemma, a.pos, a.morphemes, a.segments)
        if key not in seen:
            seen.add(key)
            uniq.append(a)
    return tuple(uniq)


def _guess(word: str) -> Optional[Analysis]:
    """Sözlükte olmayan kelimeler için yalnızca isim çekim ekleriyle tahmin."""
    if len(word) > _MAX_WORD or any(ord(c) > 0xFFFF for c in word):
        return None
    best = None
    for k in range(3, len(word) - 1):
        root = word[:k]
        if not _has_vowel(root):
            continue
        found: list = []
        _walk(word, k, "NOM", root, False, None, None, 0, found, [], [], 0.0, 0, 16)
        for names, segs, cost, derivs in found:
            if derivs or not names:
                continue
            cand = (len(names), -k)
            if best is None or cand > best[0]:
                best = (cand, Analysis(root, "N", names, (root,) + segs, cost))
    return best[1] if best else None


def _proper_root(name: str) -> str:
    """Kesme işaretinden önceki kısım iyelik ekli ortak isimse (Parkı'na, Ödülü'nü) eki atar."""
    found = _analyze_lower(lower(name), False)
    if found and found[0].morphemes in (("p3sg",), ("pl", "p3sg"), ("p3pl",)) and found[0].pos == "N":
        root = found[0].lemma
        return name[:1] + root[1:] if len(root) <= len(name) else name
    return name


# Kesme işareti olarak yazılan karakterler: ' ’ ‘ ʼ
_APOSTROPHES = "'’‘ʼ"


def _proper_split(word: str) -> int:
    for sep in _APOSTROPHES:
        k = word.find(sep)
        if k > 0:
            return k
    return -1


def analyze(word: str) -> List[Analysis]:
    """Kelimenin olası çözümlemelerini en olasıdan başlayarak döndürür.

    Sözlükte bulunmayan kelimeler için boş liste döner.
    """
    k = _proper_split(word)
    if k > 0:
        proper, rest = word[:k], lower(word[k + 1:])
        found: list = []
        _walk(rest, 0, "NOM", lower(proper), False, None, None, 0, found, [], [], 0.0, 0, 8)
        found.sort(key=lambda f: f[2])
        names, segs = (found[0][0], found[0][1]) if found else ((), (rest,) if rest else ())
        return [Analysis(proper, "N", names, (proper,) + segs, 0.0)]
    return list(_analyze_lower(lower(word), _is_capitalized(word)))


def _is_capitalized(word: str) -> bool:
    return word[:1] != lower(word[:1])


def _is_word(word: str) -> bool:
    return all(c.isalpha() for c in word)


@lru_cache(maxsize=200_000)
def lemma(word: str) -> str:
    """Kelimenin sözlükteki kökünü (lemma) döndürür.

    ``"kitaplarımızdan" -> "kitap"``, ``"gidiyorlardı" -> "git"``, ``"Ankara'ya" -> "Ankara"``.
    Fiiller mastar eki olmadan döner (``"okuyacağım" -> "oku"``). Özel adlar büyük harfle döner.
    Sözlükte olmayan kelimelerde isim çekim ekleri tahminle ayrılır, o da olmazsa kelimenin
    küçük harfli hali döner.
    """
    if not word:
        return word
    k = _proper_split(word)
    if k > 0:
        return _proper_root(word[:k])
    low = lower(word)
    found = _analyze_lower(low, _is_capitalized(word))
    if found:
        return _derived_lemma(found[0])
    if not _is_word(word):
        return low
    if len(word) >= 2 and word == upper(word):
        return word  # bilinmeyen kısaltma (TL, NASA) olduğu gibi kalır
    guess = _guess(low)
    if guess is None:
        return word if _is_capitalized(word) else low  # bilinmeyen özel ad (Ahmet) korunur
    return word[: len(guess.lemma)] if _is_capitalized(word) else guess.lemma


def _derived_lemma(a: Analysis) -> str:
    """-lI, -sIz, -CI, -IcI türetmelerini koruyarak kök: önem+li+dir -> "önemli"."""
    last = -1
    for i, name in enumerate(a.morphemes):
        if name in _KEPT_DERIV:
            last = i
    if last < 0:
        return a.lemma
    return "".join(a.segments[: last + 2])


def segment(word: str) -> List[str]:
    """Kelimeyi kök ve eklerine ayırır. ``"evlerimizdekiler" -> ["ev", "ler", "imiz", "de", "ki", "ler"]``"""
    if not word:
        return []
    k = _proper_split(word)
    if k > 0:
        a = analyze(word)[0]
        rest = word[k + 1:]
        parts, pos = [word[:k]], 0
        for seg in a.segments[1:]:
            parts.append(rest[pos:pos + len(seg)])
            pos += len(seg)
        if len(parts) > 1:
            parts[1] = word[k] + parts[1]
        return parts
    low = lower(word)
    found = _analyze_lower(low, _is_capitalized(word))
    best = found[0] if found else (_guess(low) if _is_word(word) and word != upper(word) else None)
    if best is None:
        return [word]
    parts, pos = [], 0
    for seg in best.segments:
        parts.append(word[pos:pos + len(seg)])
        pos += len(seg)
    return parts


# ---------------------------------------------------------------------------
# Ek ekleme
# ---------------------------------------------------------------------------

# ad -> (normal kalıp, 3. kişi iyelikten sonraki kalıp)
SUFFIXES: Dict[str, Tuple[str, str]] = {
    "plural": ("lAr", "lAr"),
    "accusative": ("(y)I", "nI"),
    "dative": ("(y)A", "nA"),
    "locative": ("DA", "nDA"),
    "ablative": ("DAn", "nDAn"),
    "genitive": ("(n)In", "nIn"),
    "instrumental": ("(y)lA", "(y)lA"),
    "equative": ("CA", "nCA"),
    "p1sg": ("(I)m", "(I)m"),
    "p2sg": ("(I)n", "(I)n"),
    "p3sg": ("(s)I", "(s)I"),
    "p1pl": ("(I)mIz", "(I)mIz"),
    "p2pl": ("(I)nIz", "(I)nIz"),
    "p3pl": ("lArI", "lArI"),
}
_ALIASES = {
    "çoğul": "plural", "belirtme": "accusative", "yönelme": "dative", "bulunma": "locative",
    "ayrılma": "ablative", "ilgi": "genitive", "tamlayan": "genitive", "vasıta": "instrumental",
    "araç": "instrumental", "eşitlik": "equative", "benim": "p1sg", "senin": "p2sg", "onun": "p3sg",
    "bizim": "p1pl", "sizin": "p2pl", "onların": "p3pl",
}
# Türkçe karakter yazmadan da: yonelme, cogul, ayrilma...
_ALIASES_ASCII = {_ascii(k): v for k, v in _ALIASES.items()}
_LETTER_NAMES = {
    "a": "a", "b": "be", "c": "ce", "ç": "çe", "d": "de", "e": "e", "f": "fe", "g": "ge", "ğ": "yumuşakge",
    "h": "he", "ı": "ı", "i": "i", "j": "je", "k": "ke", "l": "le", "m": "me", "n": "ne", "o": "o", "ö": "ö",
    "p": "pe", "q": "kü", "r": "re", "s": "se", "ş": "şe", "t": "te", "u": "u", "ü": "ü", "v": "ve", "w": "ve",
    "x": "iks", "y": "ye", "z": "ze",
}
_NUMBER = re.compile(r"^%?[0-9]+([.,][0-9]+)*$")


def _pronounceable(s: str) -> bool:
    if not _has_vowel(s):
        return False
    run = 0
    for i, c in enumerate(s):
        run = 0 if _is_vowel(c) else run + 1
        if run >= 3 or (i == 1 and run == 2):
            return False
    return not (not _is_vowel(s[-1]) and not _is_vowel(s[-2]))


def _spoken(word: str) -> str:
    """Ek uyumu için kelimenin okunuşu: sayılar ve kısaltmalar."""
    if _NUMBER.match(word):
        last = re.split(r"[.,]", word.lstrip("%"))[-1]
        return number_to_words(int(last)).split(" ")[-1] if len(last) <= 18 else "bin"
    low = lower(word)
    if len(word) >= 2 and word == upper(word) and word != low:
        if len(word) <= 2 or not _pronounceable(low):
            return "".join(_LETTER_NAMES.get(c, c) for c in low)
    return low


def add_suffix(word: str, *suffixes: str) -> str:
    """Kelimeye Türkçe ses kurallarına uygun ek(ler) ekler.

    ``add_suffix("Ankara", "dative") -> "Ankara'ya"``,
    ``add_suffix("kitap", "accusative") -> "kitabı"``,
    ``add_suffix("ev", "plural", "p1pl", "locative") -> "evlerimizde"``.
    Türkçe adlar da kabul edilir: ``"yönelme"``, ``"belirtme"``, ``"bulunma"``...

    Özel adlar (büyük harfle başlayan), kısaltmalar ve sayılar kesme işaretiyle
    ayrılır: ``"Ahmet'e"``, ``"THY'ye"``, ``"NATO'ya"``, ``"5'e"``. Tamamı büyük harfle yazılmış
    kelimelerde ek de büyük harfle yazılır: ``"KİTAP" -> "KİTABA"``, ``"ANKARA" -> "ANKARA'YA"``.
    """
    if not word or not suffixes:
        return word
    names = []
    for s in suffixes:
        key = _ALIASES.get(lower(s)) or _ALIASES_ASCII.get(_ascii(lower(s))) or s
        if key not in SUFFIXES:
            raise ValueError(f"Bilinmeyen ek: {s!r}. Desteklenenler: {', '.join(SUFFIXES)}")
        names.append(key)

    caps = _all_caps_kind(word)
    if caps == "common":
        # Büyük harfle yazılmış cins isim: "KİTAP" -> "KİTAPLAR" (kesme işareti yok)
        return upper(add_suffix(lower(word), *names))
    if caps == "proper":
        # Büyük harfle yazılmış özel ad: "ANKARA" -> "ANKARA'YA" (ek de büyük harfle)
        return upper(add_suffix(word[:1] + lower(word[1:]), *names))
    if _NUMBER.match(word) or word[:1] != lower(word[:1]):
        ctx, out, after_p3 = _spoken(word), "", False
        for name in names:
            out += realize(SUFFIXES[name][1 if after_p3 else 0], ctx + out)
            after_p3 = name in ("p3sg", "p3pl")
        return word + "'" + out

    low = lower(word)
    if low in ("ben", "sen") and names[0] == "dative":
        return _attach(low[0] + "ana", low, None, names[1:])
    entries = [e for e in _by_lemma().get(low, []) if e.pos in "NAPM" and "p" not in e.flags]
    if not entries:
        return _attach(low, low, None, names)
    return _attach(_stem_of(entries[_main_entry(low, entries)], low), low, entries[_main_entry(low, entries)], names)


def _stem_of(e: Entry, low: str) -> str:
    return e.stem if "c" not in e.flags else low


@lru_cache(maxsize=20_000)
def _main_entry_cached(low: str) -> int:
    entries = [e for e in _by_lemma().get(low, []) if e.pos in "NAPM" and "p" not in e.flags]
    probes = [_attach(_stem_of(e, low), low, e, ["accusative"]) for e in entries]
    if len(set(probes)) < 2:
        return 0
    # Eş yazımlı kökler (hal: hali / halli / halı): belirtme hâli metinde en sık geçen ve kökü
    # bu kelime olarak çözümlenen kayıt seçilir; hiçbiri bilinmiyorsa sözlükteki ilk kayıt.
    forms = _forms()

    def score(out: str) -> int:
        found = _analyze_lower(out, False) if out in forms else []
        return forms[out] if found and found[0].lemma == low else 10**9

    return min(range(len(probes)), key=lambda i: (score(probes[i]), i))


def _main_entry(low: str, entries: List[Entry]) -> int:
    return _main_entry_cached(low) if len(entries) > 1 else 0


# Sözlükte küçük harfle de geçen kısaltmalar (Zemberek kısaltma listesinden): bunlar kesme işareti alır.
_ACRONYMS = {"NATO", "KOBİ", "GSMH"}


def _all_caps_kind(word: str) -> Optional[str]:
    """Tamamı büyük harfle yazılmış kelime: sözlükteki cins isim ("common"), özel ad ("proper")
    ya da kısaltma / bilinmeyen (None: "THY'ye" gibi küçük harfli ek alır).

    4 harften kısa yazımlar kısaltma sayılır (AB, PTT); "ab" gibi bir sözcükle karışmasın diye.
    """
    if len(word) < 4 or not word.isalpha() or word != upper(word) or word in _ACRONYMS:
        return None
    entries = _by_lemma().get(lower(word), [])
    if any("p" in e.flags and e.rank for e in entries):
        return "proper"
    if any(e.pos in "NAPM" and "p" not in e.flags for e in entries):
        return "common"
    if any("p" in e.flags for e in entries):
        return "proper"
    return None


def _attach(text: str, low: str, entry: Optional[Entry], names: List[str]) -> str:
    flags = entry.flags if entry else ""
    inverse = "h" in flags
    after_p3 = False
    for i, name in enumerate(names):
        tpl = SUFFIXES[name][1 if after_p3 else 0]
        if i == 0 and entry is not None:
            if entry.pos == "P" and low in ("o", "bu", "şu"):
                text = low + "n"
                tpl = tpl.replace("(y)", "").replace("(n)", "")
            elif low in ("su", "ne") and tpl[:3] in ("(y)", "(n)", "(s)") and name != "dative":
                text = low + "y"
                tpl = tpl[3:]
            else:
                s = realize(tpl, text, inverse)
                if s and _is_vowel(s[0]):
                    if "v" in flags:
                        text = _soften(text) or text
                    if "d" in flags and len(text) >= 3 and _is_vowel(text[-2]):
                        text = text[:-2] + text[-1]
                    if "2" in flags:
                        text = text + text[-1]
        s = realize(tpl, text, inverse)
        if _has_vowel(s):
            inverse = False
        text += s
        after_p3 = name in ("p3sg", "p3pl")
    return text


# ---------------------------------------------------------------------------
# Metin düzeyinde işlemler (dataset'ler için)
# ---------------------------------------------------------------------------


def _is_letter(ch: str) -> bool:
    return ch.isalpha() or (ch != "" and _category(ch).startswith("M"))


def _category(ch: str) -> str:
    import unicodedata

    return unicodedata.category(ch)


def tokenize(text: str) -> List[Tuple[str, str]]:
    """Metni ``(tür, parça)`` listesine böler. Tür: ``"word"``, ``"number"`` veya ``"punct"``.

    Kesme işaretli ekler kelimeyle birlikte kalır: ``"Ankara'ya"``, ``"2023'te"``.
    """
    out: List[Tuple[str, str]] = []
    # Hızlı yol: boşlukla ayrılmış parçaların çoğu yalnızca harftir.
    for chunk in text.split():
        if chunk.isalpha():
            out.append(("word", chunk))
        else:
            _scan(chunk, out)
    return out


def _scan(text: str, out: List[Tuple[str, str]]) -> None:
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if ch.isspace():
            i += 1
            continue
        start = i
        if _is_letter(ch) or ("0" <= ch <= "9"):
            kind = "word" if _is_letter(ch) else "number"
            if kind == "word":
                while i < n and _is_letter(text[i]):
                    i += 1
            else:
                while i < n and "0" <= text[i] <= "9":
                    i += 1
                while i + 1 < n and text[i] in ".," and "0" <= text[i + 1] <= "9":
                    i += 1
                    while i < n and "0" <= text[i] <= "9":
                        i += 1
            if i + 1 < n and text[i] in _APOSTROPHES and _is_letter(text[i + 1]):
                i += 1
                while i < n and _is_letter(text[i]):
                    i += 1
            out.append((kind, text[start:i]))
        else:
            out.append(("punct", ch))
            i += 1


def lemmatize_text(text: str, keep_punctuation: bool = False) -> str:
    """Metindeki her kelimeyi köküne indirip boşlukla birleştirir.

    ``"Kitaplarımızı okuyamadık." -> "kitap oku"``. Sayılar korunur (eki atılır),
    noktalama varsayılan olarak atılır.
    """
    parts = []
    for kind, tok in tokenize(text):
        if kind == "word":
            parts.append(lemma(tok))
        elif kind == "number":
            k = _proper_split(tok)
            parts.append(tok[:k] if k > 0 else tok)
        elif keep_punctuation:
            parts.append(tok)
    return " ".join(parts)


def segment_text(text: str, separator: str = "+") -> str:
    """Metindeki her kelimeyi kök ve eklerine ayırır; noktalama korunur.

    ``"Evlerimizde kaldık." -> "Ev+ler+imiz+de kal+dı+k ."``
    Yapay zekâ tokenizer eğitimi ve biçimbilim farkındalıklı ön işleme için.
    """
    parts = []
    for kind, tok in tokenize(text):
        parts.append(separator.join(segment(tok)) if kind == "word" else tok)
    return " ".join(parts)


# ---------------------------------------------------------------------------
# Türkçe karakter düzeltme: "cok guzel" -> "çok güzel"
# ---------------------------------------------------------------------------

_ASCII_INDEX: Optional[Dict[str, List[Tuple[str, Variant]]]] = None
_AMBIGUOUS = set("cgiosuCGIOSU")


def _ascii_index() -> Dict[str, List[Tuple[str, Variant]]]:
    global _ASCII_INDEX
    if _ASCII_INDEX is None:
        idx: Dict[str, List[Tuple[str, Variant]]] = {}
        for text, variants in _lexicon().items():
            key = _ascii(text)
            lst = idx.setdefault(key, [])
            for v in variants:
                lst.append((text, v))
        _ASCII_INDEX = idx
    return _ASCII_INDEX


_FORMS: Optional[Dict[str, int]] = None
FORM_BONUS = 3.0  # en sık biçimler listesinde olan yazım (başında > basında) için


def _forms() -> Dict[str, int]:
    global _FORMS
    if _FORMS is None:
        from importlib import resources

        text = resources.files("turkce_kit").joinpath("data/forms.txt").read_text("utf-8")
        words = [w for w in text.split("\n") if w and w[0] != "#"]
        _FORMS = {w: i for i, w in enumerate(words)}
    return _FORMS


def _form_bonus(surface: str) -> float:
    forms = _forms()
    rank = forms.get(surface)
    if rank is None:
        return 0.0
    return FORM_BONUS * (1.0 - rank / len(forms))


_FORM_LEMMA_RANK: Optional[Dict[str, int]] = None


def _form_lemma_rank() -> Dict[str, int]:
    """Sık biçimler listesindeki her kelimenin kökü -> en sık biçiminin sırası (oturuyor -> otur)."""
    global _FORM_LEMMA_RANK
    if _FORM_LEMMA_RANK is None:
        out: Dict[str, int] = {}
        for w, i in _forms().items():
            found = _analyze_lower(w, False)
            if found:
                out.setdefault(found[0].lemma, i + 1)
        _FORM_LEMMA_RANK = out
    return _FORM_LEMMA_RANK


def _lemma_rank(lem: str) -> int:
    ranks = [e.rank for e in _by_lemma().get(lower(lem), []) if e.rank]
    fr = _form_lemma_rank().get(lem)
    if fr is not None:
        ranks.append(fr)
    return min(ranks) if ranks else 10**6


def _surface_candidates(word: str, capitalized: bool) -> List[str]:
    """ASCII yazılmış kelimenin (küçük harf) Türkçe ek kurallarına uyan tüm yazımları."""
    idx = _ascii_index()
    out: Dict[str, None] = {}
    for k in range(len(word), 0, -1):
        entries = idx.get(word[:k])
        if not entries:
            continue
        for text, v in entries:
            e = v.entry
            if "p" in e.flags and not capitalized:
                continue
            start = "COMPOUND" if v.kind == "compound" else _START_LEMMA.get(e.lemma, _START[e.pos])
            found: list = []
            _walk(word, k, start, text, "h" in e.flags, e if e.pos == "V" else None,
                  None if v.kind in ("base", "compound") else v.kind, 0, found, [], [], 0.0, 0, 24, True)
            for _, segs, _, _ in found:
                out[text + "".join(segs)] = None
    return list(out)


def _restore_case(original: str, turkish: str) -> str:
    """Türkçe yazımı (küçük harf) özgün kelimenin büyük/küçük harf düzenine getirir."""
    return "".join(upper(t) if o != lower(o) else t for o, t in zip(original, turkish))


def _ascii_lower(word: str) -> str:
    """Karaktersiz metinde büyük I, İ de olabilir; bu yüzden I -> i (sonra ASCII karşılaştırılır)."""
    return lower(word.replace("I", "i"))


def _best_surface(original: str, capitalized: bool) -> Optional[str]:
    if len(original) > _MAX_WORD:
        return None
    low = _ascii_lower(original)
    asc = _ascii(low)
    best = None
    for surf in _surface_candidates(asc, capitalized):
        if len(surf) != len(low):
            continue
        # Girdide zaten Türkçe olan harfler korunmalı ("cok güzel" -> "güzel" değişmez)
        if any(o != a and o != t for o, a, t in zip(low, asc, surf)):
            continue
        found = _analyze_lower(surf, capitalized)
        if not found:
            continue
        # Girdide olmayan şapka eklenmez (milli -> milli, millî değil)
        out = "".join(t if o in "âîû" else _FOLD.get(t, t) for o, t in zip(low, surf))
        score = found[0].cost - _form_bonus(out)
        # Eşitlikte Türkçe harfi çok olan yazım (kır > kir, başak > basak): ASCII metinde daha olası
        changed = sum(1 for o, t in zip(asc, out) if o != t)
        key = (math.floor(score * 1e6 + 0.5), _lemma_rank(found[0].lemma), -changed, out)
        if best is None or key < best[0]:
            best = (key, out)
    return best[1] if best else None


def _spoken_root(root: str) -> str:
    """Ek uyumu için kökün okunuşu: ünlüsüz kısaltmalar harf adıyla okunur (TCK -> "tcka", CHP -> "chpe")."""
    low = lower(root)
    if root == upper(root) and not any(c in "aeıioöuü" for c in low) and low[-1:].isalpha():
        return low + ("a" if low[-1] == "k" else "e")
    return low


@lru_cache(maxsize=200_000)
def deasciify_word(word: str) -> str:
    """Türkçe karakterleri eksik yazılmış tek bir kelimeyi düzeltir. ``"gecirdik" -> "geçirdik"``

    Büyük/küçük harf korunur (``"ISIK" -> "IŞIK"``, ``"Istanbul" -> "İstanbul"``). Sözlükte
    karşılığı bulunamayan kelimeler olduğu gibi döner.
    """
    if not word or not any(c in _AMBIGUOUS for c in word):
        return word
    k = _proper_split(word)
    if k > 0:
        root, rest = word[:k], word[k + 1:]
        fixed_root = deasciify_word(root)
        if not rest or not all(c.isalpha() for c in rest):
            return fixed_root + word[k:]
        found: list = []
        low_rest = _ascii_lower(rest)
        _walk(_ascii(low_rest), 0, "NOM", _spoken_root(fixed_root), False, None, None, 0, found, [], [], 0.0, 0, 8, True)
        best = None
        for _, segs, cost, _ in found:
            surf = "".join(segs)
            if any(o != a and o != t for o, a, t in zip(low_rest, _ascii(low_rest), surf)):
                continue
            if best is None or cost < best[0]:
                best = (cost, surf)
        return fixed_root + word[k] + (_restore_case(rest, best[1]) if best else rest)
    if not all(c.isalpha() for c in word):
        return word
    surf = _best_surface(word, _is_capitalized(word))
    if surf is None:
        surf = _numeral_compound(_ascii_lower(word))
    return _restore_case(word, surf) if surf else word


# Bitişik yazılmış sayılar (onbeş, ikiyüzkırkyedi, ikibinüç): ASCII yazım -> Türkçe yazım
_NUMERALS = {"bir": "bir", "iki": "iki", "uc": "üç", "dort": "dört", "bes": "beş", "alti": "altı", "yedi": "yedi",
             "sekiz": "sekiz", "dokuz": "dokuz", "on": "on", "yirmi": "yirmi", "otuz": "otuz", "kirk": "kırk",
             "elli": "elli", "altmis": "altmış", "yetmis": "yetmiş", "seksen": "seksen", "doksan": "doksan",
             "yuz": "yüz", "bin": "bin", "milyon": "milyon", "milyar": "milyar"}


def _numeral_compound(low: str) -> Optional[str]:
    """Bitişik sayı: baştaki parçalar sayı kelimesi, son parça ekli bir sayı olabilir (onbeşinci)."""
    asc = _ascii(low)
    n = len(asc)
    if n > _MAX_WORD:
        return None

    def go(i: int, parts: int) -> Optional[str]:
        for k in range(min(n, i + 6), i + 1, -1):
            piece = asc[i:k]
            tr = _NUMERALS.get(piece)
            if tr is None:
                continue
            if k == n:
                return tr if parts >= 1 else None
            rest = go(k, parts + 1)
            if rest is not None:
                return tr + rest
        if parts >= 1 and i < n:
            # son parça: ekli sayı (beşinci, yediye, üçte)
            last = _best_surface(asc[i:], False)
            if last is not None and any(last.startswith(t) for t in _NUMERALS.values()):
                return last
        return None

    out = go(0, 0)
    if out is None or len(out) != n:
        return None
    if any(o != a and o != t for o, a, t in zip(low, asc, out)):
        return None
    return out


def _word_spans(text: str) -> List[Tuple[int, int]]:
    """tokenize() ile aynı kurallarla kelime parçalarının [başlangıç, bitiş) konumları."""
    spans: List[Tuple[int, int]] = []
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if _is_letter(ch):
            start = i
            while i < n and _is_letter(text[i]):
                i += 1
            if i + 1 < n and text[i] in _APOSTROPHES and _is_letter(text[i + 1]):
                i += 1
                while i < n and _is_letter(text[i]):
                    i += 1
            spans.append((start, i))
        elif "0" <= ch <= "9":
            while i < n and "0" <= text[i] <= "9":
                i += 1
            while i + 1 < n and text[i] in ".," and "0" <= text[i + 1] <= "9":
                i += 1
                while i < n and "0" <= text[i] <= "9":
                    i += 1
            if i + 1 < n and text[i] in _APOSTROPHES and _is_letter(text[i + 1]):
                i += 1
                while i < n and _is_letter(text[i]):
                    i += 1
        else:
            i += 1
    return spans


_QUESTION = re.compile(r"m[iu](s[iu]n|y[iu]m|y[iu]z|s[iu]n[iu]z|yd[iu]|yd[iu]m|yd[iu]n|yd[iu]k|yd[iu]n[iu]z|"
                       r"yd[iu]lar|ym[iu]s|d[iu]r)?")


def _question_particle(word: str, prev: str) -> Optional[str]:
    """Ayrı yazılan soru eki (mi, misin, miydi...) önceki kelimeye uyar: geldin mi, yaptın mı."""
    if not prev or not all("a" <= c <= "z" or "A" <= c <= "Z" for c in word):
        return None
    low = word.lower()
    if not _QUESTION.fullmatch(low):
        return None
    template = "".join("I" if c in "iu" else ("A" if c in "ae" else c) for c in low)
    if template.endswith("ymIs"):
        template = template[:-1] + "ş"
    return _restore_case(word, realize(template, lower(prev)))


# E-posta ve web adresi içeren parçalar (yalnızca ASCII boşluklarla ayrılır; TS sürümüyle aynı)
_CHUNK = re.compile(r"[^ \t\n\r\f\v]+")
_SENTENCE_END = set(".!?\n")


@lru_cache(maxsize=200_000)
def _known_ascii(word: str) -> bool:
    """Kelime Türkçe olarak (karaktersiz yazımıyla) tanınıyor mu?"""
    if _proper_split(word) > 0:
        word = word[: _proper_split(word)]
    if not all(c.isalpha() for c in word):
        return False
    return _best_surface(word, _is_capitalized(word)) is not None


def deasciify(text: str) -> str:
    """Türkçe karakterleri eksik yazılmış metni düzeltir; boşluk ve noktalama korunur.

    ``"Cok guzel bir gun gecirdik, Istanbul'da hava sicakti." ->
    "Çok güzel bir gün geçirdik, İstanbul'da hava sıcaktı."``

    - Birden çok doğru yazım varsa (aci: acı / açı) en sık kullanılanı seçilir; su/şu, on/ön,
      yani/yanı gibi sık belirsizliklerde sonraki kelimeye bakılır. Ayrı yazılan soru eki önceki
      kelimeye uydurulur (geldin mi, yaptın mı). Bitişik sayılar (onbes -> onbeş) da düzeltilir.
    - Cümle zaten Türkçe karakterlerle yazılmışsa kendi haliyle geçerli ASCII kelimeler değişmez.
    - Zaten Türkçe karakterle yazılmış harfler değişmez; tanınmayan kelimelere dokunulmaz.
    - E-posta ve web adresleri, tek harflik kelimeler ve kelimelerinin çoğu Türkçe olarak
      tanınmayan cümleler (ör. İngilizce) olduğu gibi bırakılır.
    """
    spans = _word_spans(text)
    if "@" in text or "://" in text or "www." in text:
        skipped = bytearray(len(text))
        for m in _CHUNK.finditer(text):
            chunk = m.group(0)
            if "@" in chunk or "://" in chunk or "www." in chunk:
                skipped[m.start():m.end()] = b"\x01" * len(chunk)
        spans = [(a, b) for a, b in spans if not skipped[a]]
    # Cümle cümle: kelimelerin yarısından azı Türkçe tanınıyorsa (en az 3 kelimelik cümlede) dokunma.
    keep = [True] * len(spans)
    typed = [False] * len(spans)  # cümle zaten Türkçe karakterle yazılmış
    group: List[int] = []
    last = 0
    for idx, (a, b) in enumerate(spans + [(len(text), len(text))]):
        if idx == len(spans) or any(c in _SENTENCE_END for c in text[last:a]):
            words = [i for i in group if spans[i][1] - spans[i][0] > 1]
            if len(words) >= 3:
                known = sum(1 for i in words if _known_ascii(text[spans[i][0]:spans[i][1]]))
                if known * 2 < len(words):
                    for i in group:
                        keep[i] = False
            # Kelimelerin en az dörtte biri (en az 2) Türkçe harf içeriyorsa metin Türkçe klavyeyle
            # yazılmıştır: ASCII kelime kendi haliyle geçerliyse (su, oturuyor) değiştirilmez.
            tr = sum(1 for i in words if any(c in _TURKISH_CHARS for c in text[spans[i][0]:spans[i][1]]))
            if tr >= 2 and tr * 4 >= len(words):
                for i in group:
                    typed[i] = True
            group = []
        if idx < len(spans):
            group.append(idx)
            last = b
    fixed_words: List[str] = []
    last = 0
    prev = ""
    for i, ((start, end), ok) in enumerate(zip(spans, keep)):
        gap = text[last:start]
        word = text[start:end]
        fixed = word
        if ok and end - start > 1 and not (typed[i] and _valid_as_is(word)):
            q = _question_particle(word, prev) if prev and last and not gap.strip() else None
            fixed = q if q is not None else deasciify_word(word)
        fixed_words.append(fixed)
        prev = fixed
        last = end
    # Bağlama bakan küçük kurallar (su/şu, on/ön, yani/yanı): sonraki kelimeye göre
    for i, ((start, end), ok) in enumerate(zip(spans, keep)):
        if not ok or end - start > 4 or typed[i]:
            continue
        nxt = None
        if i + 1 < len(spans) and not any(c in _SENTENCE_END for c in text[end:spans[i + 1][0]]):
            nxt = fixed_words[i + 1]
        alt = _context_choice(text[start:end], nxt)
        if alt is not None:
            fixed_words[i] = alt
    parts = []
    last = 0
    for (start, end), fixed in zip(spans, fixed_words):
        parts.append(text[last:start])
        parts.append(fixed)
        last = end
    parts.append(text[last:])
    return "".join(parts)


_TURKISH_CHARS = set("çğıöşüÇĞİÖŞÜ")


def _valid_as_is(word: str) -> bool:
    """Kelime yazıldığı haliyle (ASCII) geçerli bir Türkçe kelime mi?"""
    if not all(c.isalpha() for c in word) or any(c in _TURKISH_CHARS for c in word):
        return False
    return bool(_analyze_lower(_ascii_lower(word), _is_capitalized(word)))


# "ön" ancak bu kelimelerden önce (ön plan, ön sıra, ön koşul...); öbür durumlarda sayı "on"
_ON_FRONT = ("plan", "sira", "sart", "kosul", "yargi", "hazirlik", "odeme", "gorusme", "secim", "inceleme",
             "calisma", "kapi", "cam", "bahce", "ayak", "koltuk", "taraf", "cephe", "soz", "kayit", "izin",
             "rapor", "bilgi", "test", "onay", "eleme", "teker", "deger", "gorus", "kosu", "hat", "yuz",
             "kol", "dis", "ic", "safha", "asama", "hesap", "protokol", "anlasma", "lisans")
# Sonraki kelime bunlardan biriyse "su" (su ile, su gibi, su ve ...); "şu" işaret sıfatıdır
_SU_NEXT = {"ve", "ile", "gibi", "da", "de", "icin", "ya", "veya", "yoksa", "bile", "mi", "ki", "dahi"}


def _context_choice(word: str, nxt: Optional[str]) -> Optional[str]:
    """Tek başına belirsiz birkaç sık kelimede sonraki kelimeye bakarak seçim yapar."""
    if not all("a" <= c <= "z" or "A" <= c <= "Z" for c in word):
        return None
    low = word.lower()
    n = _ascii(_ascii_lower(nxt)) if nxt else None
    if low == "yani":
        choice = "yanı" if n in ("sira", "sirada") else "yani"
    elif low == "on":
        choice = "ön" if n and n.startswith(_ON_FRONT) else "on"
    elif low == "su":
        if n is None or n in _SU_NEXT:
            choice = "su"
        else:
            found = _analyze_lower(lower(nxt), _is_capitalized(nxt)) if nxt.isalpha() else []
            # "su" sonrası fiil (su içtim) ya da iyelikli isim (su bardağı); "şu" ise ismi niteler (şu an)
            choice = "su" if found and (found[0].pos == "V" or any(m in ("p3sg", "p3pl") for m in found[0].morphemes)) else "şu"
    else:
        return None
    return _restore_case(word, choice)
