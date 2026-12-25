"""Kelimelere bölme ve gereksiz kelimeleri (stopword) ayıklama.

Bu modül TypeScript sürümüyle (js/src/words.ts) birebir aynı mantıkla yazılmıştır.
"""

from typing import FrozenSet, Iterable, List, Optional

from ._case import lower
from ._morph import tokenize
from ._text import to_ascii

__all__ = ["words", "remove_stopwords", "STOPWORDS"]

# Olumsuzluk bildirenler (değil, yok, hiç) ve "var" bilerek yoktur: çıkarılırsa cümlenin anlamı ters döner.
STOPWORDS: FrozenSet[str] = frozenset(
    "acaba ama ancak artık aslında az bana bazen bazı bazıları belki ben benden beni benim beri bile bir biraz birçok "
    "biri birkaç birşey biz bizden bize bizi bizim böyle böylece bu buna bunda bundan bunlar bunları bunların bunu bunun "
    "burada çok çünkü da daha de defa diğer diye dolayı en fakat falan filan gibi göre hala hâlâ hangi hatta hem henüz hep "
    "hepsi her herhangi herkes herkesin için ile ise işte kadar karşın kendi kendine kendini ki kim kime kimi kimse "
    "madem mi mı mu mü nasıl ne neden nedenle nerde nerede nereye neyse niçin niye o olan olarak ona ondan onlar onlardan "
    "onları onların onu onun orada oysa öyle pek rağmen sadece sanki sen senden seni senin siz sizden size sizi sizin "
    "sonra şayet şey şeyi şeyler şimdi şöyle şu şuna şunda şundan şunlar şunu şunun tabii tüm üzere ve veya ya yani "
    "yine yoksa zaten zira".split()
)
# Türkçe karaktersiz yazılmış biçimler de atılır (icin, cok); "su", "iste", "sunu" gibi başka kelime olanlar hariç.
_ASCII = frozenset(to_ascii(w) for w in STOPWORDS) - set("su suna sunda sundan sunu sunun iste".split())


def words(text: str) -> List[str]:
    """Metni kelimelerine böler, noktalamayı atar. ``"Ankara'ya gittik, 2 gün kaldık." -> ["Ankara'ya", "gittik", "2", "gün", "kaldık"]``"""
    return [tok for kind, tok in tokenize(text) if kind != "punct"]


def remove_stopwords(text: str, stopwords: Optional[Iterable[str]] = None) -> str:
    """Gereksiz kelimeleri ve noktalamayı atar. ``"Bu kitap çok güzel ve ucuz." -> "kitap güzel ucuz"``

    "değil", "yok", "hiç" gibi olumsuzluk bildiren kelimeler korunur. Kendi listenizi ``stopwords`` ile verin.
    """
    if stopwords is None:
        return " ".join(w for w in words(text) if lower(w) not in STOPWORDS and lower(w) not in _ASCII)
    own = {lower(w) for w in stopwords}
    return " ".join(w for w in words(text) if lower(w) not in own)
