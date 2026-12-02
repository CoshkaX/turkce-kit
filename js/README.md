# turkce-kit

Türkçe metin araçları: **kök bulma, eklere ayırma, ek ekleme**, Türkçeye uygun harf dönüşümü ve sıralama, sayıyı/tutarı yazıya çevirme, TCKN/VKN/IBAN/plaka/telefon doğrulama. **Python ve TypeScript için aynı API**, milyonlarca satırlık CSV/JSONL dosyaları için komut satırı aracı.

```text
lemma("kitaplarımızdan")          → "kitap"
lemma("gidiyorlardı")             → "git"
segment("evlerimizdekiler")       → ["ev", "ler", "imiz", "de", "ki", "ler"]
add_suffix("Ankara", "dative")    → "Ankara'ya"
add_suffix("kitap", "accusative") → "kitabı"
add_suffix("THY", "dative")       → "THY'ye"
lower("IŞIK")                     → "ışık"        (Python'un kendi .lower()'ı "işik" verir)
sort(["şeker", "su", "çay"])      → ["çay", "su", "şeker"]
amount_to_words("1.234,56")       → "bin iki yüz otuz dört lira elli altı kuruş"
```

- **Dataset'ler için:** `turkce-kit process veri.csv -o cikti.csv -c yorum --op lemma`. Dosya akış olarak işlenir, bellekte tutulmaz; CSV/TSV/JSONL/Parquet ve `.gz` desteklenir.
- **Doğruluk:** Kök bulmada elle işaretlenmiş Türkçe veride **%91,7**. Zemberek aynı veride %84,8 ([ölçüm](#doğruluk)).
- **İki dil, tek gerçek:** Python ve TypeScript sürümleri aynı test dosyalarından byte byte aynı çıktıyla geçer.
- **Bağımlılık yok.** Sözlük pakete gömülüdür, internet gerekmez.

## Kurulum

```bash
pip install turkce-kit              # Python 3.10+   (Parquet için: pip install "turkce-kit[parquet]")
npm install turkce-kit              # Node 18+, tarayıcı; ESM + CommonJS + TypeScript tipleri
```

## Dataset'ler: komut satırı

Her `--op`, kendinden önce yazılan `-c` sütun(lar)ına uygulanır ve sonuç yeni bir sütuna yazılır:

```bash
turkce-kit process yorumlar.csv -o cikti.csv -c yorum --op lemma --op segment -c sehir --op suffix:locative
```

| yorum | sehir | yorum_lemma | yorum_segment | sehir_suffix_locative |
|---|---|---|---|---|
| Kitaplarımızı okuyamadık. | Ankara | kitap oku | Kitap+lar+ımız+ı oku+yama+dı+k . | Ankara'da |

```bash
turkce-kit ops                                   # tüm işlemleri listeler
turkce-kit process veri.jsonl.gz -o cikti.jsonl.gz -c metin --op lemma --workers 8
turkce-kit process musteri.csv -o cikti.csv -c tc --op tckn -c tel --op phone -c iban --op iban
turkce-kit process veri.csv -o cikti.csv -c metin --op kök --in-place      # sütunun kendisini değiştir
turkce-kit lemma "Gidiyorlardı ama gelemediler"                            # → git ama gel
```

| İşlem (`--op`) | Ne yapar |
|---|---|
| `lemma` (`kök`) | Her kelimeyi köküne indirir: "Kitaplarımızı okuduk" → "kitap oku" |
| `segment` (`ekler`) | Kök ve eklerine ayırır: "evlerimizde" → "ev+ler+imiz+de" (`segment:\|` ile ayraç değişir) |
| `suffix:EK` | Ek ekler: `suffix:dative` → "Ankara'ya", `suffix:plural+locative` → "evlerde" |
| `lower`, `upper`, `title` | Türkçeye uygun harf dönüşümü |
| `ascii`, `slug` | "Çağrı" → "Cagri", "Kâğıt Fiyatları" → "kagit-fiyatlari" |
| `number_words`, `amount_words[:USD]` | "1234" → "bin iki yüz otuz dört", "123,45" → "yüz yirmi üç lira kırk beş kuruş" |
| `tckn`, `vkn` | Geçerli mi: `true` / `false` |
| `iban`, `phone`, `plate` | Biçimlendirir, geçersizse boş bırakır |

- **Biçim:** Uzantıdan anlaşılır (`.csv`, `.tsv`, `.jsonl`, `.parquet`, sonuna `.gz` eklenebilir).
- **CSV:** Kodlama (UTF-8 ya da Türkçe Windows/Excel'in Windows-1254'ü) ve ayraç (`,` `;` sekme `|`) otomatik bulunur. Çıktıyı Excel'de açacaksanız `--bom` ekleyin.
- **JSONL:** Satırın geri kalanına dokunulmaz; büyük sayılar ve `1.0` gibi değerler bozulmaz.
- **Hatalı hücreler:** İşlenemeyen hücreler (ör. geçersiz tutar) boş bırakılır, sayısı sonda raporlanır.
- **Hız:** 1 milyon cümlelik CSV'de kök bulma, Python'da tek çekirdekle yaklaşık 50 saniye sürer. `--workers N` ile çekirdek sayısına göre hızlanır. Node sürümü tek çekirdekle Python'dan yaklaşık 2–3 kat hızlıdır.

### Python'dan, pandas ve Hugging Face ile

```python
from turkce_kit.dataset import process_file, get_op

process_file("yorumlar.csv", "cikti.csv", pairs=[("yorum", "lemma"), ("sehir", "suffix:dative")], workers=4)

df["yorum_kok"] = df["yorum"].map(get_op("lemma"))                        # pandas

ds = ds.map(lambda b: {"kok": [tk.lemmatize_text(x) for x in b["metin"]]},  # Hugging Face datasets
            batched=True, num_proc=8)
```

### Node'dan

```ts
import { processFile } from "turkce-kit/dataset";
await processFile("yorumlar.csv", "cikti.csv", { pairs: [["yorum", "lemma"]] });
```

## Kök bulma ve eklere ayırma

```python
import turkce_kit as tk

tk.lemma("okuyamıyorum")             # "oku"     (fiiller mastar eki olmadan döner)
tk.lemma("Türkiye'nin")              # "Türkiye"
tk.lemma("tweetlerimizden")          # "tweet"   (sözlükte olmayan kelimelerde isim ekleri tahminle ayrılır)
tk.lemmatize_text("Kitaplarımızı okuyamadık.")  # "kitap oku"
tk.segment_text("Evlerimizde kaldık.")          # "Ev+ler+imiz+de kal+dı+k ."
tk.analyze("evlerimizde")[0]         # Analysis(lemma='ev', pos='N', morphemes=('pl', 'p1pl', 'loc'), segments=('ev', 'ler', 'imiz', 'de'), ...)
```

**Yapay zekâ için neden önemli?** Büyük dil modellerinin tokenizer'ları Türkçe kelimeleri çoğu zaman anlamsız yerlerden böler: GPT-4o "kitap" kelimesini `kit·ap`, "kitabı" kelimesini `kit·abı` olarak görür. `segment_text` ile metni kök ve ek sınırlarından bölerek tokenizer eğitebilir ya da dataset hazırlayabilirsiniz. `lemmatize_text` ile de "kitabı", "kitaplarımızdan", "kitapta" gibi biçimleri aramada (RAG) aynı köke indirebilirsiniz.

Yöntem: Kelimenin başındaki olası kökler 32.000+ kökten oluşan sözlükte aranır. Kalan kısım Türkçe ek sırasına ve ses kurallarına (ünlü uyumu, ünsüz yumuşaması, ünlü düşmesi, kaynaştırma harfleri) birebir uyuyorsa aday olur. Adaylar arasından ek ve kök sıklığına göre en olası olan seçilir. Bağlama bakılmaz: "yüzü" hem *yüz* (sayı) hem *yüz* (surat) olabilir, ikisi de aynı köke iner.

## Ek ekleme

```python
tk.add_suffix("Ahmet", "dative")                   # "Ahmet'e"
tk.add_suffix("saat", "dative")                    # "saate"     (ters ünlü uyumu)
tk.add_suffix("ağız", "accusative")                # "ağzı"      (ünlü düşmesi)
tk.add_suffix("ev", "plural", "p1pl", "locative")  # "evlerimizde"
tk.add_suffix("NATO", "dative")                    # "NATO'ya"   (kelime gibi okunan kısaltma)
tk.add_suffix("ABD", "locative")                   # "ABD'de"    (harf harf okunan kısaltma)
tk.add_suffix("%50", "dative")                     # "%50'ye"    (yüzde elli)
tk.add_suffix("İzmir", "yönelme")                  # "İzmir'e"   (Türkçe ek adları da olur)
```

Ekler: `plural` (çoğul), `accusative` (belirtme), `dative` (yönelme), `locative` (bulunma), `ablative` (ayrılma), `genitive` (ilgi), `instrumental` (vasıta), `equative` (eşitlik), `p1sg` … `p3pl` (iyelik: benim … onların).

Büyük harfle başlayan kelimeler özel ad sayılır ve kesme işaretiyle ayrılır. Cins isimleri küçük harfle verin: `"kitap"` → "kitaba".

## Diğer fonksiyonlar

| Python | TypeScript | Ne yapar |
|---|---|---|
| `lower`, `upper` | `lower`, `upper` | Türkçe kurallarıyla büyük/küçük harf (I↔ı, İ↔i) |
| `title` | `title` | Kelime başlarını büyütür; kesme işaretinden sonra büyütmez |
| `equals_ignore_case` | `equalsIgnoreCase` | Büyük/küçük harf duyarsız karşılaştırma |
| `sort`, `compare`, `sort_key` | `sort`, `compare`, `sortKey` | Türk alfabesine göre sıralama |
| `slugify`, `to_ascii` | `slugify`, `toAscii` | URL dostu ad, Türkçe harfleri ASCII'ye çevirme |
| `number_to_words`, `amount_to_words` | `numberToWords`, `amountToWords` | Sayıyı ve tutarı yazıya çevirme (TRY, USD, EUR, GBP) |
| `is_valid_tckn`, `is_valid_vkn` | `isValidTckn`, `isValidVkn` | T.C. Kimlik No ve Vergi Kimlik No algoritma kontrolü |
| `is_valid_iban`, `format_iban` | `isValidIban`, `formatIban` | IBAN doğrulama ve 4'erli gruplama |
| `normalize_plate`, `normalize_phone` | `normalizePlate`, `normalizePhone` | Plakayı "34 ABC 123", telefonu "+90…" biçimine getirir |
| `lemma`, `lemmatize_text`, `analyze` | `lemma`, `lemmatizeText`, `analyze` | Kök bulma |
| `segment`, `segment_text`, `tokenize` | `segment`, `segmentText`, `tokenize` | Eklere ayırma, kelimelere bölme |
| `add_suffix` | `addSuffix` | Ek ekleme |

Notlar:
- Tutarlarda tek ayraç varsa ondalık sayılır: `"1.234"` → "bir lira yirmi üç kuruş". Binlik ayraç kullanacaksanız kuruşu da yazın: `"1.234,00"`.
- TCKN/VKN kontrolleri yalnızca matematikseldir; numaranın gerçek bir kişiye ya da şirkete ait olduğunu göstermez.

## Doğruluk

Kök bulma, [Universal Dependencies](https://universaldependencies.org/) BOUN ve IMST Türkçe ağaç bankalarının **test** bölümünde ölçüldü: dilbilimcilerin elle işaretlediği 14.926 içerik kelimesi (isim, fiil, sıfat, zarf, zamir, özel ad). Ayarlamalar yalnızca *dev* bölümünde yapıldı; test verisi ayar sırasında hiç kullanılmadı.

| | Doğruluk | Hız (kelime/sn, Python, önbelleksiz) |
|---|---|---|
| Kelimeyi olduğu gibi bırakmak | %37,6 | — |
| Zemberek (zeyrek 0.2) | %84,8 | ~1.200 |
| **turkce-kit** | **%91,7** | **~14.000** |

Kalan hataların önemli bir kısmı işaretleme tercihlerinden kaynaklanıyor. Bu veri kümeleri "belirtti → belir", "bildirdi → bil" diye ettirgen ve edilgen ekleri de soyarken turkce-kit TDK sözlüğündeki gibi "belirt", "bildir" döndürür. Kendiniz ölçmek için: [`tools/evaluate.py`](tools/evaluate.py).

## Geliştirme

```bash
cd python && pip install -e ".[test]" && pytest      # Python
cd js && npm install && npm test                     # TypeScript
```

- Yeni bir davranış eklerken önce [`spec/vectors.json`](spec/vectors.json) dosyasına örneğini ekleyin, sonra iki dilde de uygulayın.
- Komut satırı çıktıları [`spec/fixtures`](spec/fixtures) içindeki beklenen dosyalarla karşılaştırılır.
- Biçimbilim motoru `python/src/turkce_kit/_morph.py` ile `js/src/morph.ts` dosyalarında birebir aynı mantıkla yazılmıştır.

## Lisans

MIT. Kök sözlüğü [Zemberek-NLP](https://github.com/ahmetaa/zemberek-nlp) projesinden alınmıştır (Apache License 2.0); ayrıntılar için [NOTICE](NOTICE).
