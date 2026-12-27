// Zero-regex scanners: flat-buffer O(1) DFA Aho-Corasick, WebOTP, and digit-anchored candidates.

import { CanonDoc, STYLE_IN_LINK, utf16End } from "./canon.js";
import { ACAutomaton, CAT_UNIT_TIME, CC_ASCII_LETTER, CC_DIGIT, CC_LETTER_CONT } from "./model.js";

export interface HitBuffer {
  cat: Uint8Array; start: Int32Array; end: Int32Array; len: number; mask: number;
}
export const allocateHitBuffer = (cap = 64): HitBuffer => ({
  cat: new Uint8Array(cap), start: new Int32Array(cap), end: new Int32Array(cap), len: 0, mask: 0,
});

export interface WebOtpMatch { readonly code: string; readonly domain: string; readonly startCp: number; readonly endCp: number; }
export interface Candidate {
  readonly code: string; readonly rawCode: string; readonly startCp: number; readonly endCp: number;
  readonly srcStart: number; readonly srcEnd: number; readonly u16Start: number; readonly u16End: number;
  readonly isGrouped: boolean; readonly isAlphanumeric: boolean; readonly brandPrefix: string | null;
  readonly alphaRandomness: number; readonly isAlphaNoise: boolean;
}

const isWordChar = (cc: number) => cc >= CC_ASCII_LETTER && cc <= CC_LETTER_CONT;

function stepNonAsciiRaw(automaton: ACAutomaton, state: number, cp: number): number {
  if (cp < 0x800) return automaton.stepRaw(automaton.step(state, 0xc0 | (cp >> 6)), 0x80 | (cp & 0x3f));
  if (cp < 0x10000) return automaton.stepRaw(automaton.step(automaton.step(state, 0xe0 | (cp >> 12)), 0x80 | ((cp >> 6) & 0x3f)), 0x80 | (cp & 0x3f));
  return automaton.stepRaw(automaton.step(automaton.step(automaton.step(state, 0xf0 | (cp >> 18)), 0x80 | ((cp >> 12) & 0x3f)), 0x80 | ((cp >> 6) & 0x3f)), 0x80 | (cp & 0x3f));
}

export function scanLexicon(
  doc: CanonDoc, automaton: ACAutomaton, out: HitBuffer = allocateHitBuffer(64),
  startIdx = 0, endIdx = doc.len,
): HitBuffer {
  const cps = doc.cps, classes = doc.classes, n = doc.len;
  out.len = 0; out.mask = 0;
  if (!n || startIdx >= endIdx) return out;

  const byteToSym = automaton.byteToSym, rowOff = automaton.rowOff, dfa = automaton.dfa;
  const singleSym = automaton.singleSym, singleNext = automaton.singleNext, fail = automaton.fail;
  const outStart = automaton.outStart, outCatMask = automaton.outCatMask;
  const outCpLen = automaton.outCpLen, outFlags = automaton.outFlags;

  let cat = out.cat, start = out.start, end = out.end, len = 0, hitMask = 0, state = 0;
  for (let i = startIdx; i < endIdx; i++) {
    const cp = cps[i];
    let raw: number;
    if (cp < 0x80) {
      const sym = byteToSym[cp];
      if (!sym) { state = 0; continue; }
      let r = rowOff[state];
      if (r >= 0) raw = dfa[r | sym];
      else {
        let cur = state;
        while (true) {
          if (singleSym[cur] === sym) { raw = singleNext[cur]; break; }
          cur = fail[cur]; r = rowOff[cur];
          if (r >= 0) { raw = dfa[r | sym]; break; }
        }
      }
    } else {
      raw = stepNonAsciiRaw(automaton, state, cp);
    }

    state = raw & 0x7fffffff;
    if (raw < 0) {
      const os = outStart[state], oe = outStart[state + 1];
      const endCp = i + 1;
      for (let o = os; o < oe; o++) {
        const startCp = endCp - outCpLen[o];
        if (startCp < startIdx) continue;
        if (outFlags[o] & 1) {
          if (startCp > 0 && (isWordChar(classes[startCp - 1]) || (classes[startCp] === CC_DIGIT && classes[startCp - 1] === CC_DIGIT))) continue;
          if (endCp < n && (isWordChar(classes[endCp]) || (classes[endCp - 1] === CC_DIGIT && classes[endCp] === CC_DIGIT))) continue;
        }
        let mask = outCatMask[o];
        hitMask |= mask;
        while (mask) {
          if (len === cat.length) {
            const nc = cat.length << 1;
            const c2 = new Uint8Array(nc), s2 = new Int32Array(nc), e2 = new Int32Array(nc);
            c2.set(cat); s2.set(start); e2.set(end);
            cat = out.cat = c2; start = out.start = s2; end = out.end = e2;
          }
          cat[len] = 31 - Math.clz32(mask & -mask); start[len] = startCp; end[len] = endCp; len++;
          mask &= mask - 1;
        }
      }
    }
  }
  out.len = len; out.mask = hitMask;
  return out;
}

