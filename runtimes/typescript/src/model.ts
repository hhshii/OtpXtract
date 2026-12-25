// Binary .otpx model loader, CANN lookup, CSR Aho-Corasick builder, and integer GBDT evaluator.
// Zero dependencies, synchronous, works in Browser / Workers / Node / Bun / Deno / React Native.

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
  const out = new Uint8Array(outLen);
  let inp = 4, op = 0;
  while (op < outLen) {
    const flags = data[inp++];
    for (let bit = 0; bit < 8 && op < outLen; bit++) {
      if ((flags & (1 << bit)) === 0) {
        out[op++] = data[inp++];
      } else {
        const tok = data[inp] | (data[inp + 1] << 8);
        inp += 2;
        const dist = (tok >> 4) + 1;
        const mlen = (tok & 0x0f) + 3;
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

export class CannTables {
  readonly classStarts: Int32Array;
  readonly classEnds: Int32Array;
  readonly classVals: Uint8Array;
  readonly classWidths: Uint8Array;
  readonly dropStarts: Int32Array;
  readonly dropEnds: Int32Array;
  readonly ndZeros: Int32Array;
  readonly ndScripts: Uint8Array;
  readonly foldRunStarts: Int32Array;
  readonly foldRunEnds: Int32Array;
  readonly foldRunStrides: Uint8Array;
  readonly foldRunDeltas: Int32Array;
  readonly foldSingleSrcs: Int32Array;
  readonly foldSingleDsts: Int32Array;
  readonly asciiClass = new Uint8Array(128);
  readonly asciiWidth = new Uint8Array(128);
  readonly asciiFold = new Int32Array(128);
  readonly asciiDrop = new Uint8Array(128);
  // Packed per-ASCII fast entry:
  // bits 0..7: folded cp | bits 8..15: charClass | bits 16..17: width | bit 18: isUpper | bits 20..22: kind
  // kind: 0=normal, 1=drop, 2=space, 3=newline, 4=cr, 5=digit
  readonly asciiLut = new Uint32Array(128);

  constructor(payload: Uint8Array) {
    let off = 0;
    const readUleb = (): number => {
      let v = 0, sh = 0;
      while (true) {
        const b = payload[off++];
        v |= (b & 0x7f) << sh;
        if ((b & 0x80) === 0) return v >>> 0;
        sh += 7;
      }
    };
    const readSleb = (): number => {
      const u = readUleb();
      return (u >>> 1) ^ -(u & 1);
    };

    const rangeCount = readUleb();
    this.classStarts = new Int32Array(rangeCount);
    this.classEnds = new Int32Array(rangeCount);
    this.classVals = new Uint8Array(rangeCount);
    this.classWidths = new Uint8Array(rangeCount);
    let prev = 0;
    for (let i = 0; i < rangeCount; i++) {
      const s = prev + readUleb();
      const e = s + readUleb();
      const cw = payload[off++];
      this.classStarts[i] = s;
      this.classEnds[i] = e;
      this.classVals[i] = cw >> 2;
      this.classWidths[i] = cw & 3;
      prev = e;
    }

    const dropCount = readUleb();
    this.dropStarts = new Int32Array(dropCount);
    this.dropEnds = new Int32Array(dropCount);
    prev = 0;
    for (let i = 0; i < dropCount; i++) {
      const s = prev + readUleb();
      const e = s + readUleb();
      this.dropStarts[i] = s;
      this.dropEnds[i] = e;
      prev = e;
    }

    const ndCount = readUleb();
    this.ndZeros = new Int32Array(ndCount);
    this.ndScripts = new Uint8Array(ndCount);
    prev = 0;
    for (let i = 0; i < ndCount; i++) {
      const z = prev + readUleb();
      this.ndZeros[i] = z;
      this.ndScripts[i] = payload[off++];
      prev = z;
    }

    const frCount = readUleb();
    this.foldRunStarts = new Int32Array(frCount);
    this.foldRunEnds = new Int32Array(frCount);
    this.foldRunStrides = new Uint8Array(frCount);
    this.foldRunDeltas = new Int32Array(frCount);
    prev = 0;
    for (let i = 0; i < frCount; i++) {
      const s = prev + readUleb();
      const e = s + readUleb();
      this.foldRunStarts[i] = s;
      this.foldRunEnds[i] = e;
      this.foldRunStrides[i] = payload[off++];
      this.foldRunDeltas[i] = readSleb();
      prev = s;
    }

    const fsCount = readUleb();
    this.foldSingleSrcs = new Int32Array(fsCount);
    this.foldSingleDsts = new Int32Array(fsCount);
    prev = 0;
    for (let i = 0; i < fsCount; i++) {
      const src = prev + readUleb();
      const dst = src + readSleb();
      this.foldSingleSrcs[i] = src;
      this.foldSingleDsts[i] = dst;
      prev = src;
    }

    this.asciiWidth.fill(1);
    for (let cp = 0; cp < 128; cp++) {
      this.asciiFold[cp] = cp >= 65 && cp <= 90 ? cp + 32 : cp;
    }
    for (let i = 0; i < dropCount; i++) {
      const s = this.dropStarts[i];
      if (s >= 128) break;
      const e = Math.min(this.dropEnds[i], 127);
      for (let cp = s; cp <= e; cp++) this.asciiDrop[cp] = 1;
    }
    for (let i = 0; i < fsCount; i++) {
      const s = this.foldSingleSrcs[i];
      if (s < 128) this.asciiFold[s] = this.foldSingleDsts[i];
    }
    for (let i = 0; i < rangeCount; i++) {
      const s = this.classStarts[i];
      if (s >= 128) break;
      const e = Math.min(this.classEnds[i], 127);
      const cc = this.classVals[i];
      const w = this.classWidths[i];
      for (let cp = s; cp <= e; cp++) {
        this.asciiClass[cp] = cc;
        this.asciiWidth[cp] = w;
      }
    }
    for (let cp = 0; cp < 128; cp++) {
      let kind = 0, f = this.asciiFold[cp], cc = this.asciiClass[f], w = this.asciiWidth[f];
      const up = cp >= 65 && cp <= 90 ? 1 : 0;
      if (cp === 0x0d) { kind = 4; f = 0x0a; cc = CC_NEWLINE; w = 1; }
      else if (this.asciiDrop[cp]) { kind = 1; }
      else if (cp === 0x20 || cp === 0x09 || cc === CC_SPACE) { kind = 2; f = 0x20; cc = CC_SPACE; w = 1; }
      else if (cp === 0x0a) { kind = 3; f = 0x0a; cc = CC_NEWLINE; w = 1; }
      else if (cp >= 48 && cp <= 57) { kind = 5; f = cp; cc = CC_DIGIT; w = 1; }
      this.asciiLut[cp] = (f & 0xff) | ((cc & 0xff) << 8) | ((w & 3) << 16) | (up << 18) | (kind << 20);
    }
  }

  isDrop(cp: number): boolean {
    if (cp < 128) return this.asciiDrop[cp] !== 0;
    const starts = this.dropStarts;
    let lo = 0, hi = starts.length - 1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (cp < starts[mid]) hi = mid - 1;
      else if (cp > this.dropEnds[mid]) lo = mid + 1;
      else return true;
    }
    return false;
  }

  // Returns (digit << 8) | scriptId, or -1 if non-digit
  ndDigitPacked(cp: number): number {
    if (cp >= 48 && cp <= 57) return ((cp - 48) << 8) | 1;
    if (cp < 0x0660) return -1;
    if (cp >= 0xff10 && cp <= 0xff19) return ((cp - 0xff10) << 8) | 2;
    const zeros = this.ndZeros;
    let lo = 0, hi = zeros.length - 1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      const z = zeros[mid];
      if (cp < z) hi = mid - 1;
      else if (cp > z + 9) lo = mid + 1;
      else return ((cp - z) << 8) | this.ndScripts[mid];
    }
    return -1;
  }

  foldCp(cp: number): number {
    if (cp < 128) return this.asciiFold[cp];
    const srcs = this.foldSingleSrcs;
    let lo = 0, hi = srcs.length - 1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      const s = srcs[mid];
      if (cp < s) hi = mid - 1;
      else if (cp > s) lo = mid + 1;
      else return this.foldSingleDsts[mid];
    }
    const rstarts = this.foldRunStarts;
    lo = 0; hi = rstarts.length - 1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (cp < rstarts[mid]) hi = mid - 1;
      else if (cp > this.foldRunEnds[mid]) lo = mid + 1;
      else {
        const stride = this.foldRunStrides[mid];
        if ((cp - rstarts[mid]) % stride === 0) return cp + this.foldRunDeltas[mid];
        return cp;
      }
    }
    return cp;
  }

  // Returns (charClass << 8) | width
  classifyPacked(cp: number): number {
    if (cp < 128) return (this.asciiClass[cp] << 8) | this.asciiWidth[cp];
    const starts = this.classStarts;
    let lo = 0, hi = starts.length - 1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (cp < starts[mid]) hi = mid - 1;
      else if (cp > this.classEnds[mid]) lo = mid + 1;
      else return (this.classVals[mid] << 8) | this.classWidths[mid];
    }
    return (CC_OTHER << 8) | 1;
  }
}

