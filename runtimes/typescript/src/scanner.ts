// Zero-regex scanners: Aho-Corasick lexicon hits, WebOTP lines, and numeric/alphanumeric candidates.

import { CanonDoc, STYLE_IN_LINK, utf16End } from "./canon.js";
import {
  ACAutomaton,
  CAT_UNIT_TIME,
  CC_ASCII_LETTER,
  CC_DIGIT,
  CC_LETTER_CONT,
  CC_OTHER_LETTER,
} from "./model.js";

export interface LexiconHit {
  readonly catId: number;
  readonly startCp: number;
  readonly endCp: number;
}

export interface WebOtpMatch {
  readonly code: string;
  readonly domain: string;
  readonly startCp: number;
  readonly endCp: number;
}

export interface Candidate {
  readonly code: string;
  readonly rawCode: string;
  readonly startCp: number;
  readonly endCp: number;
  readonly srcStart: number;
  readonly srcEnd: number;
  readonly u16Start: number;
  readonly u16End: number;
  readonly isGrouped: boolean;
  readonly isAlphanumeric: boolean;
  readonly brandPrefix: string | null;
  readonly alphaRandomness: number;
  readonly isAlphaNoise: boolean;
}

function isWordChar(cc: number): boolean {
  return cc === CC_ASCII_LETTER || cc === CC_OTHER_LETTER || cc === CC_LETTER_CONT;
}

export function scanLexicon(doc: CanonDoc, automaton: ACAutomaton): LexiconHit[] {
  const cps = doc.cps;
  const classes = doc.classes;
  const n = cps.length;
  if (n === 0) return [];

  const hits: LexiconHit[] = [];
  const rootNext = automaton.rootNext;
  const outStart = automaton.outStart;
  const outCatMask = automaton.outCatMask;
  const outCpLen = automaton.outCpLen;
  const outFlags = automaton.outFlags;

  let state = 0;
  for (let i = 0; i < n; i++) {
    const cp = cps[i];
    if (cp < 0x80) {
      state = state === 0 ? rootNext[cp] : automaton.step(state, cp);
    } else if (cp < 0x800) {
      const b0 = 0xc0 | (cp >> 6);
      state = state === 0 ? rootNext[b0] : automaton.step(state, b0);
      state = automaton.step(state, 0x80 | (cp & 0x3f));
    } else if (cp < 0x10000) {
      const b0 = 0xe0 | (cp >> 12);
      state = state === 0 ? rootNext[b0] : automaton.step(state, b0);
      state = automaton.step(state, 0x80 | ((cp >> 6) & 0x3f));
      state = automaton.step(state, 0x80 | (cp & 0x3f));
    } else {
      const b0 = 0xf0 | (cp >> 18);
      state = state === 0 ? rootNext[b0] : automaton.step(state, b0);
      state = automaton.step(state, 0x80 | ((cp >> 12) & 0x3f));
      state = automaton.step(state, 0x80 | ((cp >> 6) & 0x3f));
      state = automaton.step(state, 0x80 | (cp & 0x3f));
    }

    const os = outStart[state];
    const oe = outStart[state + 1];
    if (os < oe) {
      const endCp = i + 1;
      for (let o = os; o < oe; o++) {
        const plen = outCpLen[o];
        const startCp = endCp - plen;
        if (startCp < 0) continue;
        if ((outFlags[o] & 1) !== 0) {
          if (startCp > 0) {
            const pcc = classes[startCp - 1];
            if (isWordChar(pcc) || (classes[startCp] === CC_DIGIT && pcc === CC_DIGIT)) continue;
          }
          if (endCp < n) {
            const ncc = classes[endCp];
            if (isWordChar(ncc) || (classes[endCp - 1] === CC_DIGIT && ncc === CC_DIGIT)) continue;
          }
        }
        let mask = outCatMask[o];
        while (mask !== 0) {
          const catId = 31 - Math.clz32(mask & -mask);
          hits.push({ catId, startCp, endCp });
          mask &= mask - 1;
        }
      }
    }
  }
  return hits;
}

function isHostChar(cp: number): boolean {
  return (cp >= 97 && cp <= 122) || (cp >= 48 && cp <= 57) || cp === 45 || cp === 46;
}

