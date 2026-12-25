// Zero-regex scanners: Aho-Corasick lexicon hits, WebOTP lines, and numeric/alphanumeric candidates.

import { CanonDoc } from "./canon.js";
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
        let catId = 0;
        while (mask !== 0) {
          if ((mask & 1) !== 0) hits.push({ catId, startCp, endCp });
          mask >>>= 1;
          catId++;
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

export function scanWebOtp(doc: CanonDoc): WebOtpMatch[] {
  const cps = doc.cps;
  const n = cps.length;
  const matches: WebOtpMatch[] = [];
  let pos = 0;
  while (pos < n) {
    let lineEnd = pos;
    while (lineEnd < n && cps[lineEnd] !== 0x0a) lineEnd++;
    if (pos < lineEnd && cps[pos] === 64) {
      const dStart = pos + 1;
      let dEnd = dStart;
      while (dEnd < lineEnd && isHostChar(cps[dEnd])) dEnd++;
      if (isValidHost(cps, dStart, dEnd) && dEnd < lineEnd && cps[dEnd] === 32) {
        let q = dEnd;
        while (q < lineEnd && cps[q] === 32) q++;
        if (q < lineEnd && cps[q] === 35) {
          const cStart = q + 1;
          let cEnd = cStart;
          let digits = "";
          while (cEnd < lineEnd && ((cps[cEnd] >= 48 && cps[cEnd] <= 57) || cps[cEnd] === 32 || cps[cEnd] === 45)) {
            if (cps[cEnd] === 32 || cps[cEnd] === 45) {
              if (cEnd + 1 < lineEnd && cps[cEnd + 1] >= 48 && cps[cEnd + 1] <= 57) { cEnd++; continue; }
              break;
            }
            digits += String.fromCharCode(cps[cEnd]);
            cEnd++;
          }
          let r = cEnd;
          while (r < lineEnd && cps[r] === 32) r++;
          let okTail = r === lineEnd;
          if (!okTail && cps[r] === 64) {
            r++;
            while (r < lineEnd && isHostChar(cps[r])) r++;
            while (r < lineEnd && cps[r] === 32) r++;
            okTail = r === lineEnd;
          }
          if (okTail && digits.length >= 4 && digits.length <= 8) {
            let dom = "";
            for (let k = dStart; k < dEnd; k++) dom += String.fromCharCode(cps[k]);
            matches.push({ code: digits, domain: dom, startCp: cStart, endCp: cEnd });
          }
        }
      }
    }
    pos = lineEnd + 1;
  }
  return matches;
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

function hasTrailingUnitTime(endCp: number, doc: CanonDoc, unitStarts: Set<number>): boolean {
  const cps = doc.cps;
  const n = cps.length;
  if (endCp >= n || cps[endCp] !== 32) return false;
  let p = endCp + 1;
  let dCnt = 0;
  while (p < n && doc.classes[p] === CC_DIGIT) { dCnt++; p++; }
  if (dCnt < 1 || dCnt > 3) return false;
  while (p < n && cps[p] === 32) p++;
  return unitStarts.has(p);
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
      if (doc.rawUpper[k] !== 0) hasUpper = true;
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

export function scanCandidates(doc: CanonDoc, lexHits: LexiconHit[], allowAlphanumeric = true): Candidate[] {
  const cps = doc.cps;
  const classes = doc.classes;
  const scripts = doc.digitScripts;
  const n = cps.length;
  if (n === 0) return [];

  const unitStarts = new Set<number>();
  for (const h of lexHits) if (h.catId === CAT_UNIT_TIME) unitStarts.add(h.startCp);

  const candidates: Candidate[] = [];
  let claimedUntil = 0;
  let i = 0;

  while (i < n) {
    if (i < claimedUntil) { i++; continue; }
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

      if (r1End < n && classes[r1End] === CC_ASCII_LETTER) {
        if (!(allowAlphanumeric && script0 === 1)) {
          while (r1End < n && (classes[r1End] === CC_DIGIT || classes[r1End] === CC_ASCII_LETTER)) r1End++;
          i = r1End;
          continue;
        }
        // Else fall through to Branch B
      } else {
        const digitRunLen = (pos: number): number => {
          let p = pos;
          while (p < n && classes[p] === CC_DIGIT && scripts[p] === script0) p++;
          if (p < n && (classes[p] === CC_DIGIT || classes[p] === CC_ASCII_LETTER)) return -1;
          return p - pos;
        };

        let candEnd = -1;
        let isGrouped = false;

        if (r1Len === 4 && r1End + 1 < n && (cps[r1End] === 32 || cps[r1End] === 45)) {
          const sep = cps[r1End];
          if (digitRunLen(r1End + 1) === 4) {
            const e2 = r1End + 5;
            if (!(e2 + 1 < n && cps[e2] === sep && classes[e2 + 1] === CC_DIGIT)) {
              candEnd = e2; isGrouped = true;
            }
          }
        }
        if (candEnd < 0 && r1Len === 3 && r1End + 1 < n && (cps[r1End] === 32 || cps[r1End] === 45)) {
          const sep = cps[r1End];
          if (digitRunLen(r1End + 1) === 3) {
            const e2 = r1End + 4;
            if (!(e2 + 1 < n && cps[e2] === sep && classes[e2 + 1] === CC_DIGIT)) {
              candEnd = e2; isGrouped = true;
            }
          }
        }
        if (candEnd < 0 && r1Len === 2 && r1End + 1 < n && cps[r1End] === 32) {
          let p = r1End, groups = 1;
          while (groups < 4 && p + 1 < n && cps[p] === 32) {
            if (digitRunLen(p + 1) === 2) { p += 3; groups++; } else break;
          }
          if (groups === 3 || groups === 4) { candEnd = p; isGrouped = true; }
        }
        if (candEnd < 0 && r1Len === 1 && r1End + 1 < n && cps[r1End] === 32) {
          let p = r1End, groups = 1;
          while (groups < 8 && p + 1 < n && cps[p] === 32) {
            if (digitRunLen(p + 1) === 1) { p += 2; groups++; } else break;
          }
          if (groups >= 4 && groups <= 8) { candEnd = p; isGrouped = true; }
        }
        if (candEnd < 0 && r1Len >= 4 && r1Len <= 8) {
          candEnd = r1End; isGrouped = false;
        }

        if (candEnd > i) {
          let rightBad = false;
          if (candEnd < n) {
            const ncc = classes[candEnd];
            if (ncc === CC_DIGIT || ncc === CC_ASCII_LETTER || ncc === CC_LETTER_CONT) rightBad = true;
            else if (candEnd + 1 < n && DECIMAL_JOINERS.has(cps[candEnd]) && classes[candEnd + 1] === CC_DIGIT) rightBad = true;
            else if (candEnd + 1 < n && cps[candEnd] === 32 && classes[candEnd + 1] === CC_DIGIT) {
              if (!hasTrailingUnitTime(candEnd, doc, unitStarts)) rightBad = true;
            }
          }
          if (!rightBad) {
            let codeDigits = "";
            for (let k = i; k < candEnd; k++) if (classes[k] === CC_DIGIT) codeDigits += String.fromCharCode(cps[k]);
            const u16s = doc.u16Start[i], u16e = doc.u16End[candEnd - 1];
            candidates.push({
              code: codeDigits,
              rawCode: doc.sourceText.slice(u16s, u16e),
              startCp: i, endCp: candEnd,
              srcStart: doc.srcStart[i], srcEnd: doc.srcEnd[candEnd - 1],
              u16Start: u16s, u16End: u16e,
              isGrouped, isAlphanumeric: false, brandPrefix,
              alphaRandomness: 0, isAlphaNoise: false,
            });
            claimedUntil = candEnd;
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
      if (rightOk) {
        let compactL = "";
        let hasL = false, hasD = false;
        for (let k = i; k < candEnd; k++) {
          const c = cps[k];
          if (c === 45) continue;
          if (c >= 97 && c <= 122) hasL = true;
          else if (c >= 48 && c <= 57) hasD = true;
          compactL += String.fromCharCode(c);
        }
        if (compactL.length >= 5 && compactL.length <= 8 && hasL && hasD) {
          const [randScore, isNoise] = scoreAlphanumericShape(doc, i, candEnd, compactL);
          const u16s = doc.u16Start[i], u16e = doc.u16End[candEnd - 1];
          let upper = "";
          for (let k = 0; k < compactL.length; k++) {
            const c = compactL.charCodeAt(k);
            upper += c >= 97 && c <= 122 ? String.fromCharCode(c - 32) : compactL[k];
          }
          candidates.push({
            code: upper,
            rawCode: doc.sourceText.slice(u16s, u16e),
            startCp: i, endCp: candEnd,
            srcStart: doc.srcStart[i], srcEnd: doc.srcEnd[candEnd - 1],
            u16Start: u16s, u16End: u16e,
            isGrouped, isAlphanumeric: true, brandPrefix: null,
            alphaRandomness: isNoise ? 0 : randScore,
            isAlphaNoise: isNoise,
          });
          claimedUntil = candEnd;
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
