"""Zemberek sözlüğünü turkce-kit'in ortak sözlük biçimine (spec/lexicon.tsv) çevirir.

Kaynak: https://github.com/ahmetaa/zemberek-nlp  (Apache License 2.0)
    morphology/src/main/resources/tr/master-dictionary.dict
    morphology/src/main/resources/tr/non-tdk.dict

Kullanım:
    python tools/build_lexicon.py <zemberek/tr klasörü>

    morphology/src/main/resources/tr/proper.dict, person-names.dict, proper-from-corpus.dict
                                                                   (özel adlar; yalnızca büyük harfle yazılınca)
    morphology/src/main/resources/tr/first-10K                     (en sık 10.000 kelime)

Çıktı satır biçimi (sekmeyle ayrılmış; sondaki boş sütunlar yazılmaz):
    lemma  gövde  tür  bayraklar  sıklık
gövde: lemmanın küçük harfli halinden farklıysa yazılır (ör. fiilde "oku", birleşik isimde "acemboru")
sıklık: kelimenin en sık 10.000 kelime listesindeki sırası (yoksa boş)
tür: N isim, A sıfat, D zarf, V fiil, P zamir, M sayı, X çekimsiz (bağlaç, edat, ünlem...)
bayraklar:
    v  ünsüz yumuşaması (kitap -> kitabı)      d  ünlü düşmesi (ağız -> ağzı)
    2  ünsüz ikizleşmesi (hak -> hakkı)         h  ters ünlü uyumu (saat -> saate)
    a  geniş zaman -Ar (yaz-ar)                 i  geniş zaman -Ir (gel-ir)
    t  ettirgen -t (oku-t)                      n  edilgen -In/-n (oku-n, bil-in)
    c  P3 iyelikli birleşik isim (gövde = kökler birleşik, ör. acemboru)
    p  özel ad (Türkiye, Ahmet)
"""

import re
import sys
from pathlib import Path

VOWELS = set("aeıioöuüâîû")
STOPS = set("pçtkg")
POS_MAP = {
    "Noun": "N", "Adj": "A", "Adv": "D", "Verb": "V", "Pron": "P", "Num": "M",
    "Conj": "X", "Postp": "X", "Interj": "X", "Det": "X", "Dup": "X", "Ques": "X", "Punc": None,
}


def turkish_lower(w):
    return w.replace("I", "ı").replace("İ", "i").lower()


def vowel_count(w):
    return sum(c in VOWELS for c in w)


def parse_line(line):
    line = line.split("##")[0].strip()
    if not line or line.startswith("#"):
        return None
    m = re.match(r"^(\S+)\s*(?:\[(.*)\])?\s*$", line)
    if not m:
        return None
    word, meta = m.group(1), m.group(2) or ""
    data = {}
    for part in meta.split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            data[k.strip()] = v.strip()
    return word, data


def entry(word, data, proper=False):
    pos_raw = data.get("P", "")
    primary = pos_raw.split(",")[0].strip() if pos_raw else ""
    attrs = {a.strip() for a in data.get("A", "").split(",") if a.strip()}
    if not primary:
        primary = "Verb" if re.search(r"(mak|mek)$", word) and len(word) > 3 else "Noun"
    pos = POS_MAP.get(primary)
    if pos is None:
        return None
    if "Abbreviation" in pos_raw or "Vulgar" in attrs or "Dummy" in attrs:
        return None
    if proper:
        if not word[:1].isupper() or any(ch.isupper() for ch in word[1:]) or not word.isalpha():
            return None
        pos = "N"
        primary = "Noun"
    elif "Prop" in pos_raw or any(ch.isupper() or ch.isdigit() for ch in word) or "-" in word:
        return None

    flags = set()
    stem = word
    if pos == "V":
        stem = word[:-3]
        if not stem:
            return None
        vc = vowel_count(stem)
        last = stem[-1]
        if "Voicing" in attrs:
            flags.add("v")
        aor_a = "Aorist_A" in attrs
        aor_i = "Aorist_I" in attrs
        if vc > 1 and not aor_a:
            aor_i = True
        if vc == 1 and not aor_i:
            aor_a = True
        flags.add("a" if aor_a and not aor_i else "i")
        if last in VOWELS or last == "l":
            flags.add("n")
        if last in VOWELS or (last in "lr" and vc > 1):
            flags.add("t")
    elif proper:
        flags.add("p")
        low = turkish_lower(word)
        if "LastVowelDrop" in attrs:
            flags.add("d")
        stem = low
    elif pos in ("N", "A"):
        last = stem[-1]
        vc = vowel_count(stem)
        if "CompoundP3sg" in attrs:
            roots = data.get("Roots", "")
            if not roots:
                return None
            flags.add("c")
            stem = roots.replace("-", "")
        voicing = "Voicing" in attrs
        if (vc > 1 and last in STOPS and "NoVoicing" not in attrs and "InverseHarmony" not in attrs):
            voicing = True
        if (word.endswith("nk") or word.endswith("og")) and "NoVoicing" not in attrs:
            voicing = True
        if voicing and "c" not in flags:
            flags.add("v")
        if "LastVowelDrop" in attrs:
            flags.add("d")
        if "Doubling" in attrs:
            flags.add("2")
        if "InverseHarmony" in attrs:
            flags.add("h")
    lemma = word[:-3] if pos == "V" else word
    return lemma, stem, pos, "".join(sorted(flags))