function isValidHost(cps: Int32Array, s: number, e: number): boolean {
  if (e - s < 3) return false;
  let hasDot = false;
  let labelLen = 0;
  for (let k = s; k < e; k++) {
    const c = cps[k];
    if (c === 46) {
      if (labelLen === 0 || cps[k - 1] === 45) return false;
      hasDot = true;
      labelLen = 0;
    } else if ((c >= 97 && c <= 122) || (c >= 48 && c <= 57)) {
      labelLen++;
    } else if (c === 45) {
      if (labelLen === 0) return false;
      labelLen++;
    } else {
      return false;
    }
  }
  return hasDot && labelLen >= 2 && cps[e - 1] !== 45;
}

// Only a complete @host #code [@embedded] line can bind a numeric candidate.
export function scanWebOtp(doc: CanonDoc, candidates: Candidate[]): WebOtpMatch[] {
  const { cps } = doc;
  const matches: WebOtpMatch[] = [];
  for (const c of candidates) {
    const { startCp, endCp } = c;
    if (c.isAlphanumeric || startCp < 2 || cps[startCp - 1] !== 35 || cps[startCp - 2] !== 32) continue;
    const hostEnd = startCp - 2;
    let host = hostEnd;
    while (host > 0 && isHostChar(cps[host - 1])) host--;
    if (!host || cps[host - 1] !== 64 || (host > 1 && cps[host - 2] !== 10)) continue;
    if (!isValidHost(cps, host, hostEnd) || inLink(doc, c)) continue;
    if (endCp < cps.length && cps[endCp] !== 10) {
      if (cps[endCp] !== 32 || cps[endCp + 1] !== 64) continue;
      let tail = endCp + 2;
      while (tail < cps.length && cps[tail] !== 10) tail++;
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
  for (let i = c.startCp; i < c.endCp; i++) {
    if (doc.sourceStyles[doc.srcStart[i]] & STYLE_IN_LINK) return true;
  }
  return false;
}


const DECIMAL_JOINERS = new Set([46, 44, 0x060c, 0x066b, 0x066c, 47, 45]);
const BRAND_PREFIX_MAP: Record<string, string> = {
  g: "Google", fb: "Facebook", ig: "Instagram", wa: "WhatsApp", tw: "X",
};
const TECH_NOISE_TOKENS = new Set([
  "utf8", "utf16", "utf32", "sha1", "sha256", "sha512", "md5", "base64", "base32",
  "http2", "http3", "https2", "h264", "h265", "av1", "mp3", "mp4", "m3u8", "ipv4", "ipv6",
  "tls12", "tls13", "es2024", "es2025", "es2026", "ios18", "ios19", "ios26", "ios27",
  "macos15", "macos26", "win11", "4k60", "1080p", "2160p", "720p", "wifi6", "wifi7",
  "oauth2", "web3", "ec2", "s3", "k8s", "gpt4", "gpt5",
]);
const ALPHA_PREFIX_DENY = new Set([
  "ord", "sku", "inv", "tkt", "ref", "case", "pkg", "save", "vip", "deal", "off",
  "promo", "sale", "spring", "fall", "summer", "winter", "room", "gate", "seat",
  "ver", "ios", "rtx", "gtx", "m4", "a18", "s26", "tx", "id", "no", "num",
  "ca", "mu", "cz", "aa", "dl", "ba", "lh", "af", "nh", "sq", "ua",
]);

function hasTrailingUnitTime(endCp: number, doc: CanonDoc, hits: LexiconHit[]): boolean {
  const cps = doc.cps;
  const n = cps.length;
  if (endCp >= n || cps[endCp] !== 32) return false;
  let p = endCp + 1;
  let dCnt = 0;
  while (p < n && dCnt < 4 && doc.classes[p] === CC_DIGIT) { dCnt++; p++; }
  if (dCnt < 1 || dCnt > 3) return false;
  while (p < n && cps[p] === 32) p++;
  return hits.some(h => h.catId === CAT_UNIT_TIME && h.startCp === p);
}

function checkBrandPrefix(startCp: number, doc: CanonDoc): string | null {
  const cps = doc.cps;
  const classes = doc.classes;
  if (startCp < 2 || cps[startCp - 1] !== 45) return null;
  for (const plen of [2, 1]) {
    const ps = startCp - 1 - plen;
    if (ps < 0) continue;
    if (ps > 0 && (isWordChar(classes[ps - 1]) || classes[ps - 1] === CC_DIGIT)) continue;
    let ok = true;
    let key = "";
    for (let k = ps; k < startCp - 1; k++) {
      if (classes[k] !== CC_ASCII_LETTER) { ok = false; break; }
      key += String.fromCharCode(cps[k]);
    }
    if (ok && Object.prototype.hasOwnProperty.call(BRAND_PREFIX_MAP, key)) {
      return BRAND_PREFIX_MAP[key];
    }
  }
  return null;
}

export function isInUrlOrEmailOrMustache(startCp: number, endCp: number, doc: CanonDoc): boolean {
  const cps = doc.cps;
  const n = cps.length;
  if (startCp >= 2) {
    let p = startCp - 1;
    const lim = Math.max(0, startCp - 24);
    while (p > lim && cps[p] !== 32 && cps[p] !== 0x0a && cps[p] !== 125) {
      if (p > 0 && cps[p] === 123 && cps[p - 1] === 123) return true;
      p--;
    }
  }
  if (startCp > 0 && cps[startCp - 1] === 64) return true;
  if (endCp < n && cps[endCp] === 64) return true;
  let p = startCp;
  const minP = Math.max(0, startCp - 80);
  while (p > minP) {
    const b = cps[p - 1];
    if (b === 32 || b === 0x0a || b === 60 || b === 62 || b === 40 || b === 41 || b === 91 || b === 93 || b === 34 || b === 39) break;
    p--;
  }
  if (p < startCp) {
    let tok = "";
    for (let k = p; k < startCp; k++) if (cps[k] < 128) tok += String.fromCharCode(cps[k]);
    if (
      tok.includes("http://") || tok.includes("https://") || tok.includes("www.") ||
      tok.includes("?code=") || tok.includes("&code=") || tok.includes("?otp=") ||
      tok.includes("&otp=") || tok.includes("?pin=") || tok.includes("&pin=")
    ) return true;
    if (tok.includes(".") && tok.endsWith("/")) return true;
  }
  return false;
}

function scoreAlphanumericShape(doc: CanonDoc, startCp: number, endCp: number, compactLower: string): [number, boolean] {
  const cps = doc.cps;
  if (startCp > 0 && cps[startCp - 1] === 35) return [0, true];
  if (isInUrlOrEmailOrMustache(startCp, endCp, doc)) return [0, true];
  if (TECH_NOISE_TOKENS.has(compactLower)) return [0, true];

  const n = compactLower.length;
  let nDigits = 0, nLetters = 0, transitions = 0;
  let prevIsD: number = -1;
  let firstDigitIdx = -1, lastLetterIdx = -1;
  let hasUpper = false, hasLower = false;

  for (let k = startCp; k < endCp; k++) {
    const c = cps[k];
    if (c === 45) continue;
    const isD = c >= 48 && c <= 57 ? 1 : 0;
    if (isD) {
      nDigits++;
      if (firstDigitIdx < 0) firstDigitIdx = nDigits + nLetters - 1;
    } else {
      nLetters++;
      lastLetterIdx = nDigits + nLetters - 1;
      const raw = doc.sourceText.charCodeAt(doc.u16Start[k]);
      if ((raw >= 65 && raw <= 90) || (raw >= 0xff21 && raw <= 0xff3a)) hasUpper = true;
      else hasLower = true;
    }
    if (prevIsD >= 0 && prevIsD !== isD) transitions++;
    prevIsD = isD;
  }

  if (nDigits === 0 || nLetters === 0) return [0, true];

  const isPrefixLettersOnly = transitions === 1 && lastLetterIdx < firstDigitIdx;
  if (isPrefixLettersOnly) {
    const prefix = compactLower.slice(0, firstDigitIdx);
    if (ALPHA_PREFIX_DENY.has(prefix)) return [0, true];
    if (prefix === "v" && !hasUpper) return [0, true];
    if (prefix.length <= 2 && nDigits >= 3) return [40, true];
    if (prefix.length >= 3) return [30, true];
  }

  if (!hasUpper && transitions <= 1) return [20, true];
  if (!hasUpper && transitions < 3) return [50, true];

  let score = 80 + Math.min(transitions, 5) * 28;
  if (hasUpper && !hasLower) score += 35;
  else if (hasUpper && hasLower) score += 10;
  if (nDigits >= 2 && nDigits <= n - 1) score += 20;
  return [Math.min(255, score), false];
}

export function scanCandidates(doc: CanonDoc, lexHits: LexiconHit[], allowAlphanumeric: boolean, limit: number): Candidate[] {
  const cps = doc.cps;
  const classes = doc.classes;
  const scripts = doc.digitScripts;
  const n = cps.length;
  if (n === 0) return [];

  const candidates: Candidate[] = [];
  let i = 0;

  while (i < n && candidates.length <= limit) {
    const cc = classes[i];

    // Branch A: Pure Numeric
    if (cc === CC_DIGIT) {
      const brandPrefix = checkBrandPrefix(i, doc);
      let leftBad = false;
      if (i > 0) {
        const pcc = classes[i - 1];
        if (pcc === CC_DIGIT || pcc === CC_ASCII_LETTER || pcc === CC_LETTER_CONT) leftBad = true;
        else if (brandPrefix === null && i >= 2 && classes[i - 2] === CC_DIGIT && (DECIMAL_JOINERS.has(cps[i - 1]) || cps[i - 1] === 32)) {
          leftBad = true;
        }
      }
      if (leftBad) {
        while (i < n && (classes[i] === CC_DIGIT || classes[i] === CC_ASCII_LETTER)) i++;
        continue;
      }

      const script0 = scripts[i];
      let r1End = i;
      let mixedScript = false;
      while (r1End < n && classes[r1End] === CC_DIGIT) {
        if (scripts[r1End] !== script0) mixedScript = true;
        r1End++;
      }
      const r1Len = r1End - i;
      if (mixedScript) { i = r1End; continue; }

      // A numeric first group can belong to a mixed token such as 1234-1A2B.
      let suffix = r1End;
      if ((r1Len === 3 || r1Len === 4) && cps[suffix] === 45) {
        suffix++;
        while (suffix < r1End + 4 && classes[suffix] === CC_DIGIT) suffix++;
      }
      if (classes[suffix] === CC_ASCII_LETTER) {
        if (!(allowAlphanumeric && script0 === 1)) {
          while (r1End < n && (classes[r1End] === CC_DIGIT || classes[r1End] === CC_ASCII_LETTER)) r1End++;
          i = r1End;
          continue;
        }
        // Else fall through to Branch B
      } else {
        function sameSizeGroup(start: number): boolean {
          const end = start + r1Len;
          if (end > n) return false;
          for (let k = start; k < end; k++) if (scripts[k] !== script0) return false;
          return end === n || (classes[end] !== CC_DIGIT && classes[end] !== CC_ASCII_LETTER);
        }

        let candEnd = r1Len >= 4 && r1Len <= 8 ? r1End : -1;
        if ((r1Len === 3 || r1Len === 4) && (cps[r1End] === 32 || cps[r1End] === 45)) {
          if (sameSizeGroup(r1End + 1)) candEnd = r1End + 1 + r1Len;
        } else if (r1Len === 1 || r1Len === 2) {
          const minimum = r1Len === 1 ? 4 : 3;
          let p = r1End, groups = 1;
          while (groups < 8 / r1Len && cps[p] === 32 && sameSizeGroup(p + 1)) {
            if (groups >= minimum && hasTrailingUnitTime(p, doc, lexHits)) break;
            p += 1 + r1Len;
            groups++;
          }
          if (groups >= minimum) candEnd = p;
        }
        const isGrouped = candEnd > r1End;

        if (candEnd > i) {
          let rightBad = false;
          if (candEnd < n) {
            const ncc = classes[candEnd];
            if (ncc === CC_DIGIT || ncc === CC_ASCII_LETTER || ncc === CC_LETTER_CONT) rightBad = true;
            else if (candEnd + 1 < n && DECIMAL_JOINERS.has(cps[candEnd]) && classes[candEnd + 1] === CC_DIGIT) rightBad = true;
            else if (candEnd + 1 < n && cps[candEnd] === 32 && classes[candEnd + 1] === CC_DIGIT) {
              if (!hasTrailingUnitTime(candEnd, doc, lexHits)) rightBad = true;
            }
          }
          if (!rightBad) {
            let codeDigits = "";
            for (let k = i; k < candEnd; k++) if (classes[k] === CC_DIGIT) codeDigits += String.fromCharCode(cps[k]);
            const u16s = doc.u16Start[i], u16e = utf16End(doc, candEnd);
            candidates.push({
              code: codeDigits,
              rawCode: doc.sourceText.slice(u16s, u16e),
              startCp: i, endCp: candEnd,
              srcStart: doc.srcStart[i], srcEnd: doc.srcStart[candEnd - 1] + 1,
              u16Start: u16s, u16End: u16e,
              isGrouped, isAlphanumeric: false, brandPrefix,
              alphaRandomness: 0, isAlphaNoise: false,
            });
            i = candEnd;
            continue;
          }
        }
        i = Math.max(i + 1, r1End);
        continue;
      }
    }

    // Branch B: Strict Alphanumeric (5..8 ASCII, hyphen-only grouping)
    if (allowAlphanumeric && (cc === CC_ASCII_LETTER || (cc === CC_DIGIT && scripts[i] === 1))) {
      if (i > 0) {
        const pcc = classes[i - 1];
        if (pcc === CC_ASCII_LETTER || pcc === CC_OTHER_LETTER || pcc === CC_DIGIT || pcc === CC_LETTER_CONT) {
          i++; continue;
        }
        const prev = cps[i - 1];
        if (prev === 45 || prev === 95 || prev === 43 || prev === 47) { i++; continue; }
      }
      let p = i;
      while (p < n && (classes[p] === CC_ASCII_LETTER || (classes[p] === CC_DIGIT && scripts[p] === 1))) p++;
      const seg1Len = p - i;
      let candEnd = p;
      let isGrouped = false;
      if ((seg1Len === 3 || seg1Len === 4) && p + 1 < n && cps[p] === 45) {
        let q = p + 1;
        while (q < n && (classes[q] === CC_ASCII_LETTER || (classes[q] === CC_DIGIT && scripts[q] === 1))) q++;
        const seg2Len = q - (p + 1);
        if ((seg2Len === 3 || seg2Len === 4) && !(q < n && cps[q] === 45)) {
          candEnd = q; isGrouped = true;
        }
      }
      let rightOk = true;
      if (candEnd < n) {
        const ncc = classes[candEnd];
        const nc = cps[candEnd];
        if (ncc === CC_ASCII_LETTER || ncc === CC_OTHER_LETTER || ncc === CC_DIGIT || ncc === CC_LETTER_CONT || nc === 95 || nc === 43 || nc === 47) {
          rightOk = false;
        } else if (candEnd + 1 < n && nc === 45 && (classes[candEnd + 1] === CC_ASCII_LETTER || classes[candEnd + 1] === CC_DIGIT)) {
          rightOk = false;
        }
      }
      const compactLength = candEnd - i - (isGrouped ? 1 : 0);
      if (rightOk && compactLength >= 5 && compactLength <= 8) {
        let compactL = "";
        let hasL = false, hasD = false;
        for (let k = i; k < candEnd; k++) {
          const c = cps[k];
          if (c === 45) continue;
          if (c >= 97 && c <= 122) hasL = true;
          else if (c >= 48 && c <= 57) hasD = true;
          compactL += String.fromCharCode(c);
        }
        if (hasL && hasD) {
          const [randScore, isNoise] = scoreAlphanumericShape(doc, i, candEnd, compactL);
          const u16s = doc.u16Start[i], u16e = utf16End(doc, candEnd);
          let upper = "";
          for (let k = 0; k < compactL.length; k++) {
            const c = compactL.charCodeAt(k);
            upper += c >= 97 && c <= 122 ? String.fromCharCode(c - 32) : compactL[k];
          }
          candidates.push({
            code: upper,
            rawCode: doc.sourceText.slice(u16s, u16e),
            startCp: i, endCp: candEnd,
            srcStart: doc.srcStart[i], srcEnd: doc.srcStart[candEnd - 1] + 1,
            u16Start: u16s, u16End: u16e,
            isGrouped, isAlphanumeric: true, brandPrefix: null,
            alphaRandomness: isNoise ? 0 : randScore,
            isAlphaNoise: isNoise,
          });
          i = candEnd;
          continue;
        }
      }
      i = Math.max(i + 1, candEnd);
      continue;
    }

    i++;
  }

  return candidates;
}
