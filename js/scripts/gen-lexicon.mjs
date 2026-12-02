// spec/lexicon.tsv dosyasını TypeScript kaynağına gömer (src/lexicon-data.ts, git'e eklenmez).
import { readFileSync, writeFileSync } from "node:fs";
const tsv = readFileSync(new URL("../../spec/lexicon.tsv", import.meta.url), "utf8");
writeFileSync(
  new URL("../src/lexicon-data.ts", import.meta.url),
  "// Otomatik üretilir: scripts/gen-lexicon.mjs. Kaynak: Zemberek-NLP (Apache 2.0).\n" +
    `export const LEXICON_TSV: string = ${JSON.stringify(tsv)};\n`,
);
