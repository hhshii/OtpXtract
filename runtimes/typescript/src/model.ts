// Binary .otpx model loader, pre-resolved CANN tables, O(1) compact DFA Aho-Corasick, and packed GBDT evaluator.

import { MODEL_LZ_BASE64 } from "./model.gen.js";

export const FORMAT_MAJOR = 1, FEATURE_SET_V1 = 1, FEATURE_COUNT = 48, FLAG_DEFAULT_ALPHANUMERIC = 1;
export const CC_OTHER = 0, CC_SPACE = 1, CC_NEWLINE = 2, CC_DIGIT = 3, CC_ASCII_LETTER = 4;
export const CC_OTHER_LETTER = 5, CC_LETTER_CONT = 6, CC_CURRENCY = 7, CC_CLAUSE_HARD = 8, CC_COLON = 9;
export const CAT_STRONG_LABEL = 0, CAT_SHORT_LABEL = 1, CAT_WEAK_LABEL = 2, CAT_AUTH_PURPOSE = 3;
export const CAT_INPUT_ACTION = 4, CAT_EXPIRY = 5, CAT_SECRECY = 6, CAT_REF_BEFORE = 7;
export const CAT_REF_AFTER = 8, CAT_OTHER_PURPOSE = 9, CAT_DESTINATION = 10, CAT_PASSIVE_STATUS = 11;
export const CAT_DISTRACTION = 12, CAT_UNIT_TIME = 13, CAT_COPULA = 14, CAT_ALTERNATIVE = 15;
export const CAT_LIST_INTRO = 16, CAT_CHANGE_CONTACT = 17, CAT_APPROVAL = 18;

export const CANN_DROP_CC = 15, CANN_ASCII_NL = 1 << 27, CANN_IS_CR = 1 << 28;
const RAW_DROP = 1 << 30, RAW_DIGIT = 1 << 29;

const B64_LUT = new Int8Array(128).fill(-1);
{
  const a = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  for (let i = 0; i < 64; i++) B64_LUT[a.charCodeAt(i)] = i;
}

export function decodeBase64(b64: string): Uint8Array {
  let clean = 0, pad = 0;
  for (let i = 0; i < b64.length; i++) {
    const c = b64.charCodeAt(i);
    if (c === 61) pad++;
    else if (c < 128 && B64_LUT[c] >= 0) clean++;
  }
  const outLen = ((clean + pad) >> 2) * 3 - pad, out = new Uint8Array(outLen);
  let oi = 0, acc = 0, bits = 0;
  for (let i = 0; i < b64.length; i++) {
    const c = b64.charCodeAt(i);
    if (c === 61) break;
    const v = c < 128 ? B64_LUT[c] : -1;
    if (v < 0) continue;
    acc = (acc << 6) | v; bits += 6;
    if (bits >= 8) { bits -= 8; if (oi < outLen) out[oi++] = (acc >> bits) & 0xff; }
  }
  return out;
}

export function decompressLzss(data: Uint8Array): Uint8Array {
  if (data.length < 4) throw new Error("LZSS truncated");
  const outLen = u32(data, 0);
  if (outLen > 9 * (data.length - 4)) throw new Error("Invalid LZSS length");
  const out = new Uint8Array(outLen);
  for (let inp = 4, op = 0; op < outLen; ) {
    if (inp >= data.length) throw new Error("LZSS truncated");
    const flags = data[inp++];
    for (let bit = 0; bit < 8 && op < outLen; bit++) {
      if (!(flags & (1 << bit))) {
        if (inp >= data.length) throw new Error("LZSS truncated");
        out[op++] = data[inp++];
      } else {
        if (inp + 2 > data.length) throw new Error("LZSS truncated");
        const tok = data[inp] | (data[inp + 1] << 8); inp += 2;
        const dist = (tok >> 4) + 1, mlen = (tok & 15) + 3;
        if (dist > op || op + mlen > outLen) throw new Error("Invalid LZSS match");
        for (let k = 0, src = op - dist; k < mlen; k++) out[op + k] = out[src + k];
        op += mlen;
      }
    }
  }
  return out;
}

const CRC_TABLE = new Uint32Array(256);
for (let i = 0; i < 256; i++) {
  let c = i;
  for (let k = 0; k < 8; k++) c = (c & 1) ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
  CRC_TABLE[i] = c >>> 0;
}

