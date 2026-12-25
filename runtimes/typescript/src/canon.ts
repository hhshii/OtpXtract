// Stateless 1 -> 0/1 Canonicalizer and streaming HTML email tokenizer.
// Tracks both Unicode codepoint offsets (for cross-language parity) and UTF-16 offsets (for fast JS slicing).

import { CC_DIGIT, CC_NEWLINE, CC_SPACE, CannTables } from "./model.js";

export const STYLE_BOLD = 1 << 0;
export const STYLE_LARGE_FONT = 1 << 1;
export const STYLE_CENTERED = 1 << 2;
export const STYLE_IN_LINK = 1 << 3;
export const STYLE_ISOLATED_BLOCK = 1 << 4;
export const STYLE_CODE_TAG = 1 << 5;

export interface CanonDoc {
  readonly cps: Int32Array;
  readonly classes: Uint8Array;
  readonly widths: Uint8Array;
  readonly digitScripts: Uint8Array;
  readonly srcStart: Int32Array;    // Codepoint offsets (parity with Python/Swift/Kotlin)
  readonly srcEnd: Int32Array;
  readonly u16Start: Int32Array;    // UTF-16 code unit offsets (for JS string.slice)
  readonly u16End: Int32Array;
  readonly rawUpper: Uint8Array;
  readonly styleBits: Uint8Array;
  readonly prefixWidth: Int32Array;
  readonly sourceText: string;
  readonly digitCount: number;
  readonly hasAt: boolean;
  readonly hasHash: boolean;
}

