"""Kök bulma doğruluğunu Universal Dependencies Türkçe ağaç bankalarıyla ölçer.

    git clone --depth 1 https://github.com/UniversalDependencies/UD_Turkish-BOUN
    git clone --depth 1 https://github.com/UniversalDependencies/UD_Turkish-IMST
    python tools/evaluate.py UD_Turkish-BOUN/tr_boun-ud-test.conllu UD_Turkish-IMST/tr_imst-ud-test.conllu

İçerik kelimeleri (isim, fiil, sıfat, özel ad, zarf, zamir) üzerinden, büyük/küçük harf ve
şapka (â, î, û) farkı gözetmeden kelime kelime tam eşleşme oranını verir.
"""

import collections
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python" / "src"))

import turkce_kit as tk  # noqa: E402

CONTENT = {"NOUN", "VERB", "ADJ", "PROPN", "ADV", "PRON"}


def norm(x: str) -> str:
    return tk.lower(x.replace("_", "")).replace("â", "a").replace("î", "i").replace("û", "u")


def main(paths):
    rows = []
    for p in paths:
        for line in open(p, encoding="utf-8"):
            if not line.strip() or line.startswith("#"):
                continue
            c = line.rstrip("\n").split("\t")
            if "-" in c[0] or "." in c[0] or c[3] not in CONTENT:
                continue
            rows.append((c[1], c[2], c[3]))
    t = time.time()
    pred = [tk.lemma(f) for f, _, _ in rows]
    dt = time.time() - t
    ok = [norm(p) == norm(g) for p, (_, g, _) in zip(pred, rows)]
    base = sum(norm(f) == norm(g) for f, g, _ in rows)
    print(f"{len(rows):,} içerik kelimesi")
    print(f"  kelimeyi olduğu gibi bırakmak: {base / len(rows):.1%}")
    print(f"  turkce-kit:                    {sum(ok) / len(rows):.1%}  ({len(rows) / dt:,.0f} kelime/sn)")
    by = collections.defaultdict(lambda: [0, 0])
    for good, (_, _, u) in zip(ok, rows):
        by[u][0] += good
        by[u][1] += 1
    for u, (a, b) in sorted(by.items()):
        print(f"    {u:6} {a / b:.1%}")


if __name__ == "__main__":
    main(sys.argv[1:])