const u16 = (b: Uint8Array, o: number) => b[o] | (b[o + 1] << 8);
const i16 = (b: Uint8Array, o: number) => { const v = u16(b, o); return v >= 0x8000 ? v - 0x10000 : v; };
const i32 = (b: Uint8Array, o: number) => b[o] | (b[o + 1] << 8) | (b[o + 2] << 16) | (b[o + 3] << 24);
const u32 = (b: Uint8Array, o: number) => i32(b, o) >>> 0;

export class CannTables {
  readonly ascii: Int32Array;
  readonly pages: Int32Array[];
  readonly asciiSimple: boolean;

  constructor(payload: Uint8Array) {
    let off = 0;
    const readUleb = (): number => {
      let v = 0, sh = 0;
      while (true) {
        if (off >= payload.length || sh > 21) throw new Error("Invalid CANN integer");
        const b = payload[off++]; v |= (b & 0x7f) << sh;
        if (!(b & 0x80)) return v >>> 0;
        sh += 7;
      }
    };
    const readCount = () => { const c = readUleb(); if (c * 2 > payload.length - off) throw new Error("Invalid CANN count"); return c; };
    const readSleb = () => { const u = readUleb(); return (u >>> 1) ^ -(u & 1); };
    const readByte = () => { if (off >= payload.length) throw new Error("CANN truncated"); return payload[off++]; };

    const uniform: Int32Array[] = [];
    const shared = (cw: number) => uniform[cw] ??= new Int32Array(256).fill(cw);
    const rawPages = new Array<Int32Array>(0x1100).fill(shared(1));
    const writable = (page: number) => {
      const row = rawPages[page];
      if (row === uniform[row[0]]) rawPages[page] = row.slice();
      return rawPages[page];
    };
    const setRaw = (cp: number, action: number) => {
      const row = writable(cp >>> 8), i = cp & 255;
      if (!(row[i] & RAW_DIGIT)) row[i] = action | (row[i] & (RAW_DROP | 255));
    };
    const fold = (cp: number, dst: number) => setRaw(cp, (dst + 1) << 8);
    const digits = (zero: number, script: number) => { for (let i = 0; i < 10; i++) setRaw(zero + i, RAW_DIGIT | (script << 16) | ((48 + i) << 8)); };

    let prev = 0;
    for (let i = 0, n = readCount(); i < n; i++) {
      const start = prev + readUleb(), end = start + readUleb(), cw = readByte();
      if (end > 0x10ffff || (i && start <= prev)) throw new Error("Invalid CANN class");
      for (let p = start >>> 8; p <= (end >>> 8); p++) {
        const lo = Math.max(0, start - p * 256), hi = Math.min(256, end + 1 - p * 256);
        if (!lo && hi === 256) rawPages[p] = shared(cw);
        else writable(p).fill(cw, lo, hi);
      }
      prev = end;
    }
    prev = 0;
    for (let i = 0, n = readCount(); i < n; i++) {
      const start = prev + readUleb(), end = start + readUleb();
      if (end > 0x10ffff || (i && start <= prev)) throw new Error("Invalid CANN drop");
      for (let cp = start; cp <= end; cp++) setRaw(cp, RAW_DROP);
      prev = end;
    }
    digits(48, 1); digits(0xff10, 2);
    prev = 0;
    for (let i = 0, n = readCount(); i < n; i++) {
      const zero = prev + readUleb(), script = readByte();
      if (!script || zero + 9 > 0x10ffff || (i && zero <= prev)) throw new Error("Invalid CANN digit");
      if (zero >= 0x660) digits(zero, script);
      prev = zero;
    }
    for (let cp = 65; cp <= 90; cp++) fold(cp, cp + 32);
    prev = 0;
    for (let i = 0, n = readCount(); i < n; i++) {
      const start = prev + readUleb(), end = start + readUleb(), stride = readByte(), delta = readSleb();
      if (!stride || end > 0x10ffff || (i && start <= prev) || start + delta < 0 || end + delta > 0x10ffff) throw new Error("Invalid CANN fold run");
      for (let cp = start; cp <= end; cp += stride) if (cp >= 128) fold(cp, cp + delta);
      prev = start;
    }
    prev = 0;
    for (let i = 0, n = readCount(); i < n; i++) {
      const src = prev + readUleb(), dst = src + readSleb();
      if (src > 0x10ffff || (i && src <= prev) || dst < 0 || dst > 0x10ffff || (src < 128 && dst >= 128)) throw new Error("Invalid CANN fold");
      fold(src, dst);
      prev = src;
    }

    const resolvedUniform: Int32Array[] = [];
    const pages = this.pages = new Array<Int32Array>(0x1100);
    for (let page = 0; page < 0x1100; page++) {
      const row = rawPages[page];
      if (page !== 0 && page !== 0x16 && page !== 0x20 && page !== 0x30 && row === uniform[row[0]]) {
        const cw = row[0], cc = cw >>> 2;
        pages[page] = resolvedUniform[cw] ??= new Int32Array(256).fill(cc === CC_SPACE ? (32 | (CC_SPACE << 21) | (1 << 25)) : ((cc << 21) | ((cw & 3) << 25)));
        continue;
      }
      const out = new Int32Array(256), base = page << 8;
      for (let i = 0; i < 256; i++) {
        const cp = base | i, raw = row[i];
        if (cp === 13) out[i] = 10 | (CC_NEWLINE << 21) | (1 << 25) | CANN_ASCII_NL | CANN_IS_CR;
        else if (raw & RAW_DROP) out[i] = CANN_DROP_CC << 21;
        else if (cp === 10) out[i] = 10 | (CC_NEWLINE << 21) | (1 << 25) | CANN_ASCII_NL;
        else if (raw & RAW_DIGIT) out[i] = ((raw >>> 8) & 255) | (((raw >>> 16) & 255) << 8) | (CC_DIGIT << 21) | (1 << 25);
        else if (cp === 9 || cp === 32 || cp === 0xa0 || cp === 0x1680 || (cp >= 0x2000 && cp <= 0x200a) || cp === 0x202f || cp === 0x205f || cp === 0x3000) {
          out[i] = 32 | (CC_SPACE << 21) | (1 << 25);
        } else {
          const folded = raw >= 256 ? (raw >>> 8) - 1 : cp;
          const cw = rawPages[folded >>> 8][folded & 255] & 255, cc = cw >>> 2;
          const upperBit = (cp >= 65 && cp <= 90) || (cp >= 0xff21 && cp <= 0xff3a) ? (1 << 29) : 0;
          out[i] = cc === CC_SPACE ? (32 | (CC_SPACE << 21) | (1 << 25)) : ((folded === cp && cp >= 128 ? 0 : folded) | (cc << 21) | ((cw & 3) << 25) | upperBit);
        }
      }
      pages[page] = out;
    }

    this.ascii = pages[0].subarray(0, 128);
    let simple = true;
    for (let cp = 0; cp < 128; cp++) {
      const e = this.ascii[cp], cc = (e >>> 21) & 15;
      if (cc === CANN_DROP_CC || ((e >>> 25) & 3) !== 1 || (cc === CC_SPACE && cp !== 9 && cp !== 32) || (cc === CC_NEWLINE && cp !== 10 && cp !== 13)) { simple = false; break; }
    }
    this.asciiSimple = simple;
  }