export class ACAutomaton {
  readonly numStates: number;
  readonly rootNext = new Int32Array(256);
  readonly denseMap: Int32Array;
  readonly denseTables: Int32Array[] = [];
  readonly denseBase: number[] = [];
  readonly denseLen: number[] = [];
  readonly edgeStart: Int32Array;
  readonly edgeByte: Uint8Array;
  readonly edgeNext: Int32Array;
  readonly fail: Int32Array;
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

    // LCRS trie construction in O(total bytes) using globally UTF-8 sorted entries
    const firstChild: number[] = [-1];
    const lastChild: number[] = [-1];
    const nextSib: number[] = [-1];
    const nodeByte: number[] = [0];
    const nodeOuts: Array<Array<[number, number, number]>> = [[]];

    let prevTerm = new Uint8Array(0);
    for (let e = 0; e < entryCount; e++) {
      const plen = payload[off];
      const slen = payload[off + 1];
      const meta = payload[off + 2];
      off += 3;
      const flags = (meta & 0x80) !== 0 ? 1 : 0;
      let catMask: number;
      if ((meta & 0x40) === 0) {
        catMask = (1 << (meta & 0x3f)) >>> 0;
      } else {
        catMask = u24(payload, off);
        off += 3;
      }
      const term = new Uint8Array(plen + slen);
      if (plen > 0) term.set(prevTerm.subarray(0, plen), 0);
      term.set(payload.subarray(off, off + slen), plen);
      off += slen;
      prevTerm = term;
      let cpLen = 0;
      for (let i = 0; i < term.length; i++) if ((term[i] & 0xc0) !== 0x80) cpLen++;

      let state = 0;
      for (let i = 0; i < term.length; i++) {
        const b = term[i];
        const lc = lastChild[state];
        if (lc >= 0 && nodeByte[lc] === b) {
          state = lc;
        } else {
          const nxt = firstChild.length;
          firstChild.push(-1);
          lastChild.push(-1);
          nextSib.push(-1);
          nodeByte.push(b);
          nodeOuts.push([]);
          if (lc >= 0) nextSib[lc] = nxt;
          else firstChild[state] = nxt;
          lastChild[state] = nxt;
          state = nxt;
        }
      }
      nodeOuts[state].push([catMask, cpLen, flags]);
    }