function hasUnitTimeAt(doc: CanonDoc, pos: number, automaton: ACAutomaton): boolean {
  const cps = doc.cps, classes = doc.classes, n = doc.len, lim = Math.min(n, pos + 20);
  const outStart = automaton.outStart, outCatMask = automaton.outCatMask, outCpLen = automaton.outCpLen, outFlags = automaton.outFlags;
  let state = 0;
  for (let i = pos; i < lim; i++) {
    const cp = cps[i];
    state = cp < 0x80 ? automaton.step(state, cp) : (stepNonAsciiRaw(automaton, state, cp) & 0x7fffffff);
    if (!state) return false;
    const endCp = i + 1, want = endCp - pos;
    for (let o = outStart[state], oe = outStart[state + 1]; o < oe; o++) {
      if (outCpLen[o] === want && (outCatMask[o] & (1 << CAT_UNIT_TIME))) {
        if (outFlags[o] & 1) {
          if (pos > 0 && (isWordChar(classes[pos - 1]) || (classes[pos] === CC_DIGIT && classes[pos - 1] === CC_DIGIT))) continue;
          if (endCp < n && (isWordChar(classes[endCp]) || (classes[endCp - 1] === CC_DIGIT && classes[endCp] === CC_DIGIT))) continue;
        }
        return true;
      }
    }
  }
  return false;
}

const isHostChar = (cp: number) => (cp >= 97 && cp <= 122) || (cp >= 48 && cp <= 57) || cp === 45 || cp === 46;

function isValidHost(cps: Int32Array, s: number, e: number): boolean {
  if (e - s < 3) return false;
  let hasDot = false, labelLen = 0;
  for (let k = s; k < e; k++) {
    const c = cps[k];
    if (c === 46) { if (!labelLen || cps[k - 1] === 45) return false; hasDot = true; labelLen = 0; }
    else if ((c >= 97 && c <= 122) || (c >= 48 && c <= 57)) labelLen++;
    else if (c === 45) { if (!labelLen) return false; labelLen++; }
    else return false;
  }
  return hasDot && labelLen >= 2 && cps[e - 1] !== 45;
}

export function scanWebOtp(doc: CanonDoc, candidates: Candidate[]): WebOtpMatch[] {
  const cps = doc.cps, n = doc.len, matches: WebOtpMatch[] = [];
  for (const c of candidates) {
    const { startCp, endCp } = c;
    if (c.isAlphanumeric || startCp < 2 || cps[startCp - 1] !== 35 || cps[startCp - 2] !== 32) continue;
    const hostEnd = startCp - 2;
    let host = hostEnd;
    while (host > 0 && isHostChar(cps[host - 1])) host--;
    if (!host || cps[host - 1] !== 64 || (host > 1 && cps[host - 2] !== 10)) continue;
    if (!isValidHost(cps, host, hostEnd) || inLink(doc, c)) continue;
    if (endCp < n && cps[endCp] !== 10) {
      if (endCp + 1 >= n || cps[endCp] !== 32 || cps[endCp + 1] !== 64) continue;
      let tail = endCp + 2;
      while (tail < n && cps[tail] !== 10) tail++;
      if (!isValidHost(cps, endCp + 2, tail)) continue;
    }
    let domain = "";
    for (let k = host; k < hostEnd; k++) domain += String.fromCharCode(cps[k]);
    matches.push({ code: c.code, domain, startCp, endCp });
  }
  return matches;
}

