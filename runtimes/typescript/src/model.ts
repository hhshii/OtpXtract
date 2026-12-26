// Binary .otpx model loader, CANN lookup, CSR Aho-Corasick builder, and integer GBDT evaluator.
// Zero dependencies, synchronous, works in Browser / Workers / Node / Bun / Deno / React Native.

import { MODEL_LZ_BASE64 } from "./model.gen.js";

export const FORMAT_MAJOR = 1;
export const FEATURE_SET_V1 = 1;
export const FEATURE_COUNT = 48;
export const FLAG_DEFAULT_ALPHANUMERIC = 1 << 0;

export const CC_OTHER = 0;
export const CC_SPACE = 1;
export const CC_NEWLINE = 2;
export const CC_DIGIT = 3;
export const CC_ASCII_LETTER = 4;
export const CC_OTHER_LETTER = 5;
export const CC_LETTER_CONT = 6;
export const CC_CURRENCY = 7;
export const CC_CLAUSE_HARD = 8;
export const CC_COLON = 9;
export const CC_OPEN_BRACKET = 10;
export const CC_CLOSE_BRACKET = 11;
export const CC_PUNCT_JOIN = 12;

export const CAT_STRONG_LABEL = 0;
export const CAT_SHORT_LABEL = 1;
export const CAT_WEAK_LABEL = 2;
export const CAT_AUTH_PURPOSE = 3;
export const CAT_INPUT_ACTION = 4;
export const CAT_EXPIRY = 5;
export const CAT_SECRECY = 6;
export const CAT_REF_BEFORE = 7;
export const CAT_REF_AFTER = 8;
export const CAT_OTHER_PURPOSE = 9;
export const CAT_DESTINATION = 10;
export const CAT_PASSIVE_STATUS = 11;
export const CAT_DISTRACTION = 12;
export const CAT_UNIT_TIME = 13;
export const CAT_COPULA = 14;
export const CAT_ALTERNATIVE = 15;
export const CAT_LIST_INTRO = 16;
export const CAT_CHANGE_CONTACT = 17;
export const CAT_APPROVAL = 18;

// Self-contained synchronous base64 decoder (no atob / Buffer dependency)
const B64_LUT = new Int8Array(128).fill(-1);
{
  const alpha = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  for (let i = 0; i < alpha.length; i++) B64_LUT[alpha.charCodeAt(i)] = i;
}

export function decodeBase64(b64: string): Uint8Array {
  let cleanLen = 0;
  let pad = 0;
  for (let i = 0; i < b64.length; i++) {
    const c = b64.charCodeAt(i);
    if (c === 61) pad++;
    else if (c < 128 && B64_LUT[c] >= 0) cleanLen++;
  }
  const outLen = ((cleanLen + pad) >> 2) * 3 - pad;
  const out = new Uint8Array(outLen);
  let oi = 0;
  let acc = 0;
  let bits = 0;
  for (let i = 0; i < b64.length; i++) {
    const c = b64.charCodeAt(i);
    if (c === 61) break;
    if (c >= 128) continue;
    const v = B64_LUT[c];
    if (v < 0) continue;
    acc = (acc << 6) | v;
    bits += 6;
    if (bits >= 8) {
      bits -= 8;
      if (oi < outLen) out[oi++] = (acc >> bits) & 0xff;
    }
  }
  return out;
}

export function decompressLzss(data: Uint8Array): Uint8Array {
  if (data.length < 4) throw new Error("LZSS truncated");
  const outLen = u32(data, 0);
  if (outLen > 9 * (data.length - 4)) throw new Error("Invalid LZSS length");
  const out = new Uint8Array(outLen);
  let inp = 4, op = 0;
  while (op < outLen) {
    if (inp >= data.length) throw new Error("LZSS truncated");
    const flags = data[inp++];
    for (let bit = 0; bit < 8 && op < outLen; bit++) {
      if ((flags & (1 << bit)) === 0) {
        if (inp >= data.length) throw new Error("LZSS truncated");
        out[op++] = data[inp++];
      } else {
        if (inp + 2 > data.length) throw new Error("LZSS truncated");
        const tok = data[inp] | (data[inp + 1] << 8);
        inp += 2;
        const dist = (tok >> 4) + 1;
        const mlen = (tok & 0x0f) + 3;
        if (dist > op || op + mlen > outLen) throw new Error("Invalid LZSS match");
        const src = op - dist;
        for (let k = 0; k < mlen; k++) out[op + k] = out[src + k];
        op += mlen;
      }
    }
  }
  return out;
}