  entry(cp: number): number { return this.pages[cp >>> 8][cp & 255]; }
}

export class ACAutomaton {
  readonly numStates: number;
  readonly byteToSym = new Uint8Array(256);
  readonly rowOff: Int32Array;
  readonly dfa: Int32Array;
  readonly singleSym: Uint8Array;
  readonly singleNext: Int32Array;
  readonly fail: Int32Array;
  readonly outStart: Int32Array;
  readonly outCatMask: Uint32Array;
  readonly outCpLen: Uint8Array;
  readonly outFlags: Uint8Array;

  constructor(payload: Uint8Array) {
    const catCount = u16(payload, 0), entryCount = u32(payload, 2);
    let off = 6;
    if (catCount > 32 || entryCount > (payload.length - off) / 3) throw new Error("Invalid LEXI header");

    const terms: Uint8Array[] = [], masks = new Uint32Array(entryCount);
    const lengths = new Uint8Array(entryCount), boundaries = new Uint8Array(entryCount);
    let prevTerm = new Uint8Array(0), symCount = 1;
    for (let e = 0; e < entryCount; e++) {
      if (off + 3 > payload.length) throw new Error("LEXI truncated");
      const plen = payload[off], slen = payload[off + 1], meta = payload[off + 2]; off += 3;
      let catMask: number;
      if (!(meta & 0x40)) {
        if ((meta & 0x3f) >= catCount) throw new Error("Invalid LEXI category");
        catMask = (1 << (meta & 0x3f)) >>> 0;
      } else {
        if (off + 3 > payload.length) throw new Error("LEXI mask truncated");
        catMask = payload[off] | (payload[off + 1] << 8) | (payload[off + 2] << 16); off += 3;
      }
      if (plen > prevTerm.length || plen + slen > 255 || off + slen > payload.length) throw new Error("Invalid LEXI term");
      const term = new Uint8Array(plen + slen);
      if (plen) term.set(prevTerm.subarray(0, plen), 0);
      term.set(payload.subarray(off, off + slen), plen); off += slen;
      let k = plen;
      while (k < prevTerm.length && k < term.length && prevTerm[k] === term[k]) k++;
      if (k >= term.length || (k < prevTerm.length && term[k] < prevTerm[k])) throw new Error("Invalid LEXI order");
      prevTerm = term;
      let cpLen = 0;
      for (let i = 0; i < term.length; i++) {
        const b = term[i];
        if ((b & 0xc0) !== 0x80) cpLen++;
        if (!this.byteToSym[b]) this.byteToSym[b] = symCount++;
      }
      terms.push(term); masks[e] = catMask; lengths[e] = cpLen; boundaries[e] = (meta & 0x80) ? 1 : 0;
    }

    const cap = 1 + payload.length - 6 - 3 * entryCount;
    const starts = new Int32Array(cap + 1), labels = new Uint8Array(cap);
    const fail = this.fail = new Int32Array(cap), out = this.outStart = new Int32Array(cap + 1);
    const rootNext = new Int32Array(256), first = new Int32Array(cap), stop = new Int32Array(cap);
    const entries: number[] = [];
    stop[0] = entryCount;
    const rawStep = (s: number, byte: number): number => {
      while (s) { for (let k = starts[s], end = starts[s + 1]; k < end; k++) if (labels[k] === byte) return k; s = fail[s]; }
      return rootNext[byte];
    };

    let count = 1, depth = 0, nextLevel = 1;
    for (let state = 0; state < count; state++) {
      if (state === nextLevel) { nextLevel = count; depth++; }
      const suffix = fail[state];
      for (let j = out[suffix]; j < out[suffix + 1]; j++) entries.push(entries[j]);
      let i = first[state];
      if (i < stop[state] && terms[i].length === depth) entries.push(i++);
      out[state + 1] = entries.length;
      starts[state] = count;
      while (i < stop[state]) {
        const byte = terms[i][depth]; first[count] = i++;
        while (i < stop[state] && terms[i][depth] === byte) i++;
        stop[count] = i; labels[count] = byte;
        if (!state) rootNext[byte] = count; else fail[count] = rawStep(suffix, byte);
        count++;
      }
      starts[state + 1] = count;
    }
    this.numStates = count;
    this.outCatMask = Uint32Array.from(entries, i => masks[i]);
    this.outCpLen = Uint8Array.from(entries, i => lengths[i]);
    this.outFlags = Uint8Array.from(entries, i => boundaries[i]);

    let stride = 1;
    while (stride < symCount) stride <<= 1;
    let denseCount = 1;
    for (let s = 1; s < count; s++) if (starts[s + 1] - starts[s] >= 2) denseCount++;
    const dfa = this.dfa = new Int32Array(denseCount * stride);
    const rowOff = this.rowOff = new Int32Array(count).fill(-1);
    const singleSym = this.singleSym = new Uint8Array(count);
    const singleNext = this.singleNext = new Int32Array(count);
    const tag = (st: number) => out[st] < out[st + 1] ? (st | 0x80000000) : st;
    rowOff[0] = 0;
    for (let b = 0; b < 256; b++) { const sym = this.byteToSym[b]; if (sym) dfa[sym] = tag(rootNext[b]); }
    let nextRow = stride;
    for (let s = 1; s < count; s++) {
      const lo = starts[s], hi = starts[s + 1], deg = hi - lo;
      if (deg === 0) rowOff[s] = rowOff[fail[s]];
      else if (deg === 1) { singleSym[s] = this.byteToSym[labels[lo]]; singleNext[s] = tag(lo); }
      else {
        const base = nextRow; nextRow += stride; rowOff[s] = base;
        let f = fail[s];
        const chain: number[] = [];
        while (rowOff[f] < 0) { chain.push(f); f = fail[f]; }
        dfa.set(dfa.subarray(rowOff[f], rowOff[f] + stride), base);
        for (let ci = chain.length - 1; ci >= 0; ci--) { const cf = chain[ci]; dfa[base | singleSym[cf]] = singleNext[cf]; }
        for (let k = lo; k < hi; k++) dfa[base | this.byteToSym[labels[k]]] = tag(k);
      }
    }
  }