export function canonicalize(text: string, cann: CannTables, perCpStyles?: Uint8Array): CanonDoc {
  const n = text.length;
  const cps = new Int32Array(n);
  const classes = new Uint8Array(n);
  const widths = new Uint8Array(n);
  const digitScripts = new Uint8Array(n);
  const srcStart = new Int32Array(n);
  const srcEnd = new Int32Array(n);
  const u16Start = new Int32Array(n);
  const u16End = new Int32Array(n);
  const rawUpper = new Uint8Array(n);
  const styleBits = new Uint8Array(n);

  const asciiLut = cann.asciiLut;
  let len = 0;
  let u16Idx = 0;
  let cpIdx = 0;
  let digitCount = 0;
  let hasAt = false;
  let hasHash = false;

  while (u16Idx < n) {
    const c0 = text.charCodeAt(u16Idx);
    const st = perCpStyles ? perCpStyles[cpIdx] : 0;

    if (c0 < 128) {
      const entry = asciiLut[c0];
      const kind = entry >>> 20;
      const curCpIdx = cpIdx++;
      const curU16 = u16Idx++;
      if (kind === 0) {
        const f = entry & 0xff;
        if (f === 64) hasAt = true;
        else if (f === 35) hasHash = true;
        cps[len] = f; classes[len] = (entry >>> 8) & 0xff; widths[len] = (entry >>> 16) & 3;
        digitScripts[len] = 0; srcStart[len] = curCpIdx; srcEnd[len] = curCpIdx + 1;
        u16Start[len] = curU16; u16End[len] = curU16 + 1;
        rawUpper[len] = (entry >>> 18) & 1; styleBits[len] = st;
        len++;
      } else if (kind === 5) {
        digitCount++;
        cps[len] = c0; classes[len] = CC_DIGIT; widths[len] = 1;
        digitScripts[len] = 1; srcStart[len] = curCpIdx; srcEnd[len] = curCpIdx + 1;
        u16Start[len] = curU16; u16End[len] = curU16 + 1;
        rawUpper[len] = 0; styleBits[len] = st;
        len++;
      } else if (kind === 2) {
        if (len > 0 && classes[len - 1] !== CC_SPACE && classes[len - 1] !== CC_NEWLINE) {
          cps[len] = 0x20; classes[len] = CC_SPACE; widths[len] = 1;
          digitScripts[len] = 0; srcStart[len] = curCpIdx; srcEnd[len] = curCpIdx + 1;
          u16Start[len] = curU16; u16End[len] = curU16 + 1;
          rawUpper[len] = 0; styleBits[len] = st;
          len++;
        }
      } else if (kind === 3 || (kind === 4 && !(u16Idx < n && text.charCodeAt(u16Idx) === 0x0a))) {
        if (len > 0 && classes[len - 1] === CC_SPACE) len--;
        if (len > 0) {
          cps[len] = 0x0a; classes[len] = CC_NEWLINE; widths[len] = 1;
          digitScripts[len] = 0; srcStart[len] = curCpIdx; srcEnd[len] = curCpIdx + 1;
          u16Start[len] = curU16; u16End[len] = curU16 + 1;
          rawUpper[len] = 0; styleBits[len] = st;
          len++;
        }
      }
      continue;
    }

    const origCp = text.codePointAt(u16Idx)!;
    const step = origCp > 0xffff ? 2 : 1;
    const curCpIdx = cpIdx++;
    const curU16Start = u16Idx;
    u16Idx += step;

    if (cann.isDrop(origCp)) continue;

    if (
      origCp === 0x00a0 || origCp === 0x1680 ||
      (origCp >= 0x2000 && origCp <= 0x200a) || origCp === 0x202f || origCp === 0x205f || origCp === 0x3000
    ) {
      if (len === 0 || classes[len - 1] === CC_SPACE || classes[len - 1] === CC_NEWLINE) continue;
      cps[len] = 0x20; classes[len] = CC_SPACE; widths[len] = 1; digitScripts[len] = 0;
      srcStart[len] = curCpIdx; srcEnd[len] = curCpIdx + 1;
      u16Start[len] = curU16Start; u16End[len] = u16Idx;
      rawUpper[len] = 0; styleBits[len] = st; len++;
      continue;
    }

    const nd = cann.ndDigitPacked(origCp);
    if (nd >= 0) {
      digitCount++;
      cps[len] = 48 + (nd >> 8); classes[len] = CC_DIGIT; widths[len] = 1; digitScripts[len] = nd & 0xff;
      srcStart[len] = curCpIdx; srcEnd[len] = curCpIdx + 1;
      u16Start[len] = curU16Start; u16End[len] = u16Idx;
      rawUpper[len] = 0; styleBits[len] = st; len++;
      continue;
    }

    const isUp = origCp >= 0xff21 && origCp <= 0xff3a ? 1 : 0;
    const folded = cann.foldCp(origCp);
    const packed = cann.classifyPacked(folded);
    const cc = packed >> 8;
    const w = packed & 0xff;
    if (cc === CC_SPACE) {
      if (len === 0 || classes[len - 1] === CC_SPACE || classes[len - 1] === CC_NEWLINE) continue;
      cps[len] = 0x20; classes[len] = CC_SPACE; widths[len] = 1; digitScripts[len] = 0;
      srcStart[len] = curCpIdx; srcEnd[len] = curCpIdx + 1;
      u16Start[len] = curU16Start; u16End[len] = u16Idx;
      rawUpper[len] = 0; styleBits[len] = st; len++;
      continue;
    }

    if (folded === 64) hasAt = true;
    else if (folded === 35) hasHash = true;
    cps[len] = folded; classes[len] = cc; widths[len] = w; digitScripts[len] = 0;
    srcStart[len] = curCpIdx; srcEnd[len] = curCpIdx + 1;
    u16Start[len] = curU16Start; u16End[len] = u16Idx;
    rawUpper[len] = isUp; styleBits[len] = st; len++;
  }

  while (len > 0 && (classes[len - 1] === CC_SPACE || classes[len - 1] === CC_NEWLINE)) len--;

  const pw = new Int32Array(len + 1);
  let acc = 0;
  for (let i = 0; i < len; i++) {
    acc += widths[i];
    pw[i + 1] = acc;
  }

  return {
    cps: cps.subarray(0, len),
    classes: classes.subarray(0, len),
    widths: widths.subarray(0, len),
    digitScripts: digitScripts.subarray(0, len),
    srcStart: srcStart.subarray(0, len),
    srcEnd: srcEnd.subarray(0, len),
    u16Start: u16Start.subarray(0, len),
    u16End: u16End.subarray(0, len),
    rawUpper: rawUpper.subarray(0, len),
    styleBits: styleBits.subarray(0, len),
    prefixWidth: pw,
    sourceText: text,
    digitCount,
    hasAt,
    hasHash,
  };
}