export function inLink(doc: CanonDoc, c: Candidate): boolean {
  if (!doc.sourceStyles) return false;
  for (let i = c.startCp; i < c.endCp; i++) if (doc.sourceStyles[doc.srcStart[i]] & STYLE_IN_LINK) return true;
  return false;
}

const isDecimalJoiner = (cp: number) => cp === 46 || cp === 44 || cp === 47 || cp === 45 || cp === 0x060c || cp === 0x066b || cp === 0x066c;
const BRAND_PREFIX_MAP: Record<string, string> = { g: "Google", fb: "Facebook", ig: "Instagram", wa: "WhatsApp", tw: "X" };
const TECH_NOISE_TOKENS = new Set("utf8 utf16 utf32 sha1 sha256 sha512 md5 base64 base32 http2 http3 https2 h264 h265 av1 mp3 mp4 m3u8 ipv4 ipv6 tls12 tls13 es2024 es2025 es2026 ios18 ios19 ios26 ios27 macos15 macos26 win11 4k60 1080p 2160p 720p wifi6 wifi7 oauth2 web3 ec2 s3 k8s gpt4 gpt5".split(" "));
const ALPHA_PREFIX_DENY = new Set("ord sku inv tkt ref case pkg save vip deal off promo sale spring fall summer winter room gate seat ver ios rtx gtx m4 a18 s26 tx id no num ca mu cz aa dl ba lh af nh sq ua".split(" "));

function hasTrailingUnitTime(endCp: number, doc: CanonDoc, hits: HitBuffer | null, automaton?: ACAutomaton): boolean {
  const cps = doc.cps, n = doc.len;
  if (endCp >= n || cps[endCp] !== 32) return false;
  let p = endCp + 1, dCnt = 0;
  while (p < n && dCnt < 4 && doc.classes[p] === CC_DIGIT) { dCnt++; p++; }
  if (dCnt < 1 || dCnt > 3) return false;
  while (p < n && cps[p] === 32) p++;
  if (hits) {
    if (!(hits.mask & (1 << CAT_UNIT_TIME))) return false;
    for (let i = 0; i < hits.len; i++) if (hits.cat[i] === CAT_UNIT_TIME && hits.start[i] === p) return true;
    return false;
  }
  return automaton ? hasUnitTimeAt(doc, p, automaton) : false;
}

function checkBrandPrefix(startCp: number, doc: CanonDoc): string | null {
  const cps = doc.cps, classes = doc.classes;
  if (startCp < 2 || cps[startCp - 1] !== 45) return null;
  for (let plen = 2; plen >= 1; plen--) {
    const ps = startCp - 1 - plen;
    if (ps < 0 || (ps > 0 && (isWordChar(classes[ps - 1]) || classes[ps - 1] === CC_DIGIT))) continue;
    if (classes[ps] !== CC_ASCII_LETTER || (plen === 2 && classes[ps + 1] !== CC_ASCII_LETTER)) continue;
    const key = plen === 2 ? String.fromCharCode(cps[ps], cps[ps + 1]) : String.fromCharCode(cps[ps]);
    if (Object.prototype.hasOwnProperty.call(BRAND_PREFIX_MAP, key)) return BRAND_PREFIX_MAP[key];
  }
  return null;
}

