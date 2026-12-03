// spec/lexicon.tsv ve spec/forms.txt dosyalarını TypeScript kaynağına gömer (src/lexicon-data.ts, git'e eklenmez).
import { readFileSync, writeFileSync } from "node:fs";
const read = (name) => readFileSync(new URL(`../../spec/${name}`, import.meta.url), "utf8");
writeFileSync(
  new URL("../src/lexicon-data.ts", import.meta.url),
  "// Otomatik üretilir: scripts/gen-lexicon.mjs. Kaynak: Zemberek-NLP (Apache 2.0).\n" +
    `export const LEXICON_TSV: string = ${JSON.stringify(read("lexicon.tsv"))};\n` +
    `export const FORMS_TXT: string = ${JSON.stringify(read("forms.txt"))};\n`,
);
