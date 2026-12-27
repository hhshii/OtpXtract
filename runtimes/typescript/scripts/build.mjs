#!/usr/bin/env bun
/** Builds the dual ESM + CJS npm package for OtpXtract (model, shared, code, index, cli, .d.ts/.d.cts). */

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const pkgRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const repoRoot = path.resolve(pkgRoot, "../..");
const distDir = path.join(pkgRoot, "dist");
fs.rmSync(distDir, { recursive: true, force: true });
fs.mkdirSync(distDir, { recursive: true });

const CORE = new Set(["./canon.js", "./core.js", "./features.js", "./model.js", "./scanner.js"]);
const extPlugin = (ext, includeShared) => ({
  name: `ext-${ext}`,
  setup(b) {
    b.onResolve({ filter: /^\.\/.*\.js$/ }, (a) =>
      a.path === "./model.gen.js" ? { path: `./model.${ext}`, external: true }
        : includeShared && CORE.has(a.path) ? { path: `./shared.${ext}`, external: true } : null);
  },
});

async function runBuild(opts) {
  const res = await Bun.build(opts);
  if (!res.success) { for (const l of res.logs) console.error(l); process.exit(1); }
}

for (const [ext, format, target] of [["js", "esm", "browser"], ["cjs", "cjs", "node"]]) {
  for (const entry of ["model", "shared", "code", "index"]) {
    await runBuild({
      entrypoints: [path.join(pkgRoot, "src", (entry === "model" ? "model.gen" : entry) + ".ts")],
      outdir: distDir, naming: `${entry}.${ext}`, target, format, minify: true,
      plugins: [extPlugin(ext, entry === "code" || entry === "index")],
    });
  }
}

await runBuild({
  entrypoints: [path.join(pkgRoot, "src/cli.ts")], outdir: distDir, naming: "cli.js", target: "node", format: "esm", minify: true,
  plugins: [{ name: "ext-cli", setup(b) { b.onResolve({ filter: /^\.\/index\.js$/ }, () => ({ path: "./index.js", external: true })); } }],
});
fs.chmodSync(path.join(distDir, "cli.js"), 0o755);

const MODEL_DTS = `export interface OtpModel {
  readonly formatMajor: number; readonly formatMinor: number; readonly featureSet: number; readonly flags: number;
  readonly modelVersion: number; readonly unicodeVersion: number; readonly sameClauseMaxWidth: number;
  readonly crossClauseMaxWidth: number; readonly featureCount: number; readonly defaultAlphanumeric: boolean;
}
export declare function loadModel(data: Uint8Array): OtpModel;
export declare function decodeBase64(b64: string): Uint8Array;
export declare function decompressLzss(src: Uint8Array): Uint8Array;
`;

const INDEX_DTS = `${MODEL_DTS}
export type Decision = "accept" | "uncertain" | "reject";
export interface Options { allowBareCode?: boolean; alphanumeric?: boolean; maxLength?: number; format?: "text" | "html" | "auto"; }
export interface Span { readonly start: number; readonly end: number; }
export interface ExtractResult {
  readonly code: string; readonly rawCode: string; readonly span: Span; readonly provider: string | null;
  readonly domain: string | null; readonly expiresIn: number | null; readonly intent: string | null; readonly confidence: number;
}
export interface CandidateAnalysis {
  readonly code: string; readonly rawCode: string; readonly span: Span;
  readonly isAlphanumeric: boolean; readonly logit: number; readonly vetoes: number; readonly features: number[];
}
export interface Escalation {
  readonly maskedText: string; readonly candidateMap: Readonly<Record<string, string>>;
  readonly candidateResults: Readonly<Record<string, ExtractResult>>;
  resolve(answerLabel: string): string | null; resolveResult(answerLabel: string): ExtractResult | null;
}
export interface Analysis {
  readonly decision: Decision; readonly result: ExtractResult | null; readonly bestGuess: string | null;
  readonly confidence: number; readonly candidates: CandidateAnalysis[]; readonly reasons: string[];
  escalation(): Escalation | null; metadata(forCode: string): ExtractResult | null;
}
export declare class Extractor {
  readonly model: OtpModel; constructor(model: OtpModel); static fromBytes(data: Uint8Array): Extractor;
  analyze(text: string, options?: Options): Analysis; extract(text: string, options?: Options): ExtractResult | null;
  extractCode(text: string, options?: Options): string | null; extractHtml(html: string, options?: Options): ExtractResult | null;
  analyzeHtml(html: string, options?: Options): Analysis;
}
export declare function getDefaultExtractor(): Extractor;
export declare function createExtractor(modelBytes?: Uint8Array): Extractor;
export declare function extractCode(text: string, options?: Options): string | null;
export declare function extract(text: string, options?: Options): ExtractResult | null;
export declare function analyze(text: string, options?: Options): Analysis;
export declare function extractHtml(html: string, options?: Options): ExtractResult | null;
export declare function analyzeHtml(html: string, options?: Options): Analysis;
`;

const CODE_DTS = `${MODEL_DTS}
export interface CodeOptions { allowBareCode?: boolean; alphanumeric?: boolean; maxLength?: number; }
export declare function createCodeExtractor(modelBytes?: Uint8Array): (text: string, options?: CodeOptions) => string | null;
export declare function extractCode(text: string, options?: CodeOptions): string | null;
`;

for (const [f, c] of [["index.d.ts", INDEX_DTS], ["index.d.cts", INDEX_DTS], ["code.d.ts", CODE_DTS], ["code.d.cts", CODE_DTS]]) {
  fs.writeFileSync(path.join(distDir, f), c);
}
const rootLicense = path.join(repoRoot, "LICENSE");
if (fs.existsSync(rootLicense)) fs.copyFileSync(rootLicense, path.join(pkgRoot, "LICENSE"));
console.log("Built otpxtract dist/ (dual ESM + CJS + CLI + .d.ts/.d.cts)");
