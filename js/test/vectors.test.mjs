// Ortak test vektörleri (spec/vectors.json). Python sürümü de aynılarını kullanır.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import * as tk from "../dist/index.js";

const V = JSON.parse(readFileSync(new URL("../../spec/vectors.json", import.meta.url), "utf8"));

const each = (name, fn) =>
  test(name, () => {
    for (const c of V[name]) fn(c);
  });

each("lower", ([i, o]) => assert.equal(tk.lower(i), o));
each("upper", ([i, o]) => assert.equal(tk.upper(i), o));
each("title", ([i, o]) => assert.equal(tk.title(i), o));
each("equals_ignore_case", ([a, b, o]) => assert.equal(tk.equalsIgnoreCase(a, b), o));
each("sort", ([i, o]) => assert.deepEqual(tk.sort(i), o));
each("slugify", ([i, sep, o]) => assert.equal(tk.slugify(i, sep), o));
each("to_ascii", ([i, o]) => assert.equal(tk.toAscii(i), o));
each("number_to_words", ([i, o]) => assert.equal(tk.numberToWords(BigInt(i)), o));
each("number_to_words_errors", (i) => assert.throws(() => tk.numberToWords(BigInt(i))));
each("amount_to_words", ([i, cur, o]) => assert.equal(tk.amountToWords(i, cur), o));
each("amount_to_words_errors", ([i, cur]) => assert.throws(() => tk.amountToWords(i, cur)));
each("is_valid_tckn", ([i, o]) => assert.equal(tk.isValidTckn(i), o));
each("is_valid_vkn", ([i, o]) => assert.equal(tk.isValidVkn(i), o));
each("is_valid_iban", ([i, o]) => assert.equal(tk.isValidIban(i), o));
each("format_iban", ([i, o]) => assert.equal(tk.formatIban(i), o));
each("normalize_plate", ([i, o]) => {
  assert.equal(tk.normalizePlate(i), o);
  assert.equal(tk.isValidPlate(i), o !== null);
});
each("normalize_phone", ([i, o]) => {
  assert.equal(tk.normalizePhone(i), o);
  assert.equal(tk.isValidPhone(i), o !== null);
});

each("lemma", ([i, o]) => assert.equal(tk.lemma(i), o));
each("segment", ([i, o]) => assert.deepEqual(tk.segment(i), o));
each("add_suffix", ([w, s, o]) => assert.equal(tk.addSuffix(w, ...s), o));
each("add_suffix_errors", ([w, s]) => assert.throws(() => tk.addSuffix(w, ...s), RangeError));
each("lemmatize_text", ([i, o]) => assert.equal(tk.lemmatizeText(i), o));
each("segment_text", ([i, o]) => assert.equal(tk.segmentText(i), o));
each("tokenize", ([i, o]) => assert.deepEqual(tk.tokenize(i), o));

each("deasciify", ([i, o]) => assert.equal(tk.deasciify(i), o));
each("mask_pii", ([t, types, mask, o]) => assert.equal(tk.maskPii(t, types ?? undefined, mask), o));
each("find_pii", ([t, o]) => assert.deepEqual(tk.findPii(t).map((m) => [m.type, m.start, m.end, m.value]), o));
each("mask_pii_errors", ([t, types]) => assert.throws(() => tk.maskPii(t, types), RangeError));
each("syllables", ([i, o]) => assert.deepEqual(tk.syllables(i), o));
each("hyphenate", ([t, sep, o]) => assert.equal(tk.hyphenate(t, sep), o));

test("JS'e özgü: analyze", () => {
  const a = tk.analyze("evlerimizde")[0];
  assert.deepEqual([a.lemma, a.pos, a.morphemes, a.segments], ["ev", "N", ["pl", "p1pl", "loc"], ["ev", "ler", "imiz", "de"]]);
  assert.deepEqual(tk.analyze("qqqq"), []);
});

test("JS'e özgü: number girdileri", () => {
  assert.equal(tk.numberToWords(1234), "bin iki yüz otuz dört");
  assert.throws(() => tk.numberToWords(1.5), TypeError);
  assert.throws(() => tk.numberToWords(2 ** 60), RangeError);
  assert.equal(tk.amountToWords(123.45), "yüz yirmi üç lira kırk beş kuruş");
  assert.equal(tk.amountToWords(1.005), "bir lira bir kuruş");
  assert.equal(tk.amountToWords(1e-7), "sıfır lira");
  assert.equal(tk.amountToWords(1000n), "bin lira");
  assert.equal(tk.isValidTckn(10000000146), true);
  assert.equal(tk.isValidTckn(null), false);
  assert.deepEqual(["şeker", "su", "çay", "cam"].sort(tk.compare), ["cam", "çay", "su", "şeker"]);
  assert.deepEqual(tk.sort(["a", "b"], true), ["b", "a"]);
});

test("CommonJS ile require edilebilir", () => {
  const require = createRequire(import.meta.url);
  const cjs = require("../dist/index.cjs");
  assert.equal(cjs.upper("istanbul"), "İSTANBUL");
});

each("split_sentences", ([i, o]) => assert.deepEqual(tk.splitSentences(i), o));
each("clean_text", ([i, opts, o]) => {
  const names = { single_line: "singleLine" };
  assert.equal(tk.cleanText(i, Object.fromEntries(opts.map((k) => [names[k] ?? k, true]))), o);
});
each("words_to_number", ([i, o]) => assert.equal(String(tk.wordsToNumber(i)), o));
each("words_to_number_errors", (i) => assert.throws(() => tk.wordsToNumber(i), RangeError));
each("words_to_amount", ([i, cur, o]) => assert.equal(tk.wordsToAmount(i, cur), o));
each("words_to_amount_errors", ([i, cur]) => assert.throws(() => tk.wordsToAmount(i, cur), RangeError));
each("words", ([i, o]) => assert.deepEqual(tk.words(i), o));
each("remove_stopwords", ([i, own, o]) => assert.equal(tk.removeStopwords(i, own ?? undefined), o));
each("parse_date", ([i, o]) => assert.equal(tk.parseDate(i), o));
each("format_date", ([i, style, o]) => assert.equal(tk.formatDate(i, style), o));
each("dedupe_key", ([i, o]) => assert.equal(tk.dedupeKey(i), o));
each("drop_duplicates", ([i, exact, o]) => assert.deepEqual(tk.dropDuplicates(i, { exact }), o));

test("JS'e özgü: wordsToNumber türleri ve gidiş-dönüş", () => {
  assert.equal(tk.wordsToNumber("bin iki yüz"), 1200);
  assert.equal(tk.wordsToNumber("dokuz yüz kentilyon"), 900n * 10n ** 18n);
  for (let n = 0; n < 3000; n++) assert.equal(tk.wordsToNumber(tk.numberToWords(n).replace(/ /g, "")), n);
});

test("çok uzun boşluksuz metin kilitlemez", () => {
  const start = Date.now();
  for (const [s, n] of [["kitaplarimizdan", 4000], ["ikibin", 5000], ["abc.Dab", 10000], ["! ", 20000], ["TR12", 10000], ["a@b.co ", 5000]]) {
    for (const fn of [tk.deasciify, tk.lemmatizeText, tk.segmentText, tk.splitSentences, tk.dedupeKey, (x) => tk.findPii(x), (x) => tk.cleanText(x)]) fn(s.repeat(n));
  }
  assert.ok(Date.now() - start < 30000);
});