export function isInUrlOrEmailOrMustache(startCp: number, endCp: number, doc: CanonDoc): boolean {
  const cps = doc.cps, n = doc.len;
  if (startCp >= 2) {
    for (let p = startCp - 1, lim = Math.max(0, startCp - 24); p > lim && cps[p] !== 32 && cps[p] !== 10 && cps[p] !== 125; p--) {
      if (p > 0 && cps[p] === 123 && cps[p - 1] === 123) return true;
    }
  }
  if ((startCp > 0 && cps[startCp - 1] === 64) || (endCp < n && cps[endCp] === 64)) return true;
  let p = startCp;
  for (const minP = Math.max(0, startCp - 80); p > minP; p--) {
    const b = cps[p - 1];
    if (b === 32 || b === 10 || b === 60 || b === 62 || b === 40 || b === 41 || b === 91 || b === 93 || b === 34 || b === 39) break;
  }
  if (p < startCp) {
    let tok = "";
    for (let k = p; k < startCp; k++) if (cps[k] < 128) tok += String.fromCharCode(cps[k]);
    if (tok.includes("http://") || tok.includes("https://") || tok.includes("www.") ||
        tok.includes("?code=") || tok.includes("&code=") || tok.includes("?otp=") ||
        tok.includes("&otp=") || tok.includes("?pin=") || tok.includes("&pin=")) return true;
    if (tok.includes(".") && tok.endsWith("/")) return true;
  }
  return false;
}

function sameSizeGroup(classes: Uint8Array, scripts: Uint8Array, n: number, start: number, len: number, script0: number): boolean {
  const end = start + len;
  if (end > n) return false;
  for (let k = start; k < end; k++) if (scripts[k] !== script0) return false;
  return end === n || (classes[end] !== CC_DIGIT && classes[end] !== CC_ASCII_LETTER);
}

function scoreAlphanumericShape(doc: CanonDoc, startCp: number, endCp: number, compactLower: string): [number, boolean] {
  const cps = doc.cps;
  if ((startCp > 0 && cps[startCp - 1] === 35) || isInUrlOrEmailOrMustache(startCp, endCp, doc) || TECH_NOISE_TOKENS.has(compactLower)) return [0, true];
  let nDigits = 0, nLetters = 0, transitions = 0, prevIsD = -1, firstDigitIdx = -1, lastLetterIdx = -1;
  let hasUpper = false, hasLower = false;
  for (let k = startCp; k < endCp; k++) {
    const c = cps[k];
    if (c === 45) continue;
    const isD = c >= 48 && c <= 57 ? 1 : 0;
    if (isD) { nDigits++; if (firstDigitIdx < 0) firstDigitIdx = nDigits + nLetters - 1; }
    else {
      nLetters++; lastLetterIdx = nDigits + nLetters - 1;
      if (doc.digitScripts[k] & 0x80) hasUpper = true; else hasLower = true;
    }
    if (prevIsD >= 0 && prevIsD !== isD) transitions++;
    prevIsD = isD;
  }
  if (!nDigits || !nLetters) return [0, true];
  if (transitions === 1 && lastLetterIdx < firstDigitIdx) {
    const prefix = compactLower.slice(0, firstDigitIdx);
    if (ALPHA_PREFIX_DENY.has(prefix) || (prefix === "v" && !hasUpper)) return [0, true];
    if (prefix.length <= 2 && nDigits >= 3) return [40, true];
    if (prefix.length >= 3) return [30, true];
  }
  if (!hasUpper && transitions <= 1) return [20, true];
  if (!hasUpper && transitions < 3) return [50, true];
  const score = 80 + Math.min(transitions, 5) * 28 + (hasUpper ? (hasLower ? 10 : 35) : 0) + (nDigits >= 2 && nDigits <= compactLower.length - 1 ? 20 : 0);
  return [Math.min(255, score), false];
}

