// Dataset katmanı ve komut satırı testleri. spec/fixtures içindeki beklenen çıktılar Python
// sürümünde de aynen kullanılır; iki dil byte byte aynı çıktı üretmelidir.
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { getOp, processFile } from "../dist/dataset.js";

const FIXTURES = fileURLToPath(new URL("../../spec/fixtures/", import.meta.url));
const CLI = fileURLToPath(new URL("../dist/cli.js", import.meta.url));
const CASES = JSON.parse(readFileSync(join(FIXTURES, "cases.json"), "utf8"));
const tmp = mkdtempSync(join(tmpdir(), "turkce-kit-"));

for (const c of CASES) {
  test(`cli fikstür: ${c.output}`, () => {
    const out = join(tmp, c.output);
    execFileSync(process.execPath, [CLI, "process", c.input, "-o", out, "-q", ...c.args], { cwd: FIXTURES });
    assert.ok(readFileSync(out).equals(readFileSync(join(FIXTURES, c.output))), `${c.output} beklenen çıktıyla aynı değil`);
  });
}

test("processFile API, gzip ve hatalar", async () => {
  const src = join(tmp, "g.csv");
  writeFileSync(src, 't,ad\n"12,50",Ankara\nabc,İzmir\n');
  const out = join(tmp, "o.csv.gz");
  const stats = await processFile(src, out, { pairs: [["t", "amount_words"], ["ad", "suffix:dative"]] });
  assert.deepEqual(stats, { rows: 2, errors: 1 });
  const { gunzipSync } = await import("node:zlib");
  assert.equal(gunzipSync(readFileSync(out)).toString("utf8"),
    't,ad,t_amount_words,ad_suffix_dative\n"12,50",Ankara,on iki lira elli kuruş,Ankara\'ya\nabc,İzmir,,İzmir\'e\n');
  await assert.rejects(processFile(src, join(tmp, "x.csv"), { columns: ["yok"], ops: ["lemma"] }), /Sütun bulunamadı: yok/);
  assert.throws(() => getOp("yokboyle"), /Bilinmeyen işlem/);
  assert.equal(getOp("tckn")("10000000146"), true);
});

test("cli: metin komutları ve hata mesajları", () => {
  const run = (...args) => spawnSync(process.execPath, [CLI, ...args], { encoding: "utf8" });
  assert.equal(run("lemma", "Kitaplarımızı", "okuyamadık").stdout, "kitap oku\n");
  assert.equal(run("suffix", "THY", "yönelme").stdout, "THY'ye\n");
  const bad = run("process", "x.csv", "-o", "y.csv", "--op", "lemma", "-c", "a");
  assert.equal(bad.status, 2);
  assert.match(bad.stderr, /önce sütun verin/);
});

const CLI_CASES = JSON.parse(readFileSync(fileURLToPath(new URL("../../spec/cli_cases.json", import.meta.url)), "utf8"));
for (const c of CLI_CASES) {
  test(`cli: ${c.args.join(" ").slice(0, 40) || "(boş)"}`, () => {
    const r = spawnSync(process.execPath, [CLI, ...c.args], { encoding: "utf8", input: c.stdin ?? "" });
    assert.deepEqual([r.stdout, r.status], [c.stdout, c.code]);
  });
}

test("cli: çıktı verilmezse DOSYA_islenmis", () => {
  const src = join(tmp, "yorumlar.csv");
  writeFileSync(src, "yorum\ncok guzel\n");
  const r = spawnSync(process.execPath, [CLI, "isle", src, "-c", "yorum", "--op", "duzelt,hece", "-q"], { encoding: "utf8" });
  assert.equal(r.status, 0, r.stderr);
  assert.equal(readFileSync(join(tmp, "yorumlar_islenmis.csv"), "utf8"), "yorum,yorum_deascii,yorum_syllables\ncok guzel,çok güzel,cok gu-zel\n");
});
