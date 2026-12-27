import { readFileSync } from "node:fs";
import { defineLoader } from "vitepress";

interface Sample {
  language: string;
  label: string;
  message: string;
}

export declare const data: Sample[];

export default defineLoader({
  watch: "../../../benchmark/corpus/core_text.jsonl",
  load([file]) {
    const samples = new Map<string, Sample>();
    for (const line of readFileSync(file, "utf8").trim().split("\n")) {
      const { category, language, message } = JSON.parse(line);
      if (category !== "multilingual_otp" || samples.has(language)) continue;

      const names = new Intl.DisplayNames([language], { type: "language" });
      const label = names.of(language) ?? language;
      samples.set(language, { language, label, message });
    }
    return Array.from(samples.values());
  },
});