// IEEE CRC-32
const CRC_TABLE = new Uint32Array(256);
for (let i = 0; i < 256; i++) {
  let c = i;
  for (let k = 0; k < 8; k++) c = (c & 1) !== 0 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
  CRC_TABLE[i] = c >>> 0;
}

function crc32(bytes: Uint8Array, start: number): number {
  let c = 0xffffffff;
  for (let i = start; i < bytes.length; i++) {
    c = CRC_TABLE[(c ^ bytes[i]) & 0xff] ^ (c >>> 8);
  }
  return (c ^ 0xffffffff) >>> 0;
}

function u16(b: Uint8Array, o: number): number {
  return b[o] | (b[o + 1] << 8);
}

function i16(b: Uint8Array, o: number): number {
  const v = b[o] | (b[o + 1] << 8);
  return v >= 0x8000 ? v - 0x10000 : v;
}

function u24(b: Uint8Array, o: number): number {
  return b[o] | (b[o + 1] << 8) | (b[o + 2] << 16);
}

function u32(b: Uint8Array, o: number): number {
  return (b[o] | (b[o + 1] << 8) | (b[o + 2] << 16) | (b[o + 3] << 24)) >>> 0;
}

function i32(b: Uint8Array, o: number): number {
  return b[o] | (b[o + 1] << 8) | (b[o + 2] << 16) | (b[o + 3] << 24);
}

// The low byte keeps the original CANN class and width. Higher bits
// describe a replacement scalar (destination + 1), digit or drop.
export const DROP = 1 << 30;
export const DIGIT = 1 << 29;

export class CannTables {
  private readonly pages: Int32Array[];

  constructor(payload: Uint8Array) {
    let off = 0;
    const readUleb = (): number => {
      let v = 0, sh = 0;
      while (true) {
        if (off >= payload.length || sh > 21) throw new Error("Invalid CANN integer");
        const b = payload[off++];
        v |= (b & 0x7f) << sh;
        if ((b & 0x80) === 0) return v >>> 0;
        sh += 7;
      }
    };
    const readCount = (): number => {
      const count = readUleb();
      if (count * 2 > payload.length - off) throw new Error("Invalid CANN count");
      return count;
    };
    const readSleb = (): number => {
      const u = readUleb();
      return (u >>> 1) ^ -(u & 1);
    };

    const readByte = () => {
      if (off >= payload.length) throw new Error("CANN truncated");
      return payload[off++];
    };
    // Uniform pages, including the CJK blocks, share storage until modified.
    const uniform: Int32Array[] = [];
    const shared = (cw: number) => uniform[cw] ??= new Int32Array(256).fill(cw);
    const pages = this.pages = new Array<Int32Array>(0x1100).fill(shared(1));
    const writable = (page: number) => {
      const row = pages[page];
      if (row === uniform[row[0]]) pages[page] = row.slice();
      return pages[page];
    };
    const set = (cp: number, action: number) => {
      const row = writable(cp >>> 8);
      const i = cp & 255;
      if (!(row[i] & DIGIT)) row[i] = action | (row[i] & (DROP | 255));
    };
    const fold = (cp: number, dst: number) => set(cp, (dst + 1) << 8);
    const digits = (zero: number, script: number) => {
      for (let i = 0; i < 10; i++) set(zero + i, DIGIT | (script << 16) | ((48 + i) << 8));
    };

    let prev = 0;
    for (let i = 0, n = readCount(); i < n; i++) {
      const start = prev + readUleb(), end = start + readUleb(), cw = readByte();
      if (end > 0x10ffff || (i && start <= prev)) throw new Error("Invalid CANN class");
      for (let page = start >>> 8; page <= (end >>> 8); page++) {
        const lo = Math.max(0, start - page * 256), hi = Math.min(256, end + 1 - page * 256);
        if (!lo && hi === 256) pages[page] = shared(cw);
        else writable(page).fill(cw, lo, hi);
      }
      prev = end;
    }

    prev = 0;
    for (let i = 0, n = readCount(); i < n; i++) {
      const start = prev + readUleb(), end = start + readUleb();
      if (end > 0x10ffff || (i && start <= prev)) throw new Error("Invalid CANN drop");
      for (let cp = start; cp <= end; cp++) set(cp, DROP);
      prev = end;
    }
    digits(48, 1);
    digits(0xff10, 2);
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
      const start = prev + readUleb(), end = start + readUleb();
      const stride = readByte(), delta = readSleb();
      if (!stride || end > 0x10ffff || (i && start <= prev) || start + delta < 0 || end + delta > 0x10ffff) {
        throw new Error("Invalid CANN fold run");
      }
      for (let cp = start; cp <= end; cp += stride) if (cp >= 128) fold(cp, cp + delta);
      prev = start;
    }
    prev = 0;
    for (let i = 0, n = readCount(); i < n; i++) {
      const src = prev + readUleb(), dst = src + readSleb();
      if (src > 0x10ffff || (i && src <= prev) || dst < 0 || dst > 0x10ffff || (src < 128 && dst >= 128)) {
        throw new Error("Invalid CANN fold");
      }
      fold(src, dst);
      prev = src;
    }
  }

  entry(cp: number): number {
    return this.pages[cp >>> 8][cp & 255];
  }
}

