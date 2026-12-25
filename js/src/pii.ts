/**
 * Metindeki kişisel verileri bulma ve maskeleme (KVKK için).
 *
 * Sayısal veriler (TCKN, VKN, IBAN, kart, telefon, plaka) yalnızca kendi doğrulama algoritmasından
 * geçerse kişisel veri sayılır; böylece rastgele sayılar maskelenmez.
 *
 * Bu modül Python sürümüyle (python/src/turkce_kit/_pii.py) birebir aynı mantıkla yazılmıştır.
 */
import { isValidIban, isValidTckn, isValidVkn, normalizePhone, normalizePlate } from "./validators.js";

/** Tür -> maske etiketi. VKN varsayılan olarak aranmaz (10 haneli sayıların ~%10'u tesadüfen geçer). */
export const PII_TYPES: Readonly<Record<string, string>> = Object.freeze({
  email: "E-POSTA",
  iban: "IBAN",
  card: "KART",
  tckn: "TCKN",
  phone: "TELEFON",
  plate: "PLAKA",
  vkn: "VKN",
});
const DEFAULT_TYPES = ["email", "iban", "card", "tckn", "phone", "plate"];

const D = "(?<![0-9])";
const E = "(?![0-9])";
const PATTERNS: Record<string, RegExp> = {
  email: /(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(?![A-Za-z0-9])/g,
  iban: /(?<![A-Za-z0-9])[A-Za-z]{2}[0-9]{2}( ?[A-Za-z0-9]{4}){2,7}( ?[A-Za-z0-9]{1,4})?(?![A-Za-z0-9])/g,
  card: new RegExp(D + "[3-6][0-9]{3}([ -]?[0-9]{4}){2}[ -]?[0-9]{1,7}" + E, "g"),
  tckn: new RegExp(D + "[1-9][0-9]{10}" + E, "g"),
  phone: new RegExp(D + "((\\+ ?90|0090|0) ?)?(\\([0-9]{3}\\)|[0-9]{3})[ .-]?[0-9]{3}[ .-]?[0-9]{2}[ .-]?[0-9]{2}" + E, "g"),
  plate: /(?<![0-9A-Za-zÇĞİÖŞÜçğıöşü])(0[1-9]|[1-7][0-9]|8[01]) ?[A-Z]{1,3} ?[0-9]{2,5}(?![0-9A-Za-zÇĞİÖŞÜçğıöşü])/g,
  vkn: new RegExp(D + "[0-9]{10}" + E, "g"),
};

// "12 TL 500", "5 KG 250" gibi birim/para birimi içeren ifadeler plaka sayılmaz
const NOT_PLATE = new Set(["TL", "YTL", "TRY", "USD", "EUR", "GBP", "KG", "GR", "MG", "CM", "MM", "KM", "MT", "LT", "ML", "CC",
  "KB", "MB", "GB", "TB", "HZ", "KW", "W", "AM", "PM", "DK", "SN", "SA", "AY", "YIL", "GUN"]);

function luhn(digits: string): boolean {
  let total = 0;
  const rev = Array.from(digits).reverse();
  rev.forEach((ch, i) => {
    let d = Number(ch);
    if (i % 2 === 1) {
      d *= 2;
      if (d > 9) d -= 9;
    }
    total += d;
  });
  return total % 10 === 0;
}

function valid(kind: string, value: string): boolean {
  switch (kind) {
    case "email":
      return true;
    case "iban":
      return isValidIban(value);
    case "card": {
      const digits = value.replace(/[ -]/g, "");
      return digits.length >= 13 && digits.length <= 19 && luhn(digits);
    }
    case "tckn":
      return isValidTckn(value);
    case "vkn":
      return isValidVkn(value);
    case "phone": {
      const digits = value.replace(/[^0-9]/g, "");
      // 0'sız 10 hane yalnızca cep telefonu (5xx) ise kabul: aksi halde sıradan sayılar yakalanır
      if (digits.length === 10 && digits[0] !== "5") return false;
      return normalizePhone(value) !== null;
    }
    case "plate": {
      const plate = normalizePlate(value);
      return plate !== null && !NOT_PLATE.has(plate.split(" ")[1]!);
    }
    default:
      return false;
  }
}

/** Bulunan kişisel veri: tür, metindeki [başlangıç, bitiş) konumu ve değer. */
export interface PiiMatch {
  type: string;
  start: number;
  end: number;
  value: string;
}

function checkTypes(types?: Iterable<string>): string[] {
  const chosen = types === undefined ? [...DEFAULT_TYPES] : [...types];
  for (const t of chosen) {
    if (!Object.prototype.hasOwnProperty.call(PII_TYPES, t)) {
      throw new RangeError(`Bilinmeyen kişisel veri türü: '${t}'. Desteklenenler: ${Object.keys(PII_TYPES).join(", ")}`);
    }
  }
  return chosen;
}

/** UTF-16 konumlarını Python ile aynı olması için karakter (code point) konumlarına çevirir. */
function codePointIndex(text: string): (utf16: number) => number {
  if (!/[\uD800-\uDFFF]/.test(text)) return (x) => x;
  const map: number[] = [];
  let cp = 0;
  for (let i = 0; i < text.length; i++) {
    map[i] = cp;
    const c = text.charCodeAt(i);
    if (!(c >= 0xd800 && c <= 0xdbff)) cp++;
  }
  map[text.length] = cp;
  return (x) => map[x]!;
}

/**
 * Metindeki kişisel verileri bulur. Çakışmalarda önce e-posta, IBAN, kart, TCKN, telefon, plaka, VKN gelir.
 * Konumlar karakter (code point) cinsindendir.
 */
export function findPii(text: string, types?: Iterable<string>): PiiMatch[] {
  const chosen = checkTypes(types);
  const found: (PiiMatch & { a16: number; b16: number })[] = [];
  const taken = new Uint8Array(text.length); // başka bir türe ayrılmış karakterler
  for (const kind of Object.keys(PII_TYPES)) {
    if (!chosen.includes(kind)) continue;
    const re = PATTERNS[kind]!;
    re.lastIndex = 0;
    for (const m of text.matchAll(re)) {
      const a = m.index!;
      let value = m[0];
      const stripped = value.replace(/[ .-]+$/, "");
      const b = a + stripped.length;
      value = stripped;
      if (taken.subarray(a, b).includes(1)) continue;
      if (valid(kind, value)) {
        found.push({ type: kind, start: a, end: b, value, a16: a, b16: b });
        taken.fill(1, a, b);
      }
    }
  }
  found.sort((x, y) => x.a16 - y.a16);
  const cp = codePointIndex(text);
  return found.map(({ type, a16, b16, value }) => ({ type, start: cp(a16), end: cp(b16), value }));
}

/**
 * Metindeki kişisel verileri etiketle değiştirir.
 * `maskPii("Beni 0532 123 45 67'den ara, TC'm 10000000146.")` -> `"Beni [TELEFON]'den ara, TC'm [TCKN]."`
 *
 * - `types`: aranacak türler (varsayılan: e-posta, IBAN, kart, TCKN, telefon, plaka; `"vkn"` isteğe bağlı).
 * - `mask`: `{label}` (TCKN, TELEFON...) ve `{type}` (tckn, phone...) kullanılabilir; ör. `"***"` ya da `"<{type}>"`.
 */
export function maskPii(text: string, types?: Iterable<string>, mask = "[{label}]"): string {
  const chosen = checkTypes(types);
  const ranges: [number, number, string][] = [];
  const taken = new Uint8Array(text.length); // başka bir türe ayrılmış karakterler
  for (const kind of Object.keys(PII_TYPES)) {
    if (!chosen.includes(kind)) continue;
    const re = PATTERNS[kind]!;
    re.lastIndex = 0;
    for (const m of text.matchAll(re)) {
      const a = m.index!;
      const stripped = m[0].replace(/[ .-]+$/, "");
      const b = a + stripped.length;
      if (taken.subarray(a, b).includes(1)) continue;
      if (valid(kind, stripped)) {
        ranges.push([a, b, kind]);
        taken.fill(1, a, b);
      }
    }
  }
  ranges.sort((x, y) => x[0] - y[0]);
  let out = "";
  let last = 0;
  for (const [a, b, kind] of ranges) {
    out += text.slice(last, a) + mask.split("{label}").join(PII_TYPES[kind]!).split("{type}").join(kind);
    last = b;
  }
  return out + text.slice(last);
}
