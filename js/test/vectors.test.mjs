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