export class ACAutomaton {
  readonly numStates: number;
  readonly rootNext = new Int32Array(256);
  private readonly labels: Uint8Array;
  private readonly starts: Int32Array;
  private readonly fail: Int32Array;
  private readonly firstRows: Int32Array[] = [this.rootNext];
  readonly outStart: Int32Array;
  readonly outCatMask: Uint32Array;
  readonly outCpLen: Uint8Array;
  readonly outFlags: Uint8Array;

  constructor(payload: Uint8Array) {
    let off = 0;
    const catCount = u16(payload, off);
    const entryCount = u32(payload, off + 2);
    off += 6;
    if (catCount > 32) throw new Error("LEXI category count > 32");

    if (entryCount > (payload.length - off) / 3) throw new Error("Invalid LEXI count");
    const terms: Uint8Array[] = [];
    const masks = new Uint32Array(entryCount);
    const lengths = new Uint8Array(entryCount);
    const boundaries = new Uint8Array(entryCount);
    let prevTerm = new Uint8Array(0);
    for (let e = 0; e < entryCount; e++) {
      if (off + 3 > payload.length) throw new Error("LEXI truncated");
      const plen = payload[off];
      const slen = payload[off + 1];
      const meta = payload[off + 2];
      off += 3;
      const flags = (meta & 0x80) !== 0 ? 1 : 0;
      let catMask: number;
      if ((meta & 0x40) === 0) {
        if ((meta & 0x3f) >= catCount) throw new Error("Invalid LEXI category");
        catMask = (1 << (meta & 0x3f)) >>> 0;
      } else {
        catMask = u24(payload, off);
        off += 3;
      }
      if (plen > prevTerm.length || plen + slen > 255 || off + slen > payload.length) throw new Error("Invalid LEXI term");
      const term = new Uint8Array(plen + slen);
      if (plen > 0) term.set(prevTerm.subarray(0, plen), 0);
      term.set(payload.subarray(off, off + slen), plen);
      off += slen;
      let k = plen;
      while (k < prevTerm.length && k < term.length && prevTerm[k] === term[k]) k++;
      if (k >= term.length || (k < prevTerm.length && term[k] < prevTerm[k])) throw new Error("Invalid LEXI order");
      prevTerm = term;
      let cpLen = 0;
      for (let i = 0; i < term.length; i++) if ((term[i] & 0xc0) !== 0x80) cpLen++;
      terms.push(term);
      masks[e] = catMask;
      lengths[e] = cpLen;
      boundaries[e] = flags;
    }

    // Every new state consumes at least one suffix byte. Sorted terms sharing
    // the same prefix form a range, so a BFS assigns consecutive child IDs.
    const capacity = 1 + payload.length - 6 - 3 * entryCount;
    const starts = this.starts = new Int32Array(capacity + 1);
    const labels = this.labels = new Uint8Array(capacity);
    const fail = this.fail = new Int32Array(capacity);
    const out = this.outStart = new Int32Array(capacity + 1);
    const first = new Int32Array(capacity), stop = new Int32Array(capacity);
    const entries: number[] = [];
    stop[0] = entryCount;
    let count = 1, depth = 0, nextLevel = 1;
    for (let state = 0; state < count; state++) {
      if (state === nextLevel) {
        nextLevel = count;
        depth++;
      }
      const suffix = fail[state];
      // Proper suffixes are shorter and already in output order.
      for (let j = out[suffix]; j < out[suffix + 1]; j++) entries.push(entries[j]);
      let i = first[state];
      if (i < stop[state] && terms[i].length === depth) entries.push(i++);
      out[state + 1] = entries.length;

      starts[state] = count;
      while (i < stop[state]) {
        const byte = terms[i][depth];
        first[count] = i++;
        while (i < stop[state] && terms[i][depth] === byte) i++;
        stop[count] = i;
        labels[count] = byte;
        if (state === 0) this.rootNext[byte] = count;
        else fail[count] = this.step(suffix, byte);
        count++;
      }
      starts[state + 1] = count;
      if (depth === 1) {
        // Every miss at depth one falls back directly to the root.
        const continuation = count > starts[state] && labels[starts[state]] >= 0x80 && labels[count - 1] <= 0xbf;
        const base = continuation ? 0x80 : 0;
        const row = continuation ? this.rootNext.slice(0x80, 0xc0) : this.rootNext.slice();
        for (let k = starts[state]; k < count; k++) row[labels[k] - base] = k;
        this.firstRows.push(row);
      }
    }
    this.numStates = count;
    this.outCatMask = Uint32Array.from(entries, i => masks[i]);
    this.outCpLen = Uint8Array.from(entries, i => lengths[i]);
    this.outFlags = Uint8Array.from(entries, i => boundaries[i]);
  }

