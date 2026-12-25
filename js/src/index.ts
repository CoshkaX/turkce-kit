/**
 * turkce-kit: Türkçe metin araçları ve Türkiye'ye özgü doğrulayıcılar.
 * Python ve TypeScript sürümleri aynı API'yi sunar ve aynı test vektörlerinden geçer.
 */
export { lower, upper, title, equalsIgnoreCase } from "./case.js";
export { sortKey, compare, sort, type SortKey } from "./sort.js";
export { toAscii, slugify } from "./text.js";
export { numberToWords, amountToWords, CURRENCIES } from "./numbers.js";
export {
  isValidTckn,
  isValidVkn,
  isValidIban,
  formatIban,
  normalizePlate,
  isValidPlate,
  normalizePhone,
  isValidPhone,
} from "./validators.js";
export {
  lemma,
  lemmatizeText,
  analyze,
  segment,
  segmentText,
  tokenize,
  addSuffix,
  SUFFIXES,
  deasciify,
  deasciifyWord,
  type Analysis,
  type TokenKind,
} from "./morph.js";
export { findPii, maskPii, PII_TYPES, type PiiMatch } from "./pii.js";
export { syllables, hyphenate } from "./syllable.js";
export { splitSentences } from "./sentences.js";
export { cleanText, type CleanOptions } from "./clean.js";
export { wordsToNumber, wordsToAmount } from "./parse-numbers.js";
export { words, removeStopwords, STOPWORDS } from "./words.js";
export { parseDate, formatDate, DATE_STYLES, type DateStyle } from "./dates.js";
export { dedupeKey, dropDuplicates } from "./dedupe.js";