  stepRaw(state: number, byte: number): number {
    const sym = this.byteToSym[byte];
    if (!sym) return 0;
    let r = this.rowOff[state];
    while (r < 0) {
      if (this.singleSym[state] === sym) return this.singleNext[state];
      state = this.fail[state];
      r = this.rowOff[state];
    }
    return this.dfa[r | sym];
  }

  step(state: number, byte: number): number { return this.stepRaw(state, byte) & 0x7fffffff; }
}

export class TreeHead {
  readonly treeCount: number;
  readonly baseLogitQ10: number;
  readonly roots: Int32Array;
  readonly nodes: Int32Array;
  readonly remMin: Int32Array;
  readonly remMax: Int32Array;

  constructor(treeCount: number, baseLogitQ10: number, roots: Int32Array, nodes: Int32Array, treeMin: Int32Array, treeMax: Int32Array) {
    this.treeCount = treeCount; this.baseLogitQ10 = baseLogitQ10; this.roots = roots; this.nodes = nodes;
    this.remMin = new Int32Array(treeCount); this.remMax = new Int32Array(treeCount);
    for (let t = treeCount - 1, lo = 0, hi = 0; t >= 0; t--) {
      this.remMin[t] = lo; this.remMax[t] = hi; lo += treeMin[t]; hi += treeMax[t];
    }
  }