function tryAlphanum(doc: CanonDoc, i: number, needRaw: boolean): [Candidate | null, number] {
  const cps = doc.cps, classes = doc.classes, scripts = doc.digitScripts, n = doc.len;
  if (i > 0) {
    const pcc = classes[i - 1], prev = cps[i - 1];
    if (isWordChar(pcc) || pcc === CC_DIGIT || prev === 45 || prev === 95 || prev === 43 || prev === 47) return [null, i + 1];
  }
  let p = i;
  while (p < n && (classes[p] === CC_ASCII_LETTER || (classes[p] === CC_DIGIT && scripts[p] === 1))) p++;
  const seg1Len = p - i;
  let candEnd = p, isGrouped = false;
  if ((seg1Len === 3 || seg1Len === 4) && p + 1 < n && cps[p] === 45) {
    let q = p + 1;
    while (q < n && (classes[q] === CC_ASCII_LETTER || (classes[q] === CC_DIGIT && scripts[q] === 1))) q++;
    const seg2Len = q - (p + 1);
    if ((seg2Len === 3 || seg2Len === 4) && !(q < n && cps[q] === 45)) { candEnd = q; isGrouped = true; }
  }
  let rightOk = true;
  if (candEnd < n) {
    const ncc = classes[candEnd], nc = cps[candEnd];
    if (isWordChar(ncc) || ncc === CC_DIGIT || nc === 95 || nc === 43 || nc === 47) rightOk = false;
    else if (candEnd + 1 < n && nc === 45 && (classes[candEnd + 1] === CC_ASCII_LETTER || classes[candEnd + 1] === CC_DIGIT)) rightOk = false;
  }
  const compactLen = candEnd - i - (isGrouped ? 1 : 0);
  if (rightOk && compactLen >= 5 && compactLen <= 8) {
    let compactL = "", upper = "", hasL = false, hasD = false;
    for (let k = i; k < candEnd; k++) {
      const c = cps[k];
      if (c === 45) continue;
      if (c >= 97 && c <= 122) { hasL = true; compactL += String.fromCharCode(c); upper += String.fromCharCode(c - 32); }
      else if (c >= 48 && c <= 57) { hasD = true; const ch = String.fromCharCode(c); compactL += ch; upper += ch; }
    }
    if (hasL && hasD) {
      const [randScore, isNoise] = scoreAlphanumericShape(doc, i, candEnd, compactL);
      const u16s = needRaw ? doc.u16Start[i] : 0, u16e = needRaw ? utf16End(doc, candEnd) : 0;
      return [{
        code: upper, rawCode: needRaw ? doc.sourceText.slice(u16s, u16e) : "",
        startCp: i, endCp: candEnd, srcStart: needRaw ? doc.srcStart[i] : 0, srcEnd: needRaw ? doc.srcStart[candEnd - 1] + 1 : 0,
        u16Start: u16s, u16End: u16e, isGrouped, isAlphanumeric: true, brandPrefix: null,
        alphaRandomness: isNoise ? 0 : randScore, isAlphaNoise: isNoise,
      }, candEnd];
    }
  }
  return [null, Math.max(i + 1, candEnd)];
}