def main(src):
    src = Path(src)
    rows = {}
    for name, proper in (("master-dictionary.dict", False), ("non-tdk.dict", False),
                         ("proper.dict", True), ("person-names.dict", True),
                         ("proper-from-corpus.dict", True)):
        for line in (src / name).read_text("utf-8").splitlines():
            parsed = parse_line(line)
            if not parsed:
                continue
            e = entry(*parsed, proper=proper)
            if e:
                rows[(e[0], e[1], e[2], e[3])] = e
    ranks = {}
    for i, w in enumerate((src / "first-10K").read_text("utf-8").split("\n"), 1):
        ranks.setdefault(turkish_lower(w.strip()), i)

    # Birleşik isimlerin gövdesi, son kökün ses özelliklerini taşır (âdemoğul -> âdemoğlu).
    by_stem = {}
    for lemma, stem, pos, flags in rows.values():
        if pos in ("N", "A") and "c" not in flags:
            by_stem.setdefault(stem, set()).update(flags)
    final = []
    seen = set()
    for lemma, stem, pos, flags in rows.values():
        if "c" in flags:
            extra = set()
            for size in range(len(stem) - 1, 1, -1):
                tail = stem[-size:]
                if tail in by_stem:
                    extra = by_stem[tail] & set("d2h")
                    break
            flags = "".join(sorted(set(flags) | extra))
        row = (lemma, stem, pos, flags)
        if row not in seen:
            seen.add(row)
            final.append(row)

    out = Path(__file__).resolve().parents[1] / "spec" / "lexicon.tsv"
    def fold(w):
        return w.replace("â", "a").replace("î", "i").replace("û", "u")

    plain_lemmas = {turkish_lower(r[0]) for r in final}

    def rank(lemma, stem, pos):
        # Fiillerde yalın gövde (ör. "yapılan") başka bir kelimenin çekimli hali olabileceği için
        # sadece mastar biçimine (yapılanmak) bakılır.
        keys = [turkish_lower(lemma), stem]
        if pos == "V":
            last = next((c for c in reversed(stem) if c in VOWELS), "e")
            keys = [stem + ("mak" if fold(last) in "aıou" else "mek")]
        # Şapkalı kelime (millî) şapkasız biçimin sıklığını alır; ama şapkasız biçim başka bir
        # kelimeyse (âmâ / ama) almaz.
        keys += [fold(k) for k in keys if fold(k) not in plain_lemmas]
        found = [ranks[k] for k in keys if k in ranks]
        return str(min(found)) if found else "0"

    # Sözlükteki sıra korunur: aynı kelimenin ilk kaydı asıl anlamdır (ör. kalp -> kalbe).
    # Yer kazanmak için: gövde lemmanın küçük harfli haliyle aynıysa ve sıklık 0 ise boş yazılır.
    common_lemmas = {turkish_lower(r[0]) for r in final if "p" not in r[3]}

    def row(r):
        lemma, stem, pos, flags = r
        # Özel ad, aynı yazılan bir cins kelimenin (olur, başak) sıklığını almaz.
        rk = "0" if "p" in flags and turkish_lower(lemma) in common_lemmas else rank(lemma, stem, pos)
        return "\t".join((lemma, "" if stem == turkish_lower(lemma) else stem, pos, flags,
                          "" if rk == "0" else rk)).rstrip("\t")

    lines = [row(r) for r in final]
    header = "# turkce-kit sözlüğü. Kaynak: Zemberek-NLP (Apache 2.0). tools/build_lexicon.py ile üretilir.\n"
    out.write_text(header + "\n".join(lines) + "\n", "utf-8")
    print(f"{len(lines)} kayıt -> {out}")

    # En sık 10.000 kelime biçimi (sırayla). Türkçe karakter düzeltmede iki geçerli yazımdan
    # (başında / basında) hangisinin daha sık olduğunu bilmek için.
    forms, seen_forms = [], set()
    for w in (src / "first-10K").read_text("utf-8").split("\n"):
        w = turkish_lower(w.strip())
        if w and w.isalpha() and w not in seen_forms:
            seen_forms.add(w)
            forms.append(w)
    fout = out.parent / "forms.txt"
    fout.write_text("# En sık kelime biçimleri, sıklık sırasıyla. Kaynak: Zemberek-NLP first-10K (Apache 2.0).\n"
                    + "\n".join(forms) + "\n", "utf-8")
    print(f"{len(forms)} biçim -> {fout}")


if __name__ == "__main__":
    main(sys.argv[1])
