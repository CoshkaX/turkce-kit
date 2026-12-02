# turkce-kit

Türkçe metin araçları ve Türkiye'ye özgü doğrulayıcılar. **Python ve TypeScript için aynı API.**

```text
"IŞIK".lower()           → "işik"   ❌   lower("IŞIK")            → "ışık"      ✅
"istanbul".upper()       → "ISTANBUL" ❌ upper("istanbul")        → "İSTANBUL"  ✅
sorted(["şeker","su","zeytin"]) → ["su","zeytin","şeker"] ❌
sort(["şeker","su","zeytin"])   → ["su","şeker","zeytin"] ✅
amount_to_words("1.234,56") → "bin iki yüz otuz dört lira elli altı kuruş"
```

- **Sıfır bağımlılık**, her iki dilde de.
- **İki dil, tek gerçek:** Python ve TypeScript sürümleri [`spec/vectors.json`](spec/vectors.json) içindeki ortak test örneklerinin hepsinden geçmek zorundadır. Aynı girdi her iki dilde de aynı çıktıyı verir.
- TCKN ve VKN algoritmaları bağımsız bir kütüphaneyle ([python-stdnum](https://github.com/arthurdejong/python-stdnum)) on binlerce rastgele numarada çapraz kontrol edilir.

## Kurulum

```bash
pip install turkce-kit      # Python 3.9+
npm install turkce-kit      # Node 18+, tarayıcı; ESM + CommonJS + TypeScript tipleri
```

## Kullanım

### Python

```python
import turkce_kit as tk

tk.lower("DİYARBAKIR")                 # "diyarbakır"
tk.title("istanbul'da güzel bir gün")  # "İstanbul'da Güzel Bir Gün"
tk.sort(["çay", "cam", "ılık", "inek"]) # ["cam", "çay", "ılık", "inek"]
sorted(kelimeler, key=tk.sort_key)      # sorted() ile de çalışır

tk.slugify("Kâğıt & Işık Fiyatları")   # "kagit-isik-fiyatlari"
tk.number_to_words(2_500_000)          # "iki milyon beş yüz bin"
tk.amount_to_words("15.99", "USD")     # "on beş dolar doksan dokuz sent"

tk.is_valid_tckn("10000000146")        # True
tk.format_iban("tr330006100519786457841326")  # "TR33 0006 1005 1978 6457 8413 26"
tk.normalize_plate("34abc123")         # "34 ABC 123"
tk.normalize_phone("0532 123 45 67")   # "+905321234567"
```

### TypeScript / JavaScript

```ts
import * as tk from "turkce-kit";

tk.lower("DİYARBAKIR");                // "diyarbakır"
["şeker", "su", "çay"].sort(tk.compare); // ["çay", "su", "şeker"]
tk.numberToWords(9007199254740993n);    // bigint de kabul eder
tk.amountToWords("123,45");            // "yüz yirmi üç lira kırk beş kuruş"
tk.isValidIban("TR33 0006 1005 1978 6457 8413 26"); // true
```

## Fonksiyonlar

| Python | TypeScript | Ne yapar |
|---|---|---|
| `lower`, `upper` | `lower`, `upper` | Türkçe kurallarıyla büyük/küçük harf (I↔ı, İ↔i) |
| `title` | `title` | Kelime başlarını büyütür; kesme işaretinden sonra büyütmez |
| `equals_ignore_case` | `equalsIgnoreCase` | Büyük/küçük harf duyarsız karşılaştırma |
| `sort`, `compare`, `sort_key` | `sort`, `compare`, `sortKey` | Türk alfabesine göre sıralama (ç, ğ, ı, ö, ş, ü doğru yerde; â/î/û aksansız sayılır) |
| `slugify` | `slugify` | URL dostu kısa ad |
| `to_ascii` | `toAscii` | Yalnızca Türkçe harfleri ASCII'ye çevirir, büyük/küçük harfi korur |
| `number_to_words` | `numberToWords` | Tam sayıyı yazıya çevirir (10²¹'e kadar, negatifler dahil) |
| `amount_to_words` | `amountToWords` | Para tutarını yazıya çevirir: TRY, USD, EUR, GBP |
| `is_valid_tckn` | `isValidTckn` | T.C. Kimlik No algoritma kontrolü |
| `is_valid_vkn` | `isValidVkn` | Vergi Kimlik No algoritma kontrolü |
| `is_valid_iban`, `format_iban` | `isValidIban`, `formatIban` | IBAN doğrulama (mod-97) ve 4'erli gruplama |
| `normalize_plate`, `is_valid_plate` | `normalizePlate`, `isValidPlate` | Araç plakası (il kodu 01–81, harf/rakam sayısı kuralları) |
| `normalize_phone`, `is_valid_phone` | `normalizePhone`, `isValidPhone` | Türkiye telefon numarasını `+90…` biçimine getirir |

Geçersiz girdide `normalize_*` / `format_iban` Python'da `None`, TypeScript'te `null` döner.

### Tutarı yazıya çevirme kuralları

- Metin girdide hem `1.234,56` hem `1,234.56` anlaşılır. **Tek ayraç varsa ondalık ayracı sayılır**: `"1.234"` → "bir lira yirmi üç kuruş" (bin lira değil!). Binlik ayracı kullanacaksanız kuruşu da yazın: `"1.234,00"`.
- Kuruş 2 basamağa **yarım yukarı** yuvarlanır: `"1.005"` → "bir lira bir kuruş".
- Kesin sonuç için kayan noktalı sayı yerine **metin** (veya Python'da `Decimal`) verin.

### Sınırlar

- TCKN ve VKN kontrolleri yalnızca **matematikseldir**; numaranın gerçek bir kişiye veya şirkete ait olduğunu göstermez.
- IBAN'da TR dışındaki ülkeler için yalnızca genel biçim ve mod-97 kontrolü yapılır, ülkeye özgü uzunluk kontrolü yapılmaz.

## Geliştirme

```bash
# Python
cd python && pip install -e ".[test]" && pytest

# TypeScript
cd js && npm install && npm test
```

Yeni bir davranış eklerken önce [`spec/vectors.json`](spec/vectors.json) dosyasına örneğini ekleyin, sonra iki dilde de uygulayın.

## Lisans

MIT