export function scanCandidates(
  doc: CanonDoc, lexHits: HitBuffer | null, allowAlphanumeric: boolean, limit: number,
  automaton?: ACAutomaton, needRaw = true,
): Candidate[] {
  const cps = doc.cps, classes = doc.classes, scripts = doc.digitScripts, n = doc.len;
  if (!n) return [];
  const candidates: Candidate[] = [];
  let pos = 0;

  while (pos < n && candidates.length <= limit) {
    let d = pos;
    while (d < n && classes[d] !== CC_DIGIT) d++;
    if (d === n) break;

    if (allowAlphanumeric && scripts[d] === 1) {
      let segStart = d;
      while (segStart > pos && classes[segStart - 1] === CC_ASCII_LETTER) segStart--;
      let alphaStart = segStart;
      if (segStart >= 4 && cps[segStart - 1] === 45) {
        let p = segStart - 1;
        while (p > pos && (classes[p - 1] === CC_ASCII_LETTER || (classes[p - 1] === CC_DIGIT && scripts[p - 1] === 1))) p--;
        const preLen = segStart - 1 - p;
        if (preLen === 3 || preLen === 4) alphaStart = p;
      }
      if (alphaStart < d) {
        const [cand, nxt] = tryAlphanum(doc, alphaStart, needRaw);
        if (cand) { candidates.push(cand); pos = nxt; continue; }
        if (segStart < d) {
          let endRun = d + 1;
          while (endRun < n && (classes[endRun] === CC_ASCII_LETTER || (classes[endRun] === CC_DIGIT && scripts[endRun] === 1))) endRun++;
          pos = Math.max(nxt, endRun); continue;
        }
      }
    }

    const brandPrefix = checkBrandPrefix(d, doc);
    let leftBad = false;
    if (d > 0) {
      const pcc = classes[d - 1];
      if (pcc === CC_DIGIT || pcc === CC_ASCII_LETTER || pcc === CC_LETTER_CONT) leftBad = true;
      else if (brandPrefix === null && d >= 2 && classes[d - 2] === CC_DIGIT && (isDecimalJoiner(cps[d - 1]) || cps[d - 1] === 32)) leftBad = true;
    }
    if (leftBad) {
      let p = d;
      while (p < n && (classes[p] === CC_DIGIT || classes[p] === CC_ASCII_LETTER)) p++;
      pos = p; continue;
    }

    const script0 = scripts[d];
    let r1End = d, mixed = false;
    while (r1End < n && classes[r1End] === CC_DIGIT) { if (scripts[r1End] !== script0) mixed = true; r1End++; }
    const r1Len = r1End - d;
    if (mixed) { pos = r1End; continue; }

    let suffix = r1End;
    if ((r1Len === 3 || r1Len === 4) && suffix < n && cps[suffix] === 45) {
      suffix++; while (suffix < n && suffix < r1End + 4 && classes[suffix] === CC_DIGIT) suffix++;
    }
    if (suffix < n && classes[suffix] === CC_ASCII_LETTER) {
      if (allowAlphanumeric && script0 === 1) { const [cand, nxt] = tryAlphanum(doc, d, needRaw); if (cand) candidates.push(cand); pos = nxt; }
      else { while (r1End < n && (classes[r1End] === CC_DIGIT || classes[r1End] === CC_ASCII_LETTER)) r1End++; pos = r1End; }
      continue;
    }

    let candEnd = r1Len >= 4 && r1Len <= 8 ? r1End : -1;
    if ((r1Len === 3 || r1Len === 4) && r1End < n && (cps[r1End] === 32 || cps[r1End] === 45)) {
      if (sameSizeGroup(classes, scripts, n, r1End + 1, r1Len, script0)) candEnd = r1End + 1 + r1Len;
    } else if (r1Len === 1 || r1Len === 2) {
      const minimum = r1Len === 1 ? 4 : 3;
      let p = r1End, groups = 1;
      while (groups < 8 / r1Len && p < n && cps[p] === 32 && sameSizeGroup(classes, scripts, n, p + 1, r1Len, script0)) {
        if (groups >= minimum && hasTrailingUnitTime(p, doc, lexHits, automaton)) break;
        p += 1 + r1Len; groups++;
      }
      if (groups >= minimum) candEnd = p;
    }

    if (candEnd > d) {
      let rightBad = false;
      if (candEnd < n) {
        const ncc = classes[candEnd];
        if (ncc === CC_DIGIT || ncc === CC_ASCII_LETTER || ncc === CC_LETTER_CONT) rightBad = true;
        else if (candEnd + 1 < n && isDecimalJoiner(cps[candEnd]) && classes[candEnd + 1] === CC_DIGIT) rightBad = true;
        else if (candEnd + 1 < n && cps[candEnd] === 32 && classes[candEnd + 1] === CC_DIGIT && !hasTrailingUnitTime(candEnd, doc, lexHits, automaton)) rightBad = true;
      }
      if (!rightBad) {
        let codeDigits = "";
        for (let k = d; k < candEnd; k++) if (classes[k] === CC_DIGIT) codeDigits += String.fromCharCode(cps[k]);
        const u16s = needRaw ? doc.u16Start[d] : 0, u16e = needRaw ? utf16End(doc, candEnd) : 0;
        candidates.push({
          code: codeDigits, rawCode: needRaw ? doc.sourceText.slice(u16s, u16e) : "",
          startCp: d, endCp: candEnd, srcStart: needRaw ? doc.srcStart[d] : 0, srcEnd: needRaw ? doc.srcStart[candEnd - 1] + 1 : 0,
          u16Start: u16s, u16End: u16e, isGrouped: candEnd > r1End, isAlphanumeric: false, brandPrefix,
          alphaRandomness: 0, isAlphaNoise: false,
        });
        pos = candEnd; continue;
      }
    }
    pos = Math.max(d + 1, r1End);
  }
  return candidates;
}
