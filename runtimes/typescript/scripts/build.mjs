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

// 1. Embedded model chunk (ESM + CJS)
await runBuild({
  entrypoints: [path.join(pkgRoot, "src/model.gen.ts")],
  outdir: distDir,
  naming: "model.js",
  target: "browser",
  format: "esm",
  minify: true,
});
await runBuild({
  entrypoints: [path.join(pkgRoot, "src/model.gen.ts")],
  outdir: distDir,
  naming: "model.cjs",
  target: "node",
  format: "cjs",
  minify: true,
});

// 2. Shared core chunk (ESM + CJS, referencing ./model.{js,cjs})
await runBuild({
  entrypoints: [path.join(pkgRoot, "src/shared.ts")],
  outdir: distDir,
  naming: "shared.js",
  target: "browser",
  format: "esm",
  minify: true,
  plugins: [createExternalPlugin("js", false)],
});
await runBuild({
  entrypoints: [path.join(pkgRoot, "src/shared.ts")],
  outdir: distDir,
  naming: "shared.cjs",
  target: "node",
  format: "cjs",
  minify: true,
  plugins: [createExternalPlugin("cjs", false)],
});

// 3. Lightweight entrypoint: otpxtract/code (ESM + CJS)
await runBuild({
  entrypoints: [path.join(pkgRoot, "src/code.ts")],
  outdir: distDir,
  naming: "code.js",
  target: "browser",
  format: "esm",
  minify: true,
  plugins: [createExternalPlugin("js", true)],
});
await runBuild({
  entrypoints: [path.join(pkgRoot, "src/code.ts")],
  outdir: distDir,
  naming: "code.cjs",
  target: "node",
  format: "cjs",
  minify: true,
  plugins: [createExternalPlugin("cjs", true)],
});

// 4. Full entrypoint: otpxtract (ESM + CJS)
await runBuild({
  entrypoints: [path.join(pkgRoot, "src/index.ts")],
  outdir: distDir,
  naming: "index.js",
  target: "browser",
  format: "esm",
  minify: true,
  plugins: [createExternalPlugin("js", true)],
});
await runBuild({
  entrypoints: [path.join(pkgRoot, "src/index.ts")],
  outdir: distDir,
  naming: "index.cjs",
  target: "node",
  format: "cjs",
  minify: true,
  plugins: [createExternalPlugin("cjs", true)],
});

// 5. CLI binary (thin ESM wrapper referencing ./index.js)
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

// 6. Dual TypeScript declarations (.d.ts for ESM + .d.cts for CJS to satisfy moduleResolution: node16/nodenext)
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
  resolve(answerLabel: string): string | null;
}

export interface Analysis {
  readonly decision: Decision;
  readonly result: ExtractResult | null;
  readonly bestGuess: string | null;
  readonly confidence: number;
  readonly candidates: CandidateAnalysis[];
  readonly reasons: string[];
  escalation(): Escalation | null;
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

export declare function loadModel(data: Uint8Array): OtpModel;
export declare function decodeBase64(b64: string): Uint8Array;
export declare function decompressLzss(src: Uint8Array): Uint8Array;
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
export declare function loadModel(data: Uint8Array): OtpModel;
export declare function decodeBase64(b64: string): Uint8Array;
export declare function decompressLzss(src: Uint8Array): Uint8Array;
`;

fs.writeFileSync(path.join(distDir, "index.d.ts"), INDEX_DTS);
fs.writeFileSync(path.join(distDir, "index.d.cts"), INDEX_DTS);
fs.writeFileSync(path.join(distDir, "code.d.ts"), CODE_DTS);
fs.writeFileSync(path.join(distDir, "code.d.cts"), CODE_DTS);

// 7. Keep LICENSE synced inside package root for npm pack
const rootLicense = path.join(repoRoot, "LICENSE");
const pkgLicense = path.join(pkgRoot, "LICENSE");
if (fs.existsSync(rootLicense)) {
  fs.copyFileSync(rootLicense, pkgLicense);
}

console.log("Built otpxtract dist/ (dual ESM + CJS + CLI + .d.ts/.d.cts)");