    const numStates = firstChild.length;
    this.numStates = numStates;
    this.edgeStart = new Int32Array(numStates + 1);
    const ebTmp: number[] = [];
    const enTmp: number[] = [];
    for (let s = 0; s < numStates; s++) {
      this.edgeStart[s] = ebTmp.length;
      let c = firstChild[s];
      while (c >= 0) {
        ebTmp.push(nodeByte[c]);
        enTmp.push(c);
        c = nextSib[c];
      }
    }
    this.edgeStart[numStates] = ebTmp.length;
    this.edgeByte = new Uint8Array(ebTmp);
    this.edgeNext = new Int32Array(enTmp);

    for (let k = this.edgeStart[0]; k < this.edgeStart[1]; k++) {
      this.rootNext[this.edgeByte[k]] = this.edgeNext[k];
    }

    this.denseMap = new Int32Array(numStates).fill(-1);
    for (let k = this.edgeStart[0]; k < this.edgeStart[1]; k++) {
      const child = this.edgeNext[k];
      const lo = this.edgeStart[child];
      const hi = this.edgeStart[child + 1];
      if (hi - lo >= 16) {
        const minB = this.edgeByte[lo];
        const maxB = this.edgeByte[hi - 1];
        if (minB >= 0x80 && maxB <= 0xbf) {
          const tbl = new Int32Array(64);
          for (let j = lo; j < hi; j++) tbl[this.edgeByte[j] - 0x80] = this.edgeNext[j];
          this.denseMap[child] = this.denseTables.length;
          this.denseTables.push(tbl);
          this.denseBase.push(0x80);
          this.denseLen.push(64);
        } else {
          const tbl = new Int32Array(256);
          for (let j = lo; j < hi; j++) tbl[this.edgeByte[j]] = this.edgeNext[j];
          this.denseMap[child] = this.denseTables.length;
          this.denseTables.push(tbl);
          this.denseBase.push(0);
          this.denseLen.push(256);
        }
      }
    }

    // BFS failure links & suffix outputs
    this.fail = new Int32Array(numStates);
    const queue = new Int32Array(numStates);
    let qHead = 0, qTail = 0;
    for (let k = this.edgeStart[0]; k < this.edgeStart[1]; k++) {
      const v = this.edgeNext[k];
      this.fail[v] = 0;
      queue[qTail++] = v;
    }

