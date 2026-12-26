// Stateless 1 -> 0/1 Canonicalizer and streaming HTML email tokenizer.
// Tracks both Unicode codepoint offsets (for cross-language parity) and UTF-16 offsets (for fast JS slicing).

import { CC_DIGIT, CC_NEWLINE, CC_SPACE, CannTables, DIGIT, DROP } from "./model.js";

export const STYLE_BOLD = 1 << 0;
export const STYLE_LARGE_FONT = 1 << 1;
export const STYLE_CENTERED = 1 << 2;
export const STYLE_IN_LINK = 1 << 3;
export const STYLE_ISOLATED_BLOCK = 1 << 4;
export const STYLE_CODE_TAG = 1 << 5;

export interface CanonDoc {
  readonly cps: Int32Array;
  readonly classes: Uint8Array;
  readonly digitScripts: Uint8Array;
  readonly srcStart: Int32Array;    // Codepoint offsets (parity with Python/Swift/Kotlin)
  readonly u16Start: Int32Array;    // UTF-16 code unit offsets (for JS string.slice)
  readonly sourceStyles?: Uint8Array;
  readonly prefixWidth: Int32Array;
  readonly sourceText: string;
  readonly digitCount: number;
  readonly hasAt: boolean;
  readonly hasHash: boolean;
}

// A canonical scalar always consumes exactly one source scalar.
export function utf16End(doc: CanonDoc, endCp: number): number {
  const last = doc.u16Start[endCp - 1];
  return last + (doc.sourceText.codePointAt(last)! > 0xffff ? 2 : 1);
}

// Return the UTF-16 offset immediately after at most limit Unicode scalars.
export function prefixEnd(text: string, limit: number): number {
  if (text.length <= limit) return text.length;
  let offset = 0;
  for (let count = 0; count < limit && offset < text.length; count++) {
    offset += text.codePointAt(offset)! > 0xffff ? 2 : 1;
  }
  return offset;
}

export function exceedsLimit(text: string, limit: number): boolean {
  return text.length > limit && (text.length > 2 * limit || prefixEnd(text, limit) < text.length);
}

export function prepareText(text: string, cann: CannTables, limit?: number | null, diagnostics = false, columns?: ReturnType<typeof allocateColumns>): CanonDoc | null {
  if (exceedsLimit(text, limit ?? 4096)) return null;
  // Even a mixed code contains a digit. Non-ASCII scalars require the model's Nd lookup.
  if (!diagnostics) {
    let i = 0;
    while (i < text.length) {
      const c = text.charCodeAt(i);
      if (c >= 128 || (c >= 48 && c <= 57)) break;
      i++;
    }
    if (i === text.length) return null;
  }
  return canonicalize(text, cann, undefined, columns);
}

export function allocateColumns(n: number) {
  // A single backing store for four word columns and two byte columns.
  const word = n * Int32Array.BYTES_PER_ELEMENT;
  const bytes = 4 * word + Int32Array.BYTES_PER_ELEMENT;
  const buffer = new ArrayBuffer(bytes + 2 * n);
  const cps = new Int32Array(buffer, 0, n);
  const srcStart = new Int32Array(buffer, word, n);
  const u16Start = new Int32Array(buffer, 2 * word, n);
  const prefixWidth = new Int32Array(buffer, 3 * word, n + 1);
  const classes = new Uint8Array(buffer, bytes, n);
  const digitScripts = new Uint8Array(buffer, bytes + n, n);

  return { data: new Uint8Array(buffer), cps, srcStart, u16Start, prefixWidth, classes, digitScripts };
}

export function canonicalize(text: string, cann: CannTables, perCpStyles?: Uint8Array, columns = allocateColumns(text.length)): CanonDoc {
  const n = text.length;
  const { cps, srcStart, u16Start, prefixWidth, classes, digitScripts } = columns;
  let len = 0, cpIndex = 0, digitCount = 0;
  let hasAt = false, hasHash = false;
  for (let offset = 0; offset < n; cpIndex++) {
    const start = offset;
    const cp = text.codePointAt(offset)!;
    offset += cp > 0xffff ? 2 : 1;
    const entry = cann.entry(cp);
    if (cp === 13 ? text.charCodeAt(offset) === 10 : entry & DROP) continue;
    const script = (entry & DIGIT) ? (entry >>> 16) & 255 : 0;
    let folded = cp, cw = entry & 255;
    if (cp === 13 || cp === 10) {
      folded = 10;
      cw = (CC_NEWLINE << 2) | 1;
    } else if (script) {
      folded = (entry >>> 8) & 255;
      cw = (CC_DIGIT << 2) | 1;
    } else if (cp === 9 || cp === 32 || cp === 0xa0 || cp === 0x1680 || (cp >= 0x2000 && cp <= 0x200a) ||
               cp === 0x202f || cp === 0x205f || cp === 0x3000) {
      cw = (CC_SPACE << 2) | 1;
    } else if (entry >= 256) {
      folded = (entry >>> 8) - 1;
      cw = cann.entry(folded) & 255;
    }
    const cc = cw >>> 2;
    let width = cw & 3;
    if (cc === CC_SPACE) {
      if (!len || classes[len - 1] === CC_SPACE || classes[len - 1] === CC_NEWLINE) continue;
      folded = 32;
      width = 1;
    } else if (cc === CC_NEWLINE && cp < 128) {
      if (len && classes[len - 1] === CC_SPACE) len--;
      if (!len) continue;
    }
    if (script) digitCount++;
    if (folded === 64) hasAt = true;
    if (folded === 35) hasHash = true;
    cps[len] = folded;
    classes[len] = cc;
    digitScripts[len] = script;
    srcStart[len] = cpIndex;
    u16Start[len] = start;
    prefixWidth[len + 1] = prefixWidth[len] + width;
    len++;
  }
  while (len && (classes[len - 1] === CC_SPACE || classes[len - 1] === CC_NEWLINE)) len--;

  return {
    cps: len === cps.length ? cps : cps.subarray(0, len),
    classes: len === classes.length ? classes : classes.subarray(0, len),
    digitScripts, srcStart, u16Start, prefixWidth,
    sourceStyles: perCpStyles,
    sourceText: text, digitCount, hasAt, hasHash,
  };
}
