# turkce-kit
![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=flat&logo=python&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-Node_18+-3178C6?style=flat&logo=typescript&logoColor=white)
![PyPI](https://img.shields.io/pypi/v/turkce-kit?style=flat&logo=pypi&logoColor=white)
![npm](https://img.shields.io/npm/v/turkce-kit?style=flat&logo=npm)
![License](https://img.shields.io/github/license/CoshkaX/turkce-kit?style=flat)
![Tests](https://github.com/CoshkaX/turkce-kit/actions/workflows/test.yml/badge.svg)

Türkçe metin araçları: **Türkçe karakter düzeltme, kişisel veri maskeleme (KVKK), kök bulma, eklere ayırma, cümlelere bölme, metin temizleme, tekrar ayıklama, ek ekleme, heceleme**, Türkçeye uygun harf dönüşümü ve sıralama, sayıyı ve tutarı yazıya, yazıyı sayıya çevirme, tarih okuma, TCKN/VKN/IBAN/plaka/telefon doğrulama. **Python ve TypeScript için aynı API**, milyonlarca satırlık CSV/JSONL dosyaları için komut satırı aracı.

```text
deasciify("Cok guzel bir gun gecirdik")   → "Çok güzel bir gün geçirdik"
mask_pii("TC'm 10000000146, tel 0532 123 45 67") → "TC'm [TCKN], tel [TELEFON]"
syllables("kitaplarımız")         → ["ki", "tap", "la", "rı", "mız"]
lemma("kitaplarımızdan")          → "kitap"
lemma("gidiyorlardı")             → "git"
segment("evlerimizdekiler")       → ["ev", "ler", "imiz", "de", "ki", "ler"]
add_suffix("Ankara", "dative")    → "Ankara'ya"
add_suffix("kitap", "accusative") → "kitabı"
add_suffix("THY", "dative")       → "THY'ye"
lower("IŞIK")                     → "ışık"        (Python'un kendi .lower()'ı "işik" verir)
sort(["şeker", "su", "çay"])      → ["çay", "su", "şeker"]
amount_to_words("1.234,56")       → "bin iki yüz otuz dört lira elli altı kuruş"
words_to_number("bin iki yüz otuz dört") → 1234
split_sentences("Dr. Ali geldi. 3. sınıfı gördü.") → ["Dr. Ali geldi.", "3. sınıfı gördü."]
parse_date("25 Aralık 2026 Cuma") → "2026-12-25"
```

- **Dataset'ler için:** `turkce isle veri.csv -c yorum --op kok`. Dosya akış olarak işlenir, bellekte tutulmaz; CSV/TSV/JSONL/Parquet ve `.gz` desteklenir.
- **Doğruluk:** Kök bulmada elle işaretlenmiş Türkçe veride **%92,0** (Zemberek %84,8). Türkçe karakter düzeltmede kelimelerin **%98,2**'si, cümlelerin **%86,4**'ü tamamen doğru ([ölçüm](#doğruluk)).
- **İki dil, tek gerçek:** Python ve TypeScript sürümleri aynı test dosyalarından byte byte aynı çıktıyla geçer.
- **Bağımlılık yok.** Sözlük pakete gömülüdür, internet gerekmez.

## Kurulum

```bash
pip install turkce-kit              # Python 3.10+   (Parquet için: pip install "turkce-kit[parquet]")
npm install turkce-kit              # Node 18+, tarayıcı; ESM + CommonJS + TypeScript tipleri
```

## Komut satırı

Kurunca `turkce-kit` komutu gelir; kısa adı `turkce`. Bütün komutların Türkçe adı var ve Türkçe karakter yazmak gerekmez (`duzelt` = `düzelt`).

```bash
turkce duzelt "Cok guzel bir gun gecirdik"     # Çok güzel bir gün geçirdik
turkce kok "Kitaplarımızı okuyamadık"          # kitap oku
turkce ek Ankara yonelme                       # Ankara'ya
turkce yaziya 1234                             # bin iki yüz otuz dört
turkce tc 10000000146                          # true
turkce plaka 34abc123                          # 34 ABC 123
turkce cumle "Dr. Ali geldi. Sonra gitti."     # her cümle ayrı satırda
turkce sayiya "yüz lira elli kuruş"            # 100.50
turkce tarih:uzun 25.12.2026                   # 25 Aralık 2026
turkce ozet yorumlar.csv                       # veri özeti: boş, tekrar, eksik Türkçe karakter, kişisel veri
turkce tekrar yorumlar.csv -c yorum            # tekrar eden satırları atar
turkce yardim                                  # bütün komutlar
turkce islemler                                # bütün işlemler ve Türkçe adları
```

Metin verilmezse satır satır girdi okunur (`cat metin.txt | turkce duzelt`), `-d metin.txt` ile dosyadan da okunur. Windows'ta komut bulunamıyor ya da engelleniyorsa: `python -m turkce_kit duzelt "cok guzel"` (modül adında tire değil alt çizgi var).

### Dataset'ler

Her `--op`, kendinden önce yazılan `-c` sütun(lar)ına uygulanır ve sonuç yeni bir sütuna yazılır. Birden çok işlem virgülle de yazılabilir; `-o` verilmezse çıktı dosyanın yanına `_islenmis` ekiyle yazılır:

```bash
turkce isle yorumlar.csv -c yorum --op duzelt,hece -c musteri_notu --op kvkk     # -> yorumlar_islenmis.csv
```

| yorum | musteri_notu | yorum_deascii | yorum_syllables | musteri_notu_mask |
|---|---|---|---|---|
| Cok guzel bir urun. | TC'm 10000000146, beni 0532 123 45 67'den arayin. | Çok güzel bir ürün. | Cok gu-zel bir u-run. | TC'm [TCKN], beni [TELEFON]'den arayin. |

Her işlem **özgün** sütuna uygulanır, sırayla değil. Karakterleri eksik bir sütunda önce düzeltip sonra kök bulmak için iki adımda çalıştırın:

```bash
turkce isle yorumlar.csv -o adim1.csv -c yorum --op duzelt --in-place
turkce isle adim1.csv -o adim2.csv -c yorum --op kok        # "Çok güzel bir ürün" -> "çok güzel bir ürün"
```

```bash
turkce isle veri.jsonl.gz -o cikti.jsonl.gz -c metin --op kok --workers 8
turkce isle musteri.csv -c tc --op tc -c tel --op telefon -c iban --op iban
turkce isle veri.csv -c metin --op kok --in-place      # sütunun kendisini değiştir
turkce isle --help                                     # bütün seçenekler
```

İngilizce adlar da çalışır: `turkce-kit process`, `--op lemma`, `deascii`, `mask`...

| İşlem (`--op`) | Ne yapar |
|---|---|
| `deascii` (`düzelt`) | Türkçe karakterleri düzeltir: "cok guzel" → "çok güzel" |
| `mask` (`kvkk`) | Kişisel verileri maskeler: TCKN, IBAN, telefon, e-posta, kart, plaka (`mask:tckn+phone` ile seçilir, `mask:vkn` VKN'yi de arar) |
| `lemma` (`kök`) | Her kelimeyi köküne indirir: "Kitaplarımızı okuduk" → "kitap oku" |
| `segment` (`ekler`) | Kök ve eklerine ayırır: "evlerimizde" → "ev+ler+imiz+de" (`segment:\|` ile ayraç değişir) |
| `suffix:EK` | Ek ekler: `suffix:dative` → "Ankara'ya", `suffix:plural+locative` → "evlerde" |
| `syllables` (`hece`) | Heceler: "kitaplarımız" → "ki-tap-la-rı-mız" |
| `lower`, `upper`, `title` | Türkçeye uygun harf dönüşümü |
| `ascii`, `slug` | "Çağrı" → "Cagri", "Kâğıt Fiyatları" → "kagit-fiyatlari" |
| `number_words`, `amount_words[:USD]` | "1234" → "bin iki yüz otuz dört", "123,45" → "yüz yirmi üç lira kırk beş kuruş", "₺1.250 TL" gibi para birimi işaretleri de anlaşılır |
| `sentences` (`cümle`) | Cümlelere böler, her cümle ayrı satırda (`"cumle:\|"` ile ayraç değişir) |
| `clean` (`temizle`) | Unicode harf biçimi, kesme işareti, tırnak ve boşlukları düzeltir. `temizle:url+kullanici+emoji` bunları siler, `temizle:teksatir` satırları birleştirir, `temizle:hepsi` hepsini yapar |
| `to_number[:USD]` (`sayıya`) | "bin iki yüz" → "1200", "yüz lira elli kuruş" → "100.50" |
| `date[:BİÇİM]` (`tarih`) | "25 Aralık 2026" → "2026-12-25"; `tarih:uzun`, `tarih:kisa`, `tarih:tam`. Tarih değilse boş bırakır |
| `words` (`kelime`), `stopwords` (`gereksiz`) | Kelimelere böler; "ve", "bir", "bu" gibi kelimeleri atar |
| `tckn`, `vkn` | Geçerli mi: `true` / `false` |
| `iban`, `phone`, `plate` | Biçimlendirir, geçersizse boş bırakır |

- **Biçim:** Uzantıdan anlaşılır (`.csv`, `.tsv`, `.jsonl`, `.parquet`, sonuna `.gz` eklenebilir).
- **CSV:** Kodlama (UTF-8 ya da Türkçe Windows/Excel'in Windows-1254'ü) ve ayraç (`,` `;` sekme `|`) otomatik bulunur. Çıktıyı Excel'de açacaksanız `--bom` ekleyin.
- **JSONL:** Satırın geri kalanına dokunulmaz; büyük sayılar ve `1.0` gibi değerler bozulmaz.
- **Hatalı hücreler:** İşlenemeyen hücreler (ör. geçersiz tutar) boş bırakılır, sayısı sonda raporlanır. `--in-place` ile bu hücreler olduğu gibi kalır, veri silinmez.
- **Güvenli yazma:** Çıktı önce geçici dosyaya yazılır; hata olursa yarım dosya kalmaz. Girdi dosyasının üzerine yazılmaz.
- **Hız:** 1 milyon cümlelik CSV'de kök bulma, Python'da tek çekirdekle yaklaşık 50 saniye sürer. `--workers N` ile çekirdek sayısına göre hızlanır. Node sürümü tek çekirdekle Python'dan yaklaşık 2–3 kat hızlıdır.

### Veri özeti ve tekrar ayıklama

```bash
turkce ozet yorumlar.csv                          # bütün sütunlar; -c ile seçilir, --json ile JSON
turkce tekrar yorumlar.csv -c yorum               # -> yorumlar_tekrarsiz.csv
turkce tekrar yorumlar.csv -c yorum --isaretle    # satırları atmaz, duplicate_of sütunu ekler
```

`ozet` her sütun için boş hücreleri, tekrarları, uzunluğu, Türkçe karakteri eksik yazılmış görünen ve kişisel veri içeren hücreleri sayar. Dosyayı değiştirmez.

`tekrar` ilk geçen satırı bırakır, sonrakileri atar. Büyük/küçük harf, eksik Türkçe karakter, noktalama ve boşluk farklarını yok sayar: "Cok guzel" ile "Çok güzel!" aynı sayılır, "Adam oldu" ile "Adam öldü" sayılmaz. Bir kelimesi bile farklı olan cümleler tekrar sayılmaz. Yalnızca harfi harfine aynı satırlar için `--tam` kullanın. Birden çok `-c` verilirse hepsi aynı olan satırlar tekrar sayılır; seçilen hücreleri boş olan satırlara dokunulmaz. 1 milyon satır Python'da yaklaşık 2,5 dakika, Node'da yaklaşık 1,5 dakika sürer ve 300–450 MB bellek kullanır.

### Python'dan, pandas ve Hugging Face ile

```python
from turkce_kit.dataset import process_file, dedupe_file, profile_file, get_op

process_file("yorumlar.csv", "cikti.csv", pairs=[("yorum", "lemma"), ("sehir", "suffix:dative")], workers=4)
dedupe_file("yorumlar.csv", "tekrarsiz.csv", columns=["yorum"])           # {"rows": 1000, "duplicates": 120}
profile_file("yorumlar.csv")["columns"][0]["missing_turkish"]

df["yorum_kok"] = df["yorum"].map(get_op("lemma"))                        # pandas

ds = ds.map(lambda b: {"kok": [tk.lemmatize_text(x) for x in b["metin"]]},  # Hugging Face datasets
            batched=True, num_proc=8)
```

### Node'dan

```ts
import { dedupeFile, processFile, profileFile } from "turkce-kit/dataset";
await processFile("yorumlar.csv", "cikti.csv", { pairs: [["yorum", "lemma"]] });
await dedupeFile("yorumlar.csv", "tekrarsiz.csv", { columns: ["yorum"] });
```

## Türkçe karakter düzeltme

```python
tk.deasciify("Ogretmenimiz cocuklara agac dikmeyi ogretti.")  # "Öğretmenimiz çocuklara ağaç dikmeyi öğretti."
tk.deasciify("Geldin mi? Yaptin mi?")        # "Geldin mi? Yaptın mı?"   (soru eki önceki kelimeye uyar)
tk.deasciify("Ayse ile Erdogan geldi")       # "Ayşe ile Erdoğan geldi" (26.000+ özel ad)
tk.deasciify("COK GUZEL")                    # "ÇOK GÜZEL"
tk.deasciify("Meeting tomorrow, cok onemli") # "Meeting tomorrow, çok önemli" (İngilizce kelimelere, e-posta ve web adreslerine dokunmaz)
```

Her kelime için Türkçe kök sözlüğü ve ek kurallarına uyan yazımlar üretilir ("gecirdik" → geç+ir+di+k). Birden çok geçerli yazım varsa ("aci": acı / açı) en sık kullanılanı seçilir. Zaten Türkçe karakterle yazılmış harflere ve tanınmayan kelimelere dokunulmaz; bu yüzden karışık metinlerde güvenlidir: Zaten doğru yazılmış metinde kelimelerin yalnızca %0,32'sini değiştirir. Cümle zaten Türkçe karakterlerle yazılmışsa, kendi haliyle geçerli olan kelimeler ("su", "oturuyor") değiştirilmez. "su/şu", "on/ön", "yani/yanı sıra" gibi sık belirsizliklerde sonraki kelimeye bakılır (su bardağı, şu an, on yıl, ön plan). Bitişik yazılmış sayılar (onbes → onbeş) ve kısaltmalara gelen ekler (TCK'nin → TCK'nın) de düzeltilir. Yine de bağlama bağlı bazı durumlarda (basında / başında) hata yapabilir.

## Kişisel veri maskeleme (KVKK)

```python
tk.mask_pii("Beni 0532 123 45 67'den ara, TC'm 10000000146.")
# "Beni [TELEFON]'den ara, TC'm [TCKN]."
tk.mask_pii(metin, types=["tckn", "phone"], mask="***")   # yalnızca seçilen türler, kendi maske metniniz
tk.find_pii(metin)   # [PiiMatch(type='phone', start=5, end=19, value='0532 123 45 67'), ...]
```

Türler: `email`, `iban`, `card` (kredi kartı), `tckn`, `phone`, `plate`, `vkn` (isteğe bağlı). Sayısal veriler kendi doğrulama algoritmasından (TCKN algoritması, IBAN mod-97, kartta Luhn) geçmezse maskelenmez. Böylece sipariş numaraları ve tutarlar yerinde kalır: 15.396 gerçek cümlede tek bir yanlış alarm çıkmadı. VKN varsayılan olarak aranmaz, çünkü rastgele 10 haneli sayıların yaklaşık %10'u VKN algoritmasından tesadüfen geçer. İsim ve adres gibi serbest metin kişisel verileri **bulunmaz**.

## Cümlelere bölme ve temizleme

```python
tk.split_sentences("Prof. Dr. Ayşe Kaya 2. Dünya Savaşı'nı anlattı. Elma, armut vb. aldık.")
# ["Prof. Dr. Ayşe Kaya 2. Dünya Savaşı'nı anlattı.", "Elma, armut vb. aldık."]
tk.split_sentences("ürün çok kötü. hiç beğenmedim! iade ettim")   # küçük harfle yazılmış yorumlar da bölünür
tk.clean_text("  Ankara’ya   gittik “dün” ")                       # 'Ankara\'ya gittik "dün"'
tk.clean_text("@ali bak https://a.com 😀", urls=True, mentions=True, emojis=True)   # "bak"
```

Kısaltmalar (Dr., vb., T.C.), sıra sayıları (3. sınıf, II. Murat), tutarlar ve alan adları bölünmez; satır sonu cümle sonu sayılır. `clean_text`, "ş" harfinin iki ayrı karakterle yazılmış hali gibi gözle görülmeyen ama aramada eşleşmeyi bozan farkları da giderir.

## Yazıdan sayıya, tarihler

```python
tk.words_to_number("3 milyon 200 bin")        # 3200000   ("yüzyirmiüç", "uc yuz", "iki buçuk milyon" da olur)
tk.words_to_amount("Yalnız yüz lira elli kuruş")   # Decimal("100.50")   (TypeScript'te "100.50" metni)
tk.parse_date("25/12/2026 14:30")             # "2026-12-25"   (tarih değilse None)
tk.format_date("2026-12-25", "tam")           # "25 Aralık 2026 Cuma"
```

Kurala uymayan sayılar ("iki üç", "beş yirmi") tahmin edilmez, hata verir. Tarihte gün önce okunur (Türkiye'deki gibi), saat atılır; iki basamaklı yıllar ("25.12.26") belirsiz olduğu için kabul edilmez.

## Heceleme

```python
tk.syllables("kitaplarımız")   # ["ki", "tap", "la", "rı", "mız"]
tk.syllables("kontrol")        # ["kon", "trol"]
tk.hyphenate("Kitaplarımızı okuduk.")   # "Ki-tap-la-rı-mı-zı o-ku-duk."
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
| `deasciify`, `deasciify_word` | `deasciify`, `deasciifyWord` | Türkçe karakter düzeltme |
| `mask_pii`, `find_pii` | `maskPii`, `findPii` | Kişisel veri bulma ve maskeleme |
| `syllables`, `hyphenate` | `syllables`, `hyphenate` | Heceleme |
| `split_sentences`, `words`, `remove_stopwords` | `splitSentences`, `words`, `removeStopwords` | Cümlelere ve kelimelere bölme, gereksiz kelimeleri atma ("değil", "yok", "hiç" korunur) |
| `clean_text` | `cleanText` | Metin temizleme |
| `words_to_number`, `words_to_amount` | `wordsToNumber`, `wordsToAmount` | Yazıyı sayıya ve tutara çevirme |
| `parse_date`, `format_date` | `parseDate`, `formatDate` | Türkçe tarih okuma ve yazma |
| `dedupe_key`, `drop_duplicates` | `dedupeKey`, `dropDuplicates` | Tekrar eden metinleri bulma |

Notlar:
- Tutarlarda tek ayraç varsa ondalık sayılır: `"1.234"` → "bir lira yirmi üç kuruş". Binlik ayraç kullanacaksanız kuruşu da yazın: `"1.234,00"`.
- TCKN/VKN kontrolleri yalnızca matematikseldir; numaranın gerçek bir kişiye ya da şirkete ait olduğunu göstermez.

## Doğruluk

Kök bulma, [Universal Dependencies](https://universaldependencies.org/) BOUN ve IMST Türkçe ağaç bankalarının **test** bölümünde ölçüldü: dilbilimcilerin elle işaretlediği 14.926 içerik kelimesi (isim, fiil, sıfat, zarf, zamir, özel ad). Ayarlamalar *dev* bölümünde yapıldı. (Karakter düzeltmede "doğru metni bozma" örnekleri incelenirken test cümlelerine de bakıldı; bu oran dev bölümünde %0,30.)

| | Doğruluk | Hız (kelime/sn, Python, önbelleksiz) |
|---|---|---|
| Kelimeyi olduğu gibi bırakmak | %37,6 | — |
| Zemberek (zeyrek 0.2) | %84,8 | ~1.200 |
| **turkce-kit** | **%92,0** | **~13.000** |

**Türkçe karakter düzeltme**, aynı ağaç bankalarının 2.079 test cümlesinin karaktersiz yazılmış haliyle ölçüldü:

| | Kelime | Türkçe karakterli kelime | Cümle tamamen doğru | Zaten doğru metni bozma |
|---|---|---|---|---|
| Hiçbir şey yapmamak | %53,6 | %0 | %7,6 | — |
| Deniz Yüret'in deasciifier'ı (npm `turkish-deasciifier`) | **%98,3** | **%97,6** | **%87,5** | %1,57 |
| **turkce-kit** | %98,2 | %96,9 | %86,4 | **%0,32** |

Yüret'in desen tabanlı aracı karaktersiz metinde az farkla daha isabetli. turkce-kit ise zaten doğru yazılmış metni yaklaşık 5 kat daha az bozar ve İngilizce cümlelere dokunmaz. Bu yüzden karışık dataset'lerde daha güvenlidir.

**Cümlelere bölme**, aynı ağaç bankalarının noktalamayla biten 1.987 test cümlesi onarlı gruplar halinde birleştirilip yeniden bölünerek ölçüldü. Koyulan sınırların IMST'de %98,3'ü, BOUN'da %96,2'si doğru; gerçek sınırların %97,8'i ve %99,5'i bulundu. "Hatalı" sınırların önemli bir kısmı, veri kümesinin tek cümle saydığı ama içinde birden çok cümle bulunan örnekler.

Kök bulmada kalan hataların önemli bir kısmı işaretleme tercihlerinden kaynaklanıyor. Bu veri kümeleri "belirtti → belir", "bildirdi → bil" diye ettirgen ve edilgen ekleri de soyarken turkce-kit TDK sözlüğündeki gibi "belirt", "bildir" döndürür. Kendiniz ölçmek için: [`tools/evaluate.py`](tools/evaluate.py) (`--deascii` ile karakter düzeltme).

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