    const findEdge = (st: number, b: number): number => {
      if (st === 0) return this.rootNext[b];
      let lo = this.edgeStart[st];
      let hi = this.edgeStart[st + 1] - 1;
      while (lo <= hi) {
        const mid = (lo + hi) >> 1;
        const mb = this.edgeByte[mid];
        if (mb === b) return this.edgeNext[mid];
        if (mb < b) lo = mid + 1;
        else hi = mid - 1;
      }
      return 0;
    };

    while (qHead < qTail) {
      const u = queue[qHead++];
      const lo = this.edgeStart[u];
      const hi = this.edgeStart[u + 1];
      for (let k = lo; k < hi; k++) {
        const b = this.edgeByte[k];
        const v = this.edgeNext[k];
        let f = this.fail[u];
        while (f !== 0 && findEdge(f, b) === 0) f = this.fail[f];
        const fv = findEdge(f, b);
        this.fail[v] = fv;
        if (nodeOuts[fv].length > 0) {
          const dst = nodeOuts[v];
          for (const item of nodeOuts[fv]) {
            let dup = false;
            for (const ex of dst) {
              if (ex[0] === item[0] && ex[1] === item[1] && ex[2] === item[2]) { dup = true; break; }
            }
            if (!dup) dst.push(item);
          }
        }
        queue[qTail++] = v;
      }
    }

    this.outStart = new Int32Array(numStates + 1);
    const cmTmp: number[] = [];
    const clTmp: number[] = [];
    const flTmp: number[] = [];
    for (let s = 0; s < numStates; s++) {
      this.outStart[s] = cmTmp.length;
      const arr = nodeOuts[s];
      arr.sort((a, b) => (a[1] - b[1]) || (a[2] - b[2]) || (a[0] - b[0]));
      for (const [cm, cl, fl] of arr) {
        cmTmp.push(cm);
        clTmp.push(cl);
        flTmp.push(fl);
      }
    }
    this.outStart[numStates] = cmTmp.length;
    this.outCatMask = new Uint32Array(cmTmp);
    this.outCpLen = new Uint8Array(clTmp);
    this.outFlags = new Uint8Array(flTmp);
  }

  step(state: number, b: number): number {
    while (true) {
      if (state === 0) return this.rootNext[b];
      const dIdx = this.denseMap[state];
      if (dIdx >= 0) {
        const rel = b - this.denseBase[dIdx];
        if (rel >= 0 && rel < this.denseLen[dIdx]) {
          const nxt = this.denseTables[dIdx][rel];
          if (nxt !== 0) return nxt;
        } else {
          const lo = this.edgeStart[state];
          const hi = this.edgeStart[state + 1];
          for (let k = lo; k < hi; k++) {
            if (this.edgeByte[k] === b) return this.edgeNext[k];
          }
        }
        state = this.fail[state];
        continue;
      }
      const lo = this.edgeStart[state];
      const hi = this.edgeStart[state + 1];
      if (hi - lo <= 8) {
        for (let k = lo; k < hi; k++) {
          if (this.edgeByte[k] === b) return this.edgeNext[k];
        }
      } else {
        let l = lo, r = hi - 1;
        while (l <= r) {
          const mid = (l + r) >> 1;
          const mb = this.edgeByte[mid];
          if (mb === b) return this.edgeNext[mid];
          if (mb < b) l = mid + 1;
          else r = mid - 1;
        }
      }
      state = this.fail[state];
    }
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

  const featBuf = sections.get("FEAT")!;
  const featureCount = u16(featBuf, 0);
  const sameClauseMaxWidth = u16(featBuf, 2);
  const crossClauseMaxWidth = u16(featBuf, 4);
  if (featureCount !== FEATURE_COUNT) throw new Error(`Unexpected featureCount ${featureCount}`);

  const cann = new CannTables(sections.get("CANN")!);
  const automaton = new ACAutomaton(sections.get("LEXI")!);

  const treeBuf = sections.get("TREE")!;
  let toff = 0;
  const headCount = u16(treeBuf, toff); toff += 2;
  let codeHead: TreeHead | null = null;
  for (let h = 0; h < headCount; h++) {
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
      treeOffsets.push(featIdx.length);
      for (let li = 0; li < nodeCount; li++) {
        const fi = treeBuf[toff];
        if (fi === 0xff) {
          featIdx.push(0xff);
          threshold.push(0);
          rightOrLeaf.push(i16(treeBuf, toff + 1));
        } else {
          featIdx.push(fi);
          threshold.push(treeBuf[toff + 1]);
          rightOrLeaf.push(treeBuf[toff + 2]);
        }
        toff += 3;
      }
    }
    if (headId === 0) {
      codeHead = new TreeHead(treeCount, baseLogit, treeOffsets, featIdx, threshold, rightOrLeaf);
    }
  }
  if (!codeHead) throw new Error("Missing TREE head 0");

  const deciBuf = sections.get("DECI")!;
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