  step(state: number, byte: number): number {
    while (state >= this.firstRows.length) {
      const end = this.starts[state + 1];
      for (let k = this.starts[state]; k < end; k++) {
        if (this.labels[k] === byte) return k;
      }
      state = this.fail[state];
    }
    const row = this.firstRows[state];
    return row.length === 256 ? row[byte] : row[byte - 0x80] ?? this.rootNext[byte];
  }
}

export class TreeHead {
  readonly treeCount: number;
  readonly baseLogitQ10: number;
  readonly treeOffsets: Int32Array;
  readonly featIdx: Uint8Array;
  readonly threshold: Uint8Array;
  readonly rightOrLeaf: Int32Array;

  constructor(
    treeCount: number,
    baseLogitQ10: number,
    treeOffsets: number[],
    featIdx: number[],
    threshold: number[],
    rightOrLeaf: number[],
  ) {
    this.treeCount = treeCount;
    this.baseLogitQ10 = baseLogitQ10;
    this.treeOffsets = new Int32Array(treeOffsets);
    this.featIdx = new Uint8Array(featIdx);
    this.threshold = new Uint8Array(threshold);
    this.rightOrLeaf = new Int32Array(rightOrLeaf);
  }

  scoreQ10(features: Uint8Array): number {
    let total = this.baseLogitQ10 | 0;
    const offsets = this.treeOffsets;
    const fIdx = this.featIdx;
    const thr = this.threshold;
    const rol = this.rightOrLeaf;
    for (let t = 0; t < offsets.length; t++) {
      const root = offsets[t];
      let node = root;
      while (true) {
        const fi = fIdx[node];
        if (fi === 0xff) {
          total = (total + rol[node]) | 0;
          break;
        }
        node = features[fi] <= thr[node] ? node + 1 : root + rol[node];
      }
    }
    return total;
  }
}

export interface DecisionThresholds {
  readonly acceptLogitQ10: number;
  readonly acceptLogitAlphaQ10: number;
  readonly conflictLogitQ10: number;
  readonly floorLogitQ10: number;
  readonly minMarginQ10: number;
  readonly maxCandidates: number;
}

export interface OtpModel {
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
  readonly cann: CannTables;
  readonly automaton: ACAutomaton;
  readonly codeHead: TreeHead;
  readonly thresholds: DecisionThresholds;
}

// Both entry points can reuse the embedded tables. Explicit bytes always
// go through validation and get their own model.
let embedded: OtpModel | undefined;
export function defaultModel(): OtpModel {
  return embedded ??= loadModel(decompressLzss(decodeBase64(MODEL_LZ_BASE64)));
}

