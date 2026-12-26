// Minimal tree-shakeable entrypoint ("otpxtract/code"): plain-text extractCode without structured metadata or HTML parser.

import { codeFromText, type CodeOptions } from "./core.js";
import { defaultModel, loadModel } from "./model.js";

export type { CodeOptions };

export function createCodeExtractor(modelBytes?: Uint8Array): (text: string, options?: CodeOptions) => string | null {
  const model = modelBytes ? loadModel(modelBytes) : defaultModel();
  return (text, options) => codeFromText(text, model, options);
}

export function extractCode(text: string, options?: CodeOptions): string | null {
  return codeFromText(text, defaultModel(), options);
}

export { loadModel, decodeBase64, decompressLzss, type OtpModel } from "./model.js";
