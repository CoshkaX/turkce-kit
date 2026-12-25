// Dataset katmanı ve komut satırı testleri. spec/fixtures içindeki beklenen çıktılar Python
// sürümünde de aynen kullanılır; iki dil byte byte aynı çıktı üretmelidir.
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { dedupeFile, getOp, processFile, profileFile } from "../dist/dataset.js";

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

test("yerinde değiştirme işlenemeyen hücreyi silmez, olmayan alanı eklemez", () => {
  const c = join(tmp, "ip.csv");
  writeFileSync(c, "tutar\n100 TL\nbozuk\n");
  let r = spawnSync(process.execPath, [CLI, "isle", c, "-o", join(tmp, "ip.out.csv"), "-c", "tutar", "--op", "tutar", "--in-place", "-q"], { encoding: "utf8" });
  assert.equal(r.status, 0, r.stderr);
  assert.equal(readFileSync(join(tmp, "ip.out.csv"), "utf8"), "tutar\nyüz lira\nbozuk\n");
  const j = join(tmp, "ip.jsonl");
  writeFileSync(j, '{"a":"cok guzel"}\n{"b":1}\n{"a":["x"]}\n{"a":null}\n');
  r = spawnSync(process.execPath, [CLI, "isle", j, "-o", join(tmp, "ip.out.jsonl"), "-c", "a", "--op", "duzelt", "--in-place", "-q"], { encoding: "utf8" });
  assert.equal(r.status, 0, r.stderr);
  assert.equal(readFileSync(join(tmp, "ip.out.jsonl"), "utf8"), '{"a":"çok güzel"}\n{"b":1}\n{"a":["x"]}\n{"a":null}\n');
});

test("aynı dosyaya yazmaz, hata olursa yarım çıktı bırakmaz", () => {
  const c = join(tmp, "same.csv");
  writeFileSync(c, "a\nx\n");
  let r = spawnSync(process.execPath, [CLI, "isle", c, "-o", c, "-c", "a", "--op", "kok", "-q"], { encoding: "utf8" });
  assert.equal(r.status, 2);
  assert.equal(readFileSync(c, "utf8"), "a\nx\n");
  const b = join(tmp, "bad.jsonl");
  writeFileSync(b, '{"a":"x"}\n{bozuk\n');
  r = spawnSync(process.execPath, [CLI, "isle", b, "-o", join(tmp, "bad.out.jsonl"), "-c", "a", "--op", "kok", "-q"], { encoding: "utf8" });
  assert.equal(r.status, 2);
  assert.equal(existsSync(join(tmp, "bad.out.jsonl")), false);
});

test("Windows-1254 metin dosyası okunur", () => {
  const f = join(tmp, "tr1254.txt");
  writeFileSync(f, Buffer.from([0x63, 0x6f, 0x6b, 0x20, 0x67, 0xfc, 0x7a, 0x65, 0x6c]));
  const r = spawnSync(process.execPath, [CLI, "duzelt", "-d", f], { encoding: "utf8" });
  assert.equal(r.stdout, "çok güzel\n");
});

test("dedupeFile ve profileFile API", async () => {
  const dir = mkdtempSync(join(tmpdir(), "turkce-kit-"));
  const src = join(dir, "a.csv");
  writeFileSync(src, "id,m\n1,Cok guzel\n2,Çok güzel!\n3,\n4,\n");
  assert.deepEqual(await dedupeFile(src, join(dir, "o.csv"), { columns: ["m"] }), { rows: 4, duplicates: 1 });
  assert.equal(readFileSync(join(dir, "o.csv"), "utf8"), "id,m\n1,Cok guzel\n3,\n4,\n");
  await assert.rejects(dedupeFile(src, src, { columns: ["m"] }), /aynı olamaz/);
  await assert.rejects(dedupeFile(src, join(dir, "x.csv"), { columns: ["yok"] }), /Sütun bulunamadı/);
  assert.deepEqual(readdirSync(dir).sort(), ["a.csv", "o.csv"]);
  assert.equal((await profileFile(src, { columns: ["m"] })).columns[0].duplicates, 1);
  assert.equal((await profileFile(src)).rows, 4);
});
