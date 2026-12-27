// Stateless 1 -> 0/1 Canonicalizer with zero-branch printable ASCII fast path and reusable scratch columns.

import { CANN_ASCII_NL, CANN_DROP_CC, CANN_IS_CR, CC_DIGIT, CC_NEWLINE, CC_SPACE, CannTables } from "./model.js";

export const STYLE_BOLD = 1, STYLE_LARGE_FONT = 2, STYLE_CENTERED = 4;
export const STYLE_IN_LINK = 8, STYLE_ISOLATED_BLOCK = 16, STYLE_CODE_TAG = 32;

export interface CanonDoc {
  readonly cps: Int32Array;
  readonly classes: Uint8Array;
  readonly digitScripts: Uint8Array;
  readonly srcStart: Int32Array;
  readonly u16Start: Int32Array;
  readonly sourceStyles?: Uint8Array;
  readonly prefixWidth: Int32Array;
  readonly sourceText: string;
  readonly len: number;
  readonly digitCount: number;
  readonly hasAt: boolean;
  readonly hasHash: boolean;
  readonly unitWidth: boolean;
}

export function utf16End(doc: CanonDoc, endCp: number): number {
  const last = doc.u16Start[endCp - 1];
  return last + (doc.sourceText.codePointAt(last)! > 0xffff ? 2 : 1);
}

export function prefixEnd(text: string, limit: number): number {
  if (text.length <= limit) return text.length;
  let offset = 0;
  for (let count = 0; count < limit && offset < text.length; count++) offset += text.codePointAt(offset)! > 0xffff ? 2 : 1;
  return offset;
}

export const exceedsLimit = (text: string, limit: number) =>
  text.length > limit && (text.length > 2 * limit || prefixEnd(text, limit) < text.length);

export function allocateColumns(n: number) {
  const word = n * 4, bytes = 4 * word + 4, buffer = new ArrayBuffer(bytes + 2 * n);
  return {
    cps: new Int32Array(buffer, 0, n), srcStart: new Int32Array(buffer, word, n),
    u16Start: new Int32Array(buffer, 2 * word, n), prefixWidth: new Int32Array(buffer, 3 * word, n + 1),
    classes: new Uint8Array(buffer, bytes, n), digitScripts: new Uint8Array(buffer, bytes + n, n),
  };
}
export type Columns = ReturnType<typeof allocateColumns>;

export function prepareText(text: string, cann: CannTables, limit?: number | null, diagnostics = false, columns?: Columns, codeOnly = false): CanonDoc | null {
  if (exceedsLimit(text, limit ?? 4096)) return null;
  if (!diagnostics) {
    let i = 0;
    while (i < text.length) { const c = text.charCodeAt(i); if (c >= 128 || (c >= 48 && c <= 57)) break; i++; }
    if (i === text.length) return null;
  }
  return canonicalize(text, cann, undefined, columns, codeOnly);
}

export function canonicalize(text: string, cann: CannTables, perCpStyles?: Uint8Array, columns = allocateColumns(text.length), codeOnly = false): CanonDoc {
  const n = text.length, trackSrc = !codeOnly, { cps, srcStart, u16Start, prefixWidth, classes, digitScripts } = columns;
  const ascii = cann.ascii, pages = cann.pages, simple = cann.asciiSimple;
  let len = 0, cpIndex = 0, digitCount = 0, hasAt = false, hasHash = false, unitWidth = true;

  for (let offset = 0; offset < n; cpIndex++) {
    const start = offset, c0 = text.charCodeAt(offset);
    // Ultra-hot branchless fast path for printable ASCII (33..126) when table is standard ASCII.
    if (simple && c0 >= 33 && c0 <= 126) {
      const e = ascii[c0], folded = e & 0x7f, script = (e >>> 8) & 0x7f;
      if (script) digitCount++;
      else if (folded === 64) hasAt = true;
      else if (folded === 35) hasHash = true;
      cps[len] = folded; classes[len] = (e >>> 21) & 15; digitScripts[len] = script | ((e >>> 22) & 0x80);
      if (trackSrc) { srcStart[len] = cpIndex; u16Start[len] = start; }
      if (!unitWidth) prefixWidth[len + 1] = prefixWidth[len] + 1;
      len++; offset++;
      continue;
    }
    const cp = c0 < 0xd800 || c0 > 0xdbff ? c0 : text.codePointAt(offset)!;
    offset += cp > 0xffff ? 2 : 1;
    const e = cp < 128 ? ascii[cp] : pages[cp >>> 8][cp & 255];
    const cc = (e >>> 21) & 15;
    if (cc === CANN_DROP_CC || ((e & CANN_IS_CR) && offset < n && text.charCodeAt(offset) === 10)) continue;
    if (cc === CC_SPACE) {
      if (!len || classes[len - 1] === CC_SPACE || classes[len - 1] === CC_NEWLINE) continue;
      cps[len] = 32; classes[len] = CC_SPACE; digitScripts[len] = 0;
      if (trackSrc) { srcStart[len] = cpIndex; u16Start[len] = start; }
      if (!unitWidth) prefixWidth[len + 1] = prefixWidth[len] + 1;
      len++; continue;
    }
    if (cc === CC_NEWLINE && (e & CANN_ASCII_NL)) {
      if (len && classes[len - 1] === CC_SPACE) len--;
      if (!len) continue;
    }
    let folded: number, script = 0, width = 1;
    if (cc === CC_DIGIT) {
      folded = e & 0xff; script = (e >>> 8) & 0x7f; digitCount++;
    } else {
      const fRaw = e & 0x1fffff;
      folded = fRaw === 0 ? cp : fRaw;
      script = (e >>> 22) & 0x80;
      width = (e >>> 25) & 3;
      if (width !== 1 && unitWidth) {
        unitWidth = false;
        for (let k = 0; k <= len; k++) prefixWidth[k] = k;
      }
      if (folded === 64) hasAt = true; else if (folded === 35) hasHash = true;
    }
    cps[len] = folded; classes[len] = cc; digitScripts[len] = script;
    if (trackSrc) { srcStart[len] = cpIndex; u16Start[len] = start; }
    if (!unitWidth) prefixWidth[len + 1] = prefixWidth[len] + width;
    len++;
  }
  while (len && (classes[len - 1] === CC_SPACE || classes[len - 1] === CC_NEWLINE)) len--;

  return {
    cps, classes, digitScripts, srcStart, u16Start, prefixWidth,
    sourceStyles: perCpStyles, sourceText: text, len, digitCount, hasAt, hasHash, unitWidth,
  };
}
