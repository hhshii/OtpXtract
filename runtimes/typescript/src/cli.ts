#!/usr/bin/env node
import * as fs from "node:fs";
import * as readline from "node:readline";
import { createExtractor, type Analysis, type Options } from "./index.js";

function toJson(a: Analysis) {
  return {
    decision: a.decision,
    code: a.result ? a.result.code : null,
    rawCode: a.result ? a.result.rawCode : null,
    span: a.result ? [a.result.span.start, a.result.span.end] : null,
    provider: a.result ? a.result.provider : null,
    domain: a.result ? a.result.domain : null,
    expiresIn: a.result ? a.result.expiresIn : null,
    intent: a.result ? a.result.intent : null,
    bestGuess: a.bestGuess,
    candidates: a.candidates.map((c) => ({
      code: c.code,
      span: [c.span.start, c.span.end],
      alpha: c.isAlphanumeric,
      logit: c.logit,
      vetoes: c.vetoes,
      features: c.features,
    })),
  };
}

const args = process.argv.slice(2);
const isJsonl = args.includes("--jsonl");
const isHtml = args.includes("--html");
const modelIdx = args.indexOf("--model");
const ext = modelIdx >= 0 && args[modelIdx + 1]
  ? createExtractor(new Uint8Array(fs.readFileSync(args[modelIdx + 1])))
  : createExtractor();

if (isJsonl) {
  const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
  rl.on("line", (line) => {
    const trimmed = line.trim();
    if (!trimmed) return;
    const item = JSON.parse(trimmed);
    const opts: Options = {
      allowBareCode: Boolean(item.allowBareCode),
      alphanumeric: item.alphanumeric === null || item.alphanumeric === undefined ? undefined : Boolean(item.alphanumeric),
      maxLength: item.maxLength,
      format: item.format ?? "text",
    };
    const res = ext.analyze(item.text, opts);
    process.stdout.write(JSON.stringify(toJson(res)) + "\n");
  });
} else {
  const textArg = args.find((a, i) => !a.startsWith("--") && (modelIdx < 0 || i !== modelIdx + 1));
  const input = textArg ?? fs.readFileSync(0, "utf8");
  const res = ext.analyze(input, { format: isHtml ? "html" : "text" });
  process.stdout.write(JSON.stringify(toJson(res), null, 2) + "\n");
}
