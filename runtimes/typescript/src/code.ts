// Minimal tree-shakeable entrypoint ("otpxtract/code"): plain-text extractCode without structured metadata or HTML parser.

import { canonicalize } from "./canon.js";
import { extractCodeFromDoc } from "./core.js";
import { OtpModel, decodeBase64, decompressLzss, loadModel } from "./model.js";
import { MODEL_LZ_BASE64 } from "./model.gen.js";

export interface CodeOptions {
  allowBareCode?: boolean;
  alphanumeric?: boolean;
  maxLength?: number;
}

export function createCodeExtractor(modelBytes?: Uint8Array): (text: string, options?: CodeOptions) => string | null {
  const model: OtpModel = loadModel(modelBytes ?? decompressLzss(decodeBase64(MODEL_LZ_BASE64)));
  return (text: string, options?: CodeOptions): string | null => {
    const opts = options ?? {};
    if (text.length > (opts.maxLength ?? 4096)) return null;
    return extractCodeFromDoc(canonicalize(text, model.cann), model, Boolean(opts.allowBareCode), opts.alphanumeric);
  };
}

let defaultFn: ((text: string, options?: CodeOptions) => string | null) | null = null;
export function extractCode(text: string, options?: CodeOptions): string | null {
  if (!defaultFn) defaultFn = createCodeExtractor();
  return defaultFn(text, options);
}
export { loadModel, decodeBase64, decompressLzss, type OtpModel };