  scoreQ10(features: Uint8Array): number {
    let total = this.baseLogitQ10 | 0;
    const roots = this.roots, nodes = this.nodes;
    for (let t = 0; t < roots.length; t++) {
      let node = roots[t];
      while (true) {
        const v = nodes[node];
        if (v < 0) { total = (total + ((v << 16) >> 16)) | 0; break; }
        node = features[v >>> 24] <= ((v >>> 16) & 255) ? node + 1 : (v & 0xffff);
      }
    }
    return total;
  }

  meetsThreshold(features: Uint8Array, cutoff: number): boolean {
    let total = this.baseLogitQ10 | 0;
    const roots = this.roots, nodes = this.nodes, rMin = this.remMin, rMax = this.remMax;
    for (let t = 0; t < roots.length; t++) {
      let node = roots[t];
      while (true) {
        const v = nodes[node];
        if (v < 0) { total = (total + ((v << 16) >> 16)) | 0; break; }
        node = features[v >>> 24] <= ((v >>> 16) & 255) ? node + 1 : (v & 0xffff);
      }
      if ((t & 3) === 3) {
        if (total + rMin[t] >= cutoff) return true;
        if (total + rMax[t] < cutoff) return false;
      }
    }
    return total >= cutoff;
  }
}

export interface DecisionThresholds {
  readonly acceptLogitQ10: number; readonly acceptLogitAlphaQ10: number; readonly conflictLogitQ10: number;
  readonly floorLogitQ10: number; readonly minMarginQ10: number; readonly maxCandidates: number;
}

export interface OtpModel {
  readonly formatMajor: number; readonly formatMinor: number; readonly featureSet: number;
  readonly flags: number; readonly modelVersion: number; readonly unicodeVersion: number;
  readonly sameClauseMaxWidth: number; readonly crossClauseMaxWidth: number; readonly featureCount: number;
  readonly defaultAlphanumeric: boolean; readonly cann: CannTables; readonly automaton: ACAutomaton;
  readonly codeHead: TreeHead; readonly thresholds: DecisionThresholds;
}

let embedded: OtpModel | undefined;
export const defaultModel = (): OtpModel => (embedded ??= loadModel(decompressLzss(decodeBase64(MODEL_LZ_BASE64))));

