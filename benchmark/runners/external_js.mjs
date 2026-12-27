#!/usr/bin/env bun
/** Head-to-head JS/TS benchmark runner comparing OtpXtract (index + code) and optional parse-otp-message. */

import fs from "node:fs";
import path from "node:path";
import zlib from "node:zlib";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const CORPUS = path.join(ROOT, "benchmark", "corpus");

const { analyze, extractCode } = await import(path.join(ROOT, "runtimes/typescript/dist/index.js"));
const { extractCode: extractCodeLite, createCodeExtractor } = await import(path.join(ROOT, "runtimes/typescript/dist/code.js"));

async function measureBundleSize(entryPath) {
  if (typeof Bun !== "undefined" && Bun.build) {
    const built = await Bun.build({ entrypoints: [entryPath], target: "browser", format: "esm", minify: true });
    if (built.outputs.length > 0) {
      const buf = Buffer.from(await built.outputs[0].arrayBuffer());
      return { min: buf.length, gz: zlib.gzipSync(buf, { level: 9 }).length };
    }
  }
  const buf = fs.readFileSync(entryPath);
  return { min: buf.length, gz: zlib.gzipSync(buf, { level: 9 }).length };
}

let parseOtp = null, pomSize = null;
try {
  const pomEntry = path.join(ROOT, "benchmark/node_modules/parse-otp-message/index.js");
  const pomMod = await import(pomEntry);
  parseOtp = typeof pomMod === "function" ? pomMod : pomMod.default;
  const s = await measureBundleSize(pomEntry);
  pomSize = { min_bytes: s.min, gzip_bytes: s.gz };
} catch {}

const loadJsonl = (name) => fs.readFileSync(path.join(CORPUS, name), "utf8").trim().split("\n").filter(Boolean).map((l) => JSON.parse(l));
const normCode = (c) => (c ? String(c).replace(/[\s-]/g, "").toUpperCase() : null);
const pct = (sorted, p) => (sorted.length ? +sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * p))].toFixed(2) : 0);

function measureLatency(rows, fn, warmup = 5, reps = 10, reference) {
  for (let w = 0; w < warmup; w++) for (const r of rows) fn(r);
  const times = new Array(rows.length * reps);
  let k = 0;
  for (let i = 0; i < reps; i++) {
    for (const r of rows) {
      const t0 = performance.now();
      const result = fn(r);
      times[k++] = (performance.now() - t0) * 1000;
      if (reference && result !== reference(r)) throw new Error("Result mismatch on " + r.id);
    }
  }
  times.sort((a, b) => a - b);
  return { p50: pct(times, 0.5), p95: pct(times, 0.95), p99: pct(times, 0.99) };
}

function evalExternal(rows, fn, isHtml = false) {
  let posTotal = 0, posCorrect = 0, negTotal = 0, negFa = 0, wrongCodeFa = 0;
  for (let w = 0; w < 3; w++) for (const r of rows.slice(0, Math.min(50, rows.length))) fn(r, isHtml);
  const reps = rows.length > 500 ? 2 : 10, times = [];
  for (let rep = 0; rep < reps; rep++) {
    for (const r of rows) {
      const t0 = performance.now(), pred = fn(r, isHtml);
      times.push((performance.now() - t0) * 1000);
      if (rep === 0) {
        const pNorm = normCode(pred), exp = r.expected_code ? normCode(r.expected_code) : null;
        if (exp) { posTotal++; if (pNorm === exp) posCorrect++; else if (pNorm !== null) wrongCodeFa++; }
        else { negTotal++; if (pNorm !== null) negFa++; }
      }
    }
  }
  times.sort((a, b) => a - b);
  return {
    fa: negFa + wrongCodeFa, neg_fa: negFa, wrong_code_fa: wrongCodeFa,
    recall: posTotal ? +(posCorrect / posTotal).toFixed(4) : 1.0,
    pos_correct: posCorrect, pos_total: posTotal, neg_total: negTotal,
    p50_us: pct(times, 0.5), p95_us: pct(times, 0.95), p99_us: pct(times, 0.99),
  };
}

const coreRows = loadJsonl("core_text.jsonl"), negRows = loadJsonl("extended_negatives.jsonl");
const alphaRows = loadJsonl("alphanumeric_otp.jsonl"), htmlRows = loadJsonl("email_html.jsonl");
const rwRows = loadJsonl("realworld_messy.jsonl"), cdRows = loadJsonl("codedrop_compat.jsonl");
const cdCodeRows = cdRows.filter((r) => r.suite === "code"), cdSvcRows = cdRows.filter((r) => r.suite === "service");

for (const r of coreRows) {
  const exp = analyze(r.message, { alphanumeric: false }).result?.code ?? null;
  if (extractCode(r.message, { alphanumeric: false }) !== exp || extractCodeLite(r.message, { alphanumeric: false }) !== exp) {
    throw new Error(`TS fast-path parity mismatch on ${r.id}`);
  }
}

const idxSize = await measureBundleSize(path.join(ROOT, "runtimes/typescript/dist/index.js"));
const codeSize = await measureBundleSize(path.join(ROOT, "runtimes/typescript/dist/code.js"));

const out = {
  runtime: typeof Bun !== "undefined" ? `bun-${Bun.version}` : `node-${process.version}`,
  sizes: { ts_index_min_bytes: idxSize.min, ts_index_gzip_bytes: idxSize.gz, ts_code_min_bytes: codeSize.min, ts_code_gzip_bytes: codeSize.gz },
  otpxtract_ts: {
    core_257_extractCode_us: measureLatency(coreRows, (r) => extractCode(r.message, { alphanumeric: false }), 10, 20),
    core_257_analyze_us: measureLatency(coreRows, (r) => analyze(r.message, { alphanumeric: false }), 10, 20),
    extended_negatives_extractCode_us: measureLatency(negRows, (r) => extractCode(r.message), 2, 3),
    extended_negatives_analyze_us: measureLatency(negRows, (r) => analyze(r.message), 2, 3),
    core_257_createAndExtract_us: measureLatency(coreRows, (r) => createCodeExtractor()(r.message, { alphanumeric: false }), 0, 1, (r) => extractCodeLite(r.message, { alphanumeric: false })),
  },
  parse_otp_message: null,
};

if (parseOtp) {
  const runPom = (r, isHtml) => { try { const res = parseOtp(isHtml ? r.message.replace(/<[^>]+>/g, " ") : r.message); return res?.code || null; } catch { return null; } };
  let svcCorrect = 0;
  for (const r of cdSvcRows) { try { const res = parseOtp(r.message); if (res?.service?.toLowerCase() === (r.expected_provider || "").toLowerCase()) svcCorrect++; } catch {} }
  out.parse_otp_message = {
    size: pomSize, core_257: evalExternal(coreRows, runPom), extended_negatives: evalExternal(negRows, runPom),
    alphanumeric_otp: evalExternal(alphaRows, runPom), email_html: evalExternal(htmlRows, runPom, true),
    realworld_messy: evalExternal(rwRows, runPom), codedrop_100: evalExternal(cdCodeRows, runPom),
    codedrop_provider: { total: cdSvcRows.length, correct: svcCorrect, accuracy: +(svcCorrect / cdSvcRows.length).toFixed(4) },
  };
}
console.log(JSON.stringify(out, null, 2));