export function loadModel(data: Uint8Array): OtpModel {
  if (data.length < 32) throw new Error("Model too short");
  if (data[0] !== 0x4f || data[1] !== 0x54 || data[2] !== 0x50 || data[3] !== 0x58) {
    throw new Error("Invalid OTPX magic");
  }
  const formatMajor = u16(data, 4);
  const formatMinor = u16(data, 6);
  const featureSet = u16(data, 8);
  const flags = u16(data, 10);
  const modelVersion = u32(data, 12);
  const unicodeVersion = u32(data, 16);
  const expectedCrc = u32(data, 20);
  const sectionCount = u32(data, 24);
  if (formatMajor !== FORMAT_MAJOR) throw new Error(`Unsupported formatMajor ${formatMajor}`);
  if (featureSet !== FEATURE_SET_V1) throw new Error(`Unsupported featureSet ${featureSet}`);
  if (crc32(data, 32) !== expectedCrc) throw new Error("CRC32 mismatch");

  const dirEnd = 32 + sectionCount * 12;
  if (dirEnd > data.length) throw new Error("Section table truncated");
  const sections = new Map<string, Uint8Array>();
  for (let i = 0; i < sectionCount; i++) {
    const sOff = 32 + i * 12;
    const tag = String.fromCharCode(data[sOff], data[sOff + 1], data[sOff + 2], data[sOff + 3]);
    const off = u32(data, sOff + 4);
    const len = u32(data, sOff + 8);
    if (off < dirEnd || off + len > data.length) throw new Error(`Section ${tag} out of bounds`);
    const c0 = data[sOff];
    if (c0 >= 65 && c0 <= 90 && !["CANN", "LEXI", "FEAT", "TREE", "DECI"].includes(tag)) {
      throw new Error(`Unknown critical section ${tag}`);
    }
    sections.set(tag, data.subarray(off, off + len));
  }

  function section(name: string, minimum: number): Uint8Array {
    const payload = sections.get(name);
    if (!payload || payload.length < minimum) throw new Error("Missing or truncated " + name);
    return payload;
  }

  const featBuf = section("FEAT", 8 + 2 * FEATURE_COUNT);
  const featureCount = u16(featBuf, 0);
  const sameClauseMaxWidth = u16(featBuf, 2);
  const crossClauseMaxWidth = u16(featBuf, 4);
  if (featureCount !== FEATURE_COUNT) throw new Error(`Unexpected featureCount ${featureCount}`);

  for (let i = 0; i < featureCount; i++) {
    if (u16(featBuf, 8 + i * 2) !== i) throw new Error("Unexpected FEAT ordering");
  }
  const cann = new CannTables(section("CANN", 5));
  const automaton = new ACAutomaton(section("LEXI", 6));

  const treeBuf = section("TREE", 2);
  let toff = 0;
  const headCount = u16(treeBuf, toff); toff += 2;
  let codeHead: TreeHead | null = null;
  for (let h = 0; h < headCount; h++) {
    if (toff + 12 > treeBuf.length || i32(treeBuf, toff + 8) < 0) throw new Error("Invalid TREE head");
    const headId = u16(treeBuf, toff);
    const treeCount = u16(treeBuf, toff + 2);
    const baseLogit = i32(treeBuf, toff + 4);
    toff += 12;
    const treeOffsets: number[] = [];
    const featIdx: number[] = [];
    const threshold: number[] = [];
    const rightOrLeaf: number[] = [];
    for (let t = 0; t < treeCount; t++) {
      const nodeCount = treeBuf[toff++];
      if (!nodeCount || toff + 3 * nodeCount > treeBuf.length) throw new Error("Invalid TREE length");
      treeOffsets.push(featIdx.length);
      for (let li = 0; li < nodeCount; li++) {
        const fi = treeBuf[toff];
        if (fi === 0xff) {
          featIdx.push(0xff);
          threshold.push(0);
          rightOrLeaf.push(i16(treeBuf, toff + 1));
        } else {
          const right = treeBuf[toff + 2];
          if (fi >= featureCount || right <= li || right >= nodeCount) throw new Error("Invalid TREE split");
          featIdx.push(fi);
          threshold.push(treeBuf[toff + 1]);
          rightOrLeaf.push(right);
        }
        toff += 3;
      }
    }
    if (headId === 0) {
      codeHead = new TreeHead(treeCount, baseLogit, treeOffsets, featIdx, threshold, rightOrLeaf);
    }
  }
  if (!codeHead) throw new Error("Missing TREE head 0");

  const deciBuf = section("DECI", 24);
  const thresholds: DecisionThresholds = {
    acceptLogitQ10: i32(deciBuf, 0),
    acceptLogitAlphaQ10: i32(deciBuf, 4),
    conflictLogitQ10: i32(deciBuf, 8),
    floorLogitQ10: i32(deciBuf, 12),
    minMarginQ10: i32(deciBuf, 16),
    maxCandidates: u16(deciBuf, 20),
  };

  return {
    formatMajor,
    formatMinor,
    featureSet,
    flags,
    modelVersion,
    unicodeVersion,
    sameClauseMaxWidth,
    crossClauseMaxWidth,
    featureCount,
    defaultAlphanumeric: (flags & FLAG_DEFAULT_ALPHANUMERIC) !== 0,
    cann,
    automaton,
    codeHead,
    thresholds,
  };
}