export function loadModel(data: Uint8Array): OtpModel {
  if (data.length < 32 || data[0] !== 79 || data[1] !== 84 || data[2] !== 80 || data[3] !== 88) throw new Error("Invalid OTPX");
  const formatMajor = u16(data, 4), formatMinor = u16(data, 6), featureSet = u16(data, 8);
  const flags = u16(data, 10), modelVersion = u32(data, 12), unicodeVersion = u32(data, 16);
  const expectedCrc = u32(data, 20), sectionCount = u32(data, 24);
  if (formatMajor !== FORMAT_MAJOR || featureSet !== FEATURE_SET_V1) throw new Error("Unsupported version");
  let crc = 0xffffffff;
  for (let i = 32; i < data.length; i++) crc = CRC_TABLE[(crc ^ data[i]) & 255] ^ (crc >>> 8);
  if (((crc ^ 0xffffffff) >>> 0) !== expectedCrc) throw new Error("CRC32 mismatch");

  const dirEnd = 32 + sectionCount * 12;
  if (dirEnd > data.length) throw new Error("Section table truncated");
  const sections = new Map<string, Uint8Array>();
  for (let i = 0; i < sectionCount; i++) {
    const sOff = 32 + i * 12;
    const tag = String.fromCharCode(data[sOff], data[sOff + 1], data[sOff + 2], data[sOff + 3]);
    const off = u32(data, sOff + 4), len = u32(data, sOff + 8);
    if (off < dirEnd || off + len > data.length) throw new Error("Section out of bounds");
    if (data[sOff] >= 65 && data[sOff] <= 90 && !["CANN", "LEXI", "FEAT", "TREE", "DECI"].includes(tag)) throw new Error("Unknown critical section");
    sections.set(tag, data.subarray(off, off + len));
  }
  const sec = (name: string, min: number) => { const p = sections.get(name); if (!p || p.length < min) throw new Error("Missing " + name); return p; };

  const featBuf = sec("FEAT", 8 + 2 * FEATURE_COUNT);
  const featureCount = u16(featBuf, 0), sameClauseMaxWidth = u16(featBuf, 2), crossClauseMaxWidth = u16(featBuf, 4);
  if (featureCount !== FEATURE_COUNT) throw new Error("Unexpected featureCount");
  for (let i = 0; i < featureCount; i++) if (u16(featBuf, 8 + i * 2) !== i) throw new Error("Unexpected FEAT ordering");

  const cann = new CannTables(sec("CANN", 5));
  const automaton = new ACAutomaton(sec("LEXI", 6));

  const treeBuf = sec("TREE", 2);
  let toff = 2, codeHead: TreeHead | null = null;
  for (let h = 0, hc = u16(treeBuf, 0); h < hc; h++) {
    if (toff + 12 > treeBuf.length || i32(treeBuf, toff + 8) < 0) throw new Error("Invalid TREE head");
    const headId = u16(treeBuf, toff), treeCount = u16(treeBuf, toff + 2), baseLogit = i32(treeBuf, toff + 4);
    toff += 12;
    const roots = new Int32Array(treeCount), treeMin = new Int32Array(treeCount), treeMax = new Int32Array(treeCount);
    const nodeList: number[] = [];
    for (let t = 0; t < treeCount; t++) {
      const nodeCount = treeBuf[toff++];
      if (!nodeCount || toff + 3 * nodeCount > treeBuf.length) throw new Error("Invalid TREE length");
      const rootIdx = nodeList.length; roots[t] = rootIdx;
      let tMin = 32767, tMax = -32768;
      for (let li = 0; li < nodeCount; li++) {
        const fi = treeBuf[toff];
        if (fi === 0xff) {
          const val = i16(treeBuf, toff + 1);
          if (val < tMin) tMin = val; if (val > tMax) tMax = val;
          nodeList.push((0x80000000 | (val & 0xffff)) | 0);
        } else {
          const right = treeBuf[toff + 2];
          if (fi >= featureCount || right <= li || right >= nodeCount) throw new Error("Invalid TREE split");
          nodeList.push((fi << 24) | (treeBuf[toff + 1] << 16) | (rootIdx + right));
        }
        toff += 3;
      }
      treeMin[t] = tMin; treeMax[t] = tMax;
    }
    if (headId === 0) codeHead = new TreeHead(treeCount, baseLogit, roots, new Int32Array(nodeList), treeMin, treeMax);
  }
  if (!codeHead) throw new Error("Missing TREE head 0");

  const deciBuf = sec("DECI", 24);
  return {
    formatMajor, formatMinor, featureSet, flags, modelVersion, unicodeVersion,
    sameClauseMaxWidth, crossClauseMaxWidth, featureCount,
    defaultAlphanumeric: (flags & FLAG_DEFAULT_ALPHANUMERIC) !== 0,
    cann, automaton, codeHead,
    thresholds: {
      acceptLogitQ10: i32(deciBuf, 0), acceptLogitAlphaQ10: i32(deciBuf, 4),
      conflictLogitQ10: i32(deciBuf, 8), floorLogitQ10: i32(deciBuf, 12),
      minMarginQ10: i32(deciBuf, 16), maxCandidates: u16(deciBuf, 20),
    },
  };
}
