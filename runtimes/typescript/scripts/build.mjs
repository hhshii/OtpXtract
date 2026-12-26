#!/usr/bin/env bun
/**
 * Builds the standards-compliant dual ESM + CJS npm package for OtpXtract.
 *
 * Layout inside dist/:
 *   model.js / model.cjs    - Embedded LZSS+Base64 .otpx model (~20 KB each; placed adjacent so .tgz gzip deduplicates them)
 *   shared.js / shared.cjs  - Shared zero-regex core (Canon + AC + Scanner + Features + GBDT, ~31 KB each)
 *   code.js / code.cjs      - Lightweight "otpxtract/code" entrypoint (~0.5 KB, imports ./shared + ./model)
 *   index.js / index.cjs    - Full "otpxtract" entrypoint (~24 KB, adds HTML tokenizer + provider/expiry/escalation)
 *   cli.js                  - Minified ESM Node CLI (~1 KB, imports ./index.js)
 *   index.d.ts / index.d.cts / code.d.ts / code.d.cts - Strict ESM & CJS type declarations
 */

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const pkgRoot = path.resolve(__dirname, "..");
const repoRoot = path.resolve(pkgRoot, "../..");
const distDir = path.join(pkgRoot, "dist");

fs.rmSync(distDir, { recursive: true, force: true });
fs.mkdirSync(distDir, { recursive: true });

const CORE_MODULES = new Set([
  "./canon.js",
  "./core.js",
  "./features.js",
  "./model.js",
  "./scanner.js",
]);

function createExternalPlugin(ext, includeShared) {
  return {
    name: `externalize-${ext}`,
    setup(build) {
      build.onResolve({ filter: /^\.\/.*\.js$/ }, (args) => {
        if (args.path === "./model.gen.js") {
          return { path: `./model.${ext}`, external: true };
        }
        if (includeShared && CORE_MODULES.has(args.path)) {
          return { path: `./shared.${ext}`, external: true };
        }
        return null;
      });
    },
  };
}

async function runBuild(opts) {
  const res = await Bun.build(opts);
  if (!res.success) {
    for (const log of res.logs) console.error(log);
    process.exit(1);
  }
}

// ESM and CommonJS have the same chunk graph. The CLI imports the full ESM entry.
for (const [ext, format, target] of [["js", "esm", "browser"], ["cjs", "cjs", "node"]]) {
  for (const entry of ["model", "shared", "code", "index"]) {
    const source = entry === "model" ? "model.gen" : entry;
    await runBuild({
      entrypoints: [path.join(pkgRoot, "src", source + ".ts")],
      outdir: distDir,
      naming: entry + "." + ext,
      target,
      format,
      minify: true,
      plugins: [createExternalPlugin(ext, entry === "code" || entry === "index")],
    });
  }
}

await runBuild({
  entrypoints: [path.join(pkgRoot, "src/cli.ts")],
  outdir: distDir,
  naming: "cli.js",
  target: "node",
  format: "esm",
  minify: true,
  plugins: [
    {
      name: "externalize-cli-index",
      setup(build) {
        build.onResolve({ filter: /^\.\/index\.js$/ }, () => ({
          path: "./index.js",
          external: true,
        }));
      },
    },
  ],
});
fs.chmodSync(path.join(distDir, "cli.js"), 0o755);

// Dual TypeScript declarations (.d.ts for ESM + .d.cts for CJS to satisfy moduleResolution: node16/nodenext)
const MODEL_DTS = `export interface OtpModel {
  readonly formatMajor: number;
  readonly formatMinor: number;
  readonly featureSet: number;
  readonly flags: number;
  readonly modelVersion: number;
  readonly unicodeVersion: number;
  readonly sameClauseMaxWidth: number;
  readonly crossClauseMaxWidth: number;
  readonly featureCount: number;
  readonly defaultAlphanumeric: boolean;
}
export declare function loadModel(data: Uint8Array): OtpModel;
export declare function decodeBase64(b64: string): Uint8Array;
export declare function decompressLzss(src: Uint8Array): Uint8Array;
`;

const INDEX_DTS = `${MODEL_DTS}
export type Decision = "accept" | "uncertain" | "reject";

export interface Options {
  allowBareCode?: boolean;
  alphanumeric?: boolean;
  maxLength?: number;
  format?: "text" | "html" | "auto";
}

export interface Span {
  readonly start: number;
  readonly end: number;
}

export interface ExtractResult {
  readonly code: string;
  readonly rawCode: string;
  readonly span: Span;
  readonly provider: string | null;
  readonly domain: string | null;
  readonly expiresIn: number | null;
  readonly intent: string | null;
  readonly confidence: number;
}

export interface CandidateAnalysis {
  readonly code: string;
  readonly rawCode: string;
  readonly span: Span;
  readonly isAlphanumeric: boolean;
  readonly logit: number;
  readonly vetoes: number;
  readonly features: number[];
}

export interface Escalation {
  readonly maskedText: string;
  readonly candidateMap: Readonly<Record<string, string>>;
  readonly candidateResults: Readonly<Record<string, ExtractResult>>;
  resolve(answerLabel: string): string | null;
  resolveResult(answerLabel: string): ExtractResult | null;
}

export interface Analysis {
  readonly decision: Decision;
  readonly result: ExtractResult | null;
  readonly bestGuess: string | null;
  readonly confidence: number;
  readonly candidates: CandidateAnalysis[];
  readonly reasons: string[];
  escalation(): Escalation | null;
  metadata(forCode: string): ExtractResult | null;
}

export declare class Extractor {
  readonly model: OtpModel;
  constructor(model: OtpModel);
  static fromBytes(data: Uint8Array): Extractor;
  analyze(text: string, options?: Options): Analysis;
  extract(text: string, options?: Options): ExtractResult | null;
  extractCode(text: string, options?: Options): string | null;
  extractHtml(html: string, options?: Options): ExtractResult | null;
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
export interface CodeOptions {
  allowBareCode?: boolean;
  alphanumeric?: boolean;
  maxLength?: number;
}

export declare function createCodeExtractor(
  modelBytes?: Uint8Array
): (text: string, options?: CodeOptions) => string | null;
export declare function extractCode(text: string, options?: CodeOptions): string | null;
`;

fs.writeFileSync(path.join(distDir, "index.d.ts"), INDEX_DTS);
fs.writeFileSync(path.join(distDir, "index.d.cts"), INDEX_DTS);
fs.writeFileSync(path.join(distDir, "code.d.ts"), CODE_DTS);
fs.writeFileSync(path.join(distDir, "code.d.cts"), CODE_DTS);

// Keep LICENSE synced inside package root for npm pack
const rootLicense = path.join(repoRoot, "LICENSE");
const pkgLicense = path.join(pkgRoot, "LICENSE");
if (fs.existsSync(rootLicense)) {
  fs.copyFileSync(rootLicense, pkgLicense);
}

console.log("Built otpxtract dist/ (dual ESM + CJS + CLI + .d.ts/.d.cts)");
