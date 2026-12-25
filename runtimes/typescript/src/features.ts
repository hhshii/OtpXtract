// Two-pass hard vetoes and 48-dim u8 closeness feature extraction (bit-exact mirror of Python reference).

import {
  CanonDoc,
  STYLE_BOLD,
  STYLE_CENTERED,
  STYLE_CODE_TAG,
  STYLE_IN_LINK,
  STYLE_ISOLATED_BLOCK,
  STYLE_LARGE_FONT,
} from "./canon.js";
import {
  CAT_ALTERNATIVE,
  CAT_APPROVAL,
  CAT_AUTH_PURPOSE,
  CAT_CHANGE_CONTACT,
  CAT_COPULA,
  CAT_DESTINATION,
  CAT_DISTRACTION,
  CAT_EXPIRY,
  CAT_INPUT_ACTION,
  CAT_LIST_INTRO,
  CAT_OTHER_PURPOSE,
  CAT_PASSIVE_STATUS,
  CAT_REF_AFTER,
  CAT_REF_BEFORE,
  CAT_SECRECY,
  CAT_SHORT_LABEL,
  CAT_STRONG_LABEL,
  CAT_UNIT_TIME,
  CAT_WEAK_LABEL,
  CC_CLAUSE_HARD,
  CC_COLON,
  CC_CURRENCY,
  CC_NEWLINE,
  CC_SPACE,
  FEATURE_COUNT,
} from "./model.js";
import { Candidate, LexiconHit, WebOtpMatch, isInUrlOrEmailOrMustache } from "./scanner.js";

export const VETO_IN_URL = 1 << 0;
export const VETO_DESTINATION = 1 << 1;
export const VETO_CURRENCY = 1 << 2;
export const VETO_REF_DIRECT = 1 << 3;
export const VETO_OTHER_PURPOSE = 1 << 4;
export const VETO_DATE_PHONE = 1 << 5;
export const VETO_LIST_MEMBER = 1 << 6;
export const VETO_ALPHANUM_NOISE = 1 << 7;
export const VETO_WEBOTP_CONFLICT = 1 << 8;

export const VETO_NAMES: ReadonlyArray<[number, string]> = [
  [VETO_IN_URL, "in_url"],
  [VETO_DESTINATION, "destination"],
  [VETO_CURRENCY, "currency"],
  [VETO_REF_DIRECT, "ref_direct"],
  [VETO_OTHER_PURPOSE, "other_purpose"],
  [VETO_DATE_PHONE, "date_phone"],
  [VETO_LIST_MEMBER, "list_member"],
  [VETO_ALPHANUM_NOISE, "alphanum_noise"],
  [VETO_WEBOTP_CONFLICT, "webotp_conflict"],
];

export const F_DIGIT_LEN = 0;
export const F_IS_SIX_DIGITS = 1;
export const F_IS_GROUPED = 2;
export const F_CANDIDATE_COUNT = 3;
export const F_IS_REPEATED = 4;
export const F_IS_WEBOTP = 5;
export const F_HAS_BRAND_PREFIX = 6;
export const F_IS_FIRST_CLAUSE = 7;

export const F_SAME_STRONG_L = 8;
export const F_SAME_STRONG_R = 9;
export const F_SAME_STRONG_LR = 10;
export const F_SAME_SHORT_L = 11;
export const F_SAME_SHORT_R = 12;
export const F_SAME_WEAK_L = 13;
export const F_SAME_WEAK_R = 14;
export const F_SAME_AUTH_L = 15;
export const F_SAME_AUTH_R = 16;
export const F_SAME_ACTION_L = 17;
export const F_SAME_ACTION_R = 18;
export const F_SAME_EXPIRY_L = 19;
export const F_SAME_EXPIRY_R = 20;
export const F_SAME_SECRECY_L = 21;
export const F_SAME_SECRECY_R = 22;
export const F_SAME_REF_BEFORE_L = 23;
export const F_SAME_REF_AFTER_R = 24;
export const F_SAME_OTHER_PURPOSE_LR = 25;
export const F_SAME_DESTINATION_L = 26;
export const F_SAME_PASSIVE_LR = 27;
export const F_SAME_DISTRACTION_LR = 28;
export const F_SAME_CHANGE_CONTACT_L = 29;
export const F_SAME_APPROVAL_R = 30;
export const F_SAME_COPULA_L = 31;

export const F_CROSS_STRONG = 32;
export const F_CROSS_AUTH = 33;
export const F_CROSS_EXPIRY = 34;
export const F_CROSS_SECRECY = 35;
export const F_CROSS_PASSIVE = 36;
export const F_CROSS_OTHER_PURPOSE = 37;

export const F_HAS_BRACKET_LABEL_R = 38;
export const F_HAS_IMM_CONNECTOR_L = 39;
export const F_CROSS_REF_LABEL_L = 40;
export const F_IS_ALTERNATIVE = 41;
export const F_IS_VETOED = 42;

export const F_IS_ALPHANUMERIC = 43;
export const F_ALPHA_RANDOMNESS = 44;
export const F_HTML_PROMINENCE = 45;
export const F_HTML_IN_LINK = 46;
export const F_IS_SENDER_HEADER = 47;

function isPureSep(cp: number): boolean {
  return (
    cp === 32 || cp === 9 || cp === 10 || cp === 40 || cp === 91 || cp === 34 || cp === 39 ||
    cp === 35 || cp === 61 || cp === 45 || cp === 58 ||
    cp === 0x2014 || cp === 0x3010 || cp === 0x300c || cp === 0x300e || cp === 0xff1a
  );
}

function widthDist(doc: CanonDoc, a: number, b: number): number {
  return b <= a ? 0 : doc.prefixWidth[b] - doc.prefixWidth[a];
}

function closeness(wDist: number, maxWidth: number): number {
  if (wDist < 0 || wDist > maxWidth) return 0;
  return 255 - (wDist > 254 ? 254 : wDist);
}

function allPureSep(doc: CanonDoc, s: number, e: number): boolean {
  const cps = doc.cps;
  for (let k = s; k < e; k++) if (!isPureSep(cps[k])) return false;
  return true;
}

function clauseDelimKind(doc: CanonDoc, pos: number): number {
  const cc = doc.classes[pos];
  if (cc === CC_CLAUSE_HARD) return 1;
  if (cc === CC_COLON) return 2;
  if (cc === CC_NEWLINE) return 3;
  if (doc.cps[pos] === 46) {
    if (pos + 1 >= doc.cps.length) return 1;
    const nxt = doc.cps[pos + 1];
    if (
      nxt === 32 || nxt === 0x0a || nxt === 41 || nxt === 93 || nxt === 34 || nxt === 39 ||
      nxt === 0x3011 || nxt === 0x300d || nxt === 0x300f
    ) return 1;
  }
  return 0;
}

function computeLeftClauseStart(doc: CanonDoc, prevBound: number, candStart: number, maxW: number): number {
  const targetPw = doc.prefixWidth[candStart] - maxW;
  let minLeft = candStart;
  while (minLeft > prevBound && doc.prefixWidth[minLeft] > targetPw) minLeft--;
  let clauseStart = minLeft;
  for (let p = minLeft; p < candStart; p++) {
    const kind = clauseDelimKind(doc, p);
    if (kind === 1) clauseStart = p + 1;
    else if (kind === 2) {
      if (!allPureSep(doc, p + 1, candStart)) clauseStart = p + 1;
    } else if (kind === 3) {
      const prevNl = p > minLeft && doc.classes[p - 1] === CC_NEWLINE;
      const nextNl = p + 1 < candStart && doc.classes[p + 1] === CC_NEWLINE;
      if (prevNl || nextNl || !allPureSep(doc, p + 1, candStart)) clauseStart = p + 1;
    }
  }
  return clauseStart;
}

function computeRightClauseEnd(doc: CanonDoc, candEnd: number, nextBound: number, maxW: number): number {
  const targetPw = doc.prefixWidth[candEnd] + maxW;
  let p = candEnd;
  while (p < nextBound && doc.prefixWidth[p] < targetPw) {
    if (clauseDelimKind(doc, p) !== 0) return p;
    p++;
  }
  return p;
}

function computeCrossLeftStart(doc: CanonDoc, prevBound: number, candStart: number, maxW: number): number {
  const targetPw = doc.prefixWidth[candStart] - maxW;
  let minLeft = candStart;
  while (minLeft > prevBound && doc.prefixWidth[minLeft] > targetPw) minLeft--;
  let crossStart = minLeft;
  let p = minLeft;
  while (p < candStart) {
    if (doc.classes[p] === CC_NEWLINE) {
      let q = p + 1;
      while (q < candStart && doc.classes[q] === CC_SPACE) q++;
      if (q < candStart && doc.classes[q] === CC_NEWLINE) {
        crossStart = q + 1;
        p = q + 1;
        continue;
      }
    }
    p++;
  }
  return crossStart;
}

function computeCrossRightEnd(doc: CanonDoc, candEnd: number, nextBound: number, maxW: number): number {
  const targetPw = doc.prefixWidth[candEnd] + maxW;
  let p = candEnd;
  while (p < nextBound && doc.prefixWidth[p] < targetPw) {
    if (doc.classes[p] === CC_NEWLINE) {
      let q = p + 1;
      while (q < nextBound && doc.classes[q] === CC_SPACE) q++;
      if (q < nextBound && doc.classes[q] === CC_NEWLINE) return p;
    }
    p++;
  }
  return p;
}

function isConnectorBetween(doc: CanonDoc, s: number, e: number, copulaSpans: Array<[number, number]>): boolean {
  const cps = doc.cps;
  while (s < e && isPureSep(cps[s])) s++;
  while (e > s && isPureSep(cps[e - 1])) e--;
  if (s >= e) return true;
  for (let i = 0; i < copulaSpans.length; i++) {
    if (copulaSpans[i][0] === s && copulaSpans[i][1] === e) return true;
  }
  return false;
}

function hasAssignmentCueLeft(doc: CanonDoc, leftLimit: number, candStart: number, copulaSpans: Array<[number, number]>): boolean {
  const cps = doc.cps;
  let e = candStart;
  while (e > leftLimit && (cps[e - 1] === 32 || cps[e - 1] === 10)) e--;
  if (e <= leftLimit) return false;
  const last = cps[e - 1];
  if (last === 58 || last === 0xff1a || last === 61 || last === 45 || last === 0x2014) return true;
  for (let i = 0; i < copulaSpans.length; i++) {
    if (copulaSpans[i][1] === e && copulaSpans[i][0] >= leftLimit) return true;
  }
  return false;
}

function isAlternativeBetween(doc: CanonDoc, s: number, e: number, altSpans: Array<[number, number]>): boolean {
  if (s >= e || e - s > 20) return false;
  const cps = doc.cps;
  while (s < e && (cps[s] === 32 || cps[s] === 0x0a)) s++;
  while (e > s && (cps[e - 1] === 32 || cps[e - 1] === 0x0a)) e--;
  if (s >= e) return false;
  if (e - s === 1 && (cps[s] === 44 || cps[s] === 0x3001 || cps[s] === 47)) return true;
  for (let i = 0; i < altSpans.length; i++) {
    if (altSpans[i][0] === s && altSpans[i][1] === e) return true;
  }
  return false;
}

function hasBracketedLabelRight(doc: CanonDoc, candEnd: number, nextBound: number, hits: LexiconHit[]): boolean {
  const cps = doc.cps;
  let p = candEnd;
  while (p < nextBound && cps[p] === 32) p++;
  if (p >= nextBound) return false;
  const openCp = cps[p];
  const closeCp = openCp === 40 ? 41 : openCp === 91 ? 93 : openCp === 0x3010 ? 0x3011 : -1;
  if (closeCp < 0) return false;
  const innerStart = p + 1;
  const limit = Math.min(nextBound, innerStart + 40);
  let innerEnd = -1;
  for (let q = innerStart; q < limit; q++) {
    if (cps[q] === closeCp) { innerEnd = q; break; }
    if (clauseDelimKind(doc, q) !== 0) return false;
  }
  if (innerEnd <= innerStart) return false;
  let hasStrong = false;
  for (const h of hits) {
    if (h.startCp < innerStart || h.endCp > innerEnd) continue;
    if (
      h.catId === CAT_SECRECY || h.catId === CAT_DISTRACTION || h.catId === CAT_OTHER_PURPOSE ||
      h.catId === CAT_REF_AFTER || h.catId === CAT_DESTINATION || h.catId === CAT_PASSIVE_STATUS
    ) return false;
    if (h.catId === CAT_STRONG_LABEL && innerEnd - h.endCp <= 3) hasStrong = true;
  }
  return hasStrong;
}

function hasTextDestinationPattern(
  doc: CanonDoc, clauseStart: number, candStart: number, candEnd: number, rightClauseEnd: number, hits: LexiconHit[],
): boolean {
  const cps = doc.cps;
  for (const h of hits) {
    if (h.catId !== CAT_DESTINATION) continue;
    if (h.startCp >= clauseStart && h.endCp <= candStart) {
      const gapW = widthDist(doc, h.endCp, candStart);
      if (gapW <= 2) return true;
      const tailS = Math.max(h.endCp, candStart - 10);
      let seg = "";
      for (let k = tailS; k < candStart; k++) if (cps[k] < 128) seg += String.fromCharCode(cps[k]);
      seg = seg.trim();
      if ((seg === "to" || seg.endsWith(" to") || seg.endsWith(":")) && gapW <= 36) return true;
      if (gapW <= 4 && candEnd < rightClauseEnd) {
        let rseg = "";
        const lim = Math.min(rightClauseEnd, candEnd + 8);
        for (let k = candEnd; k < lim; k++) if (cps[k] < 128) rseg += String.fromCharCode(cps[k]);
        rseg = rseg.trimStart();
        if (rseg.startsWith("to ") || rseg === "to") return true;
      }
    }
  }
  return false;
}

function isSenderHeaderCandidate(doc: CanonDoc, cand: Candidate, allCands: Candidate[]): boolean {
  if (allCands.length < 2 || cand.isAlphanumeric || cand.startCp > 2) return false;
  if (cand.code.length < 4 || cand.code.length > 6) return false;
  const n = doc.cps.length;
  let p = cand.endCp;
  while (p < n && doc.classes[p] === CC_SPACE) p++;
  return p + 1 < n && doc.classes[p] === CC_NEWLINE && doc.classes[p + 1] === CC_NEWLINE;
}

export function computeVetoesAndFeatures(
  doc: CanonDoc,
  candidates: Candidate[],
  hits: LexiconHit[],
  webMatches: WebOtpMatch[],
  sameClauseMaxW = 80,
  crossClauseMaxW = 160,
): { vetoes: Int32Array; features: Uint8Array[] } {
  const candCount = candidates.length;
  if (candCount === 0) return { vetoes: new Int32Array(0), features: [] };

  const n = doc.cps.length;
  const copulaSpans: Array<[number, number]> = [];
  const altSpans: Array<[number, number]> = [];
  for (const h of hits) {
    if (h.catId === CAT_COPULA) copulaSpans.push([h.startCp, h.endCp]);
    else if (h.catId === CAT_ALTERNATIVE) altSpans.push([h.startCp, h.endCp]);
  }
  const webCodes = webMatches.length > 0 ? new Set(webMatches.map((w) => w.code)) : null;

  const leftStarts = new Int32Array(candCount);
  const rightEnds = new Int32Array(candCount);
  const crossLefts = new Int32Array(candCount);
  const crossRights = new Int32Array(candCount);

  for (let idx = 0; idx < candCount; idx++) {
    const c = candidates[idx];
    const pb = idx > 0 ? candidates[idx - 1].endCp : 0;
    const nb = idx + 1 < candCount ? candidates[idx + 1].startCp : n;
    leftStarts[idx] = computeLeftClauseStart(doc, pb, c.startCp, sameClauseMaxW);
    rightEnds[idx] = computeRightClauseEnd(doc, c.endCp, nb, sameClauseMaxW);
    crossLefts[idx] = computeCrossLeftStart(doc, pb, c.startCp, crossClauseMaxW);
    crossRights[idx] = computeCrossRightEnd(doc, c.endCp, nb, crossClauseMaxW);
  }

  // Pass 1: Hard Vetoes
  const vetoes = new Int32Array(candCount);
  const isRefVetoed = new Uint8Array(candCount);

  for (let idx = 0; idx < candCount; idx++) {
    const cand = candidates[idx];
    let v = 0;
    if (cand.isAlphaNoise) v |= VETO_ALPHANUM_NOISE;
    if (isInUrlOrEmailOrMustache(cand.startCp, cand.endCp, doc)) v |= VETO_IN_URL;

    let p = cand.startCp - 1;
    while (p >= leftStarts[idx] && doc.classes[p] === CC_SPACE) p--;
    if (p >= leftStarts[idx] && doc.classes[p] === CC_CURRENCY) {
      v |= VETO_CURRENCY; isRefVetoed[idx] = 1;
    }

    if (hasTextDestinationPattern(doc, leftStarts[idx], cand.startCp, cand.endCp, rightEnds[idx], hits)) {
      v |= VETO_DESTINATION; isRefVetoed[idx] = 1;
    }

    for (const h of hits) {
      if (h.catId === CAT_REF_BEFORE && h.startCp >= leftStarts[idx] && h.endCp <= cand.startCp) {
        const gw = widthDist(doc, h.endCp, cand.startCp);
        if (gw <= 6 && allPureSep(doc, h.endCp, cand.startCp)) {
          v |= VETO_REF_DIRECT; isRefVetoed[idx] = 1;
        } else if (gw <= 8 && isConnectorBetween(doc, h.endCp, cand.startCp, copulaSpans)) {
          v |= VETO_REF_DIRECT; isRefVetoed[idx] = 1;
        }
      } else if ((h.catId === CAT_REF_AFTER || h.catId === CAT_UNIT_TIME) && h.startCp >= cand.endCp && h.endCp <= rightEnds[idx]) {
        const gw = widthDist(doc, cand.endCp, h.startCp);
        if (gw <= 4 && allPureSep(doc, cand.endCp, h.startCp)) {
          v |= VETO_REF_DIRECT; isRefVetoed[idx] = 1;
        }
      } else if (h.catId === CAT_OTHER_PURPOSE && h.startCp >= leftStarts[idx] && h.endCp <= rightEnds[idx]) {
        v |= VETO_OTHER_PURPOSE; isRefVetoed[idx] = 1;
      }
    }

    if (cand.endCp < rightEnds[idx] && doc.cps[cand.endCp] === 37) {
      v |= VETO_DATE_PHONE; isRefVetoed[idx] = 1;
    } else {
      for (let k = cand.endCp; k < rightEnds[idx]; k++) {
        if (doc.cps[k] === 37) { v |= VETO_OTHER_PURPOSE; isRefVetoed[idx] = 1; break; }
      }
    }

    if (isSenderHeaderCandidate(doc, cand, candidates)) {
      v |= VETO_REF_DIRECT; isRefVetoed[idx] = 1;
    }
    if ((doc.styleBits[cand.startCp] & STYLE_IN_LINK) !== 0) {
      v |= VETO_IN_URL;
    }
    vetoes[idx] = v;
  }

  // List detection & reference veto inheritance
  let runStart = 0;
  while (runStart < candCount) {
    let runEnd = runStart;
    while (runEnd + 1 < candCount && isAlternativeBetween(doc, candidates[runEnd].endCp, candidates[runEnd + 1].startCp, altSpans)) {
      runEnd++;
    }
    const runLen = runEnd - runStart + 1;
    if (runLen >= 3) {
      const distinct = new Set<string>();
      for (let k = runStart; k <= runEnd; k++) distinct.add(candidates[k].code);
      if (distinct.size >= 3) {
        for (let k = runStart; k <= runEnd; k++) vetoes[k] |= VETO_LIST_MEMBER;
      }
    } else if (runLen === 2) {
      if (isRefVetoed[runStart] !== 0 && candidates[runStart].isAlphanumeric === candidates[runEnd].isAlphanumeric) {
        const c2 = candidates[runEnd];
        const r2End = rightEnds[runEnd];
        let hasOwn = hasBracketedLabelRight(doc, c2.endCp, runEnd + 1 < candCount ? candidates[runEnd + 1].startCp : n, hits);
        if (!hasOwn) {
          for (const h of hits) {
            if ((h.catId === CAT_STRONG_LABEL || h.catId === CAT_SHORT_LABEL) && h.startCp >= c2.endCp && h.endCp <= r2End) {
              hasOwn = true; break;
            }
          }
        }
        if (!hasOwn) {
          vetoes[runEnd] |= VETO_LIST_MEMBER;
          isRefVetoed[runEnd] = 1;
        }
      }
    }
    runStart = runEnd + 1;
  }

  let hasListIntro = false;
  for (const h of hits) if (h.catId === CAT_LIST_INTRO) { hasListIntro = true; break; }
  if (hasListIntro) {
    const uniq = new Set(candidates.map((c) => c.code));
    if (uniq.size >= 2) {
      for (let idx = 0; idx < candCount; idx++) vetoes[idx] |= VETO_LIST_MEMBER;
    }
  }

  // Pass 2: 48-dim u8 features
  let valueCounts: Map<string, number> | null = null;
  if (candCount > 1) {
    valueCounts = new Map<string, number>();
    for (const c of candidates) valueCounts.set(c.code, (valueCounts.get(c.code) ?? 0) + 1);
  }

  const isTldHit = (h: LexiconHit): boolean =>
    h.startCp >= 2 && doc.cps[h.startCp - 1] === 46 &&
    ((doc.cps[h.startCp - 2] >= 97 && doc.cps[h.startCp - 2] <= 122) || (doc.cps[h.startCp - 2] >= 48 && doc.cps[h.startCp - 2] <= 57));

  const hasDigitBetween = (a: number, b: number): boolean => {
    for (let k = a; k < b; k++) if (doc.cps[k] >= 48 && doc.cps[k] <= 57) return true;
    return false;
  };

  const allFeatures: Uint8Array[] = [];

  for (let idx = 0; idx < candCount; idx++) {
    const cand = candidates[idx];
    const f = new Uint8Array(FEATURE_COUNT);
    const ls = leftStarts[idx];
    const re = rightEnds[idx];
    const cls = crossLefts[idx];
    const cre = crossRights[idx];

    f[F_DIGIT_LEN] = Math.min(255, cand.code.length);
    f[F_IS_SIX_DIGITS] = !cand.isAlphanumeric && cand.code.length === 6 ? 1 : 0;
    f[F_IS_GROUPED] = cand.isGrouped ? 1 : 0;
    f[F_CANDIDATE_COUNT] = Math.min(8, candCount);
    f[F_IS_REPEATED] = valueCounts !== null && (valueCounts.get(cand.code) ?? 0) > 1 ? 1 : 0;
    f[F_IS_WEBOTP] = webCodes !== null && webCodes.has(cand.code) ? 1 : 0;
    f[F_HAS_BRAND_PREFIX] = cand.brandPrefix !== null ? 1 : 0;
    f[F_IS_FIRST_CLAUSE] = ls === 0 ? 1 : 0;

    let maxLeftBlockerEnd = -1;
    let minRightBlockerStart = n + 1;
    let hasCrossLeftPassive = false;

    for (const h of hits) {
      if (h.catId === CAT_DISTRACTION && isTldHit(h)) continue;
      if (h.startCp >= ls && h.endCp <= cand.startCp) {
        if (h.catId === CAT_REF_BEFORE || h.catId === CAT_DESTINATION || h.catId === CAT_OTHER_PURPOSE || h.catId === CAT_DISTRACTION) {
          if (h.endCp > maxLeftBlockerEnd) maxLeftBlockerEnd = h.endCp;
        }
      } else if (h.startCp >= cand.endCp && h.endCp <= re) {
        if (
          h.catId === CAT_SECRECY || h.catId === CAT_DISTRACTION || h.catId === CAT_REF_AFTER ||
          h.catId === CAT_OTHER_PURPOSE || h.catId === CAT_DESTINATION || h.catId === CAT_UNIT_TIME
        ) {
          if ((h.catId === CAT_REF_AFTER || h.catId === CAT_DISTRACTION || h.catId === CAT_UNIT_TIME) && hasDigitBetween(cand.endCp, h.startCp)) {
            continue;
          }
          if (h.startCp < minRightBlockerStart) minRightBlockerStart = h.startCp;
        }
      } else if (h.startCp >= cls && h.endCp <= ls) {
        if (h.catId === CAT_PASSIVE_STATUS) hasCrossLeftPassive = true;
      }
    }

    let hasImmConn = false;

    for (const h of hits) {
      const cat = h.catId;
      if (cat === CAT_DISTRACTION && isTldHit(h)) continue;

      if (h.startCp >= ls && h.endCp <= cand.startCp) {
        const cl = closeness(widthDist(doc, h.endCp, cand.startCp), sameClauseMaxW);
        if (cat === CAT_STRONG_LABEL) {
          if (h.endCp > maxLeftBlockerEnd) {
            if (cl > f[F_SAME_STRONG_L]) f[F_SAME_STRONG_L] = cl;
            if (!hasImmConn && isConnectorBetween(doc, h.endCp, cand.startCp, copulaSpans)) hasImmConn = true;
          }
        } else if (cat === CAT_SHORT_LABEL) {
          if (h.endCp > maxLeftBlockerEnd) {
            if (cl > f[F_SAME_SHORT_L]) f[F_SAME_SHORT_L] = cl;
            if (!hasImmConn && isConnectorBetween(doc, h.endCp, cand.startCp, copulaSpans)) hasImmConn = true;
          }
        } else if (cat === CAT_WEAK_LABEL) {
          if (h.endCp > maxLeftBlockerEnd) {
            if (cl > f[F_SAME_WEAK_L]) f[F_SAME_WEAK_L] = cl;
            if (!hasImmConn && isConnectorBetween(doc, h.endCp, cand.startCp, copulaSpans)) hasImmConn = true;
          }
        } else if (cat === CAT_AUTH_PURPOSE) {
          if (h.endCp > maxLeftBlockerEnd && cl > f[F_SAME_AUTH_L]) f[F_SAME_AUTH_L] = cl;
        } else if (cat === CAT_INPUT_ACTION) {
          if (cl > f[F_SAME_ACTION_L]) f[F_SAME_ACTION_L] = cl;
        } else if (cat === CAT_EXPIRY) {
          if (cl > f[F_SAME_EXPIRY_L]) f[F_SAME_EXPIRY_L] = cl;
        } else if (cat === CAT_SECRECY) {
          if (cl > f[F_SAME_SECRECY_L]) f[F_SAME_SECRECY_L] = cl;
        } else if (cat === CAT_REF_BEFORE) {
          if (cl > f[F_SAME_REF_BEFORE_L]) f[F_SAME_REF_BEFORE_L] = cl;
        } else if (cat === CAT_OTHER_PURPOSE) {
          if (cl > f[F_SAME_OTHER_PURPOSE_LR]) f[F_SAME_OTHER_PURPOSE_LR] = cl;
        } else if (cat === CAT_DESTINATION) {
          if (cl > f[F_SAME_DESTINATION_L]) f[F_SAME_DESTINATION_L] = cl;
        } else if (cat === CAT_PASSIVE_STATUS) {
          if (cl > f[F_SAME_PASSIVE_LR]) f[F_SAME_PASSIVE_LR] = cl;
        } else if (cat === CAT_DISTRACTION) {
          if (cl > f[F_SAME_DISTRACTION_LR]) f[F_SAME_DISTRACTION_LR] = cl;
        } else if (cat === CAT_CHANGE_CONTACT) {
          if (cl > f[F_SAME_CHANGE_CONTACT_L]) f[F_SAME_CHANGE_CONTACT_L] = cl;
        } else if (cat === CAT_COPULA) {
          if (cl > f[F_SAME_COPULA_L]) f[F_SAME_COPULA_L] = cl;
        }
      } else if (h.startCp >= cand.endCp && h.endCp <= re) {
        const wdist = widthDist(doc, cand.endCp, h.startCp);
        const cl = closeness(wdist, sameClauseMaxW);
        if (cat === CAT_STRONG_LABEL) {
          if (h.endCp <= minRightBlockerStart && cl > f[F_SAME_STRONG_R]) f[F_SAME_STRONG_R] = cl;
        } else if (cat === CAT_SHORT_LABEL) {
          if (h.endCp <= minRightBlockerStart && cl > f[F_SAME_SHORT_R]) f[F_SAME_SHORT_R] = cl;
        } else if (cat === CAT_WEAK_LABEL) {
          if (h.endCp <= minRightBlockerStart && cl > f[F_SAME_WEAK_R]) f[F_SAME_WEAK_R] = cl;
        } else if (cat === CAT_AUTH_PURPOSE) {
          if (h.endCp <= minRightBlockerStart && cl > f[F_SAME_AUTH_R]) f[F_SAME_AUTH_R] = cl;
        } else if (cat === CAT_INPUT_ACTION) {
          if (cl > f[F_SAME_ACTION_R]) f[F_SAME_ACTION_R] = cl;
        } else if (cat === CAT_EXPIRY) {
          if (cl > f[F_SAME_EXPIRY_R]) f[F_SAME_EXPIRY_R] = cl;
        } else if (cat === CAT_SECRECY) {
          if (cl > f[F_SAME_SECRECY_R]) f[F_SAME_SECRECY_R] = cl;
        } else if (cat === CAT_REF_AFTER) {
          if (wdist <= 4 && !hasDigitBetween(cand.endCp, h.startCp) && cl > f[F_SAME_REF_AFTER_R]) f[F_SAME_REF_AFTER_R] = cl;
        } else if (cat === CAT_OTHER_PURPOSE) {
          if (cl > f[F_SAME_OTHER_PURPOSE_LR]) f[F_SAME_OTHER_PURPOSE_LR] = cl;
        } else if (cat === CAT_PASSIVE_STATUS) {
          if (cl > f[F_SAME_PASSIVE_LR]) f[F_SAME_PASSIVE_LR] = cl;
        } else if (cat === CAT_DISTRACTION) {
          if (!hasDigitBetween(cand.endCp, h.startCp) && cl > f[F_SAME_DISTRACTION_LR]) f[F_SAME_DISTRACTION_LR] = cl;
        } else if (cat === CAT_APPROVAL) {
          if (cl > f[F_SAME_APPROVAL_R]) f[F_SAME_APPROVAL_R] = cl;
        }
      } else if (h.startCp >= cls && h.endCp <= ls) {
        const cl = closeness(widthDist(doc, h.endCp, cand.startCp), crossClauseMaxW);
        if (cat === CAT_STRONG_LABEL && cl > f[F_CROSS_STRONG]) f[F_CROSS_STRONG] = cl;
        else if (cat === CAT_AUTH_PURPOSE && !hasCrossLeftPassive && cl > f[F_CROSS_AUTH]) f[F_CROSS_AUTH] = cl;
        else if (cat === CAT_EXPIRY && cl > f[F_CROSS_EXPIRY]) f[F_CROSS_EXPIRY] = cl;
        else if (cat === CAT_SECRECY && cl > f[F_CROSS_SECRECY]) f[F_CROSS_SECRECY] = cl;
        else if (cat === CAT_PASSIVE_STATUS && cl > f[F_CROSS_PASSIVE]) f[F_CROSS_PASSIVE] = cl;
        else if (cat === CAT_OTHER_PURPOSE && cl > f[F_CROSS_OTHER_PURPOSE]) f[F_CROSS_OTHER_PURPOSE] = cl;
      } else if (h.startCp >= re && h.endCp <= cre) {
        const cl = closeness(widthDist(doc, cand.endCp, h.startCp), crossClauseMaxW);
        if (cat === CAT_STRONG_LABEL && cl > f[F_CROSS_STRONG]) f[F_CROSS_STRONG] = cl;
        else if (cat === CAT_AUTH_PURPOSE && cl > f[F_CROSS_AUTH]) f[F_CROSS_AUTH] = cl;
        else if (cat === CAT_EXPIRY && cl > f[F_CROSS_EXPIRY]) f[F_CROSS_EXPIRY] = cl;
        else if (cat === CAT_SECRECY && cl > f[F_CROSS_SECRECY]) f[F_CROSS_SECRECY] = cl;
        else if (cat === CAT_PASSIVE_STATUS && cl > f[F_CROSS_PASSIVE]) f[F_CROSS_PASSIVE] = cl;
        else if (cat === CAT_OTHER_PURPOSE && cl > f[F_CROSS_OTHER_PURPOSE]) f[F_CROSS_OTHER_PURPOSE] = cl;
      }
    }

    f[F_SAME_STRONG_LR] = Math.max(f[F_SAME_STRONG_L], f[F_SAME_STRONG_R]);

    const nb = idx + 1 < candCount ? candidates[idx + 1].startCp : n;
    f[F_HAS_BRACKET_LABEL_R] = hasBracketedLabelRight(doc, cand.endCp, nb, hits) ? 1 : 0;
    f[F_HAS_IMM_CONNECTOR_L] = hasImmConn ? 1 : 0;

    if (
      idx > 0 && vetoes[idx] === 0 && isRefVetoed[idx - 1] !== 0 &&
      hasAssignmentCueLeft(doc, candidates[idx - 1].endCp, cand.startCp, copulaSpans)
    ) {
      let noHard = true;
      for (let k = candidates[idx - 1].endCp; k < cand.startCp; k++) {
        if (clauseDelimKind(doc, k) === 1) { noHard = false; break; }
      }
      if (noHard) {
        const pp = idx >= 2 ? candidates[idx - 2].endCp : 0;
        const extLs = computeLeftClauseStart(doc, pp, candidates[idx - 1].startCp, sameClauseMaxW);
        let bestCr = 0;
        for (const h of hits) {
          if (h.catId === CAT_STRONG_LABEL && h.startCp >= extLs && h.endCp <= candidates[idx - 1].startCp) {
            const cl = closeness(widthDist(doc, h.endCp, cand.startCp), sameClauseMaxW);
            if (cl > bestCr) bestCr = cl;
          }
        }
        f[F_CROSS_REF_LABEL_L] = bestCr;
        if (bestCr > f[F_SAME_STRONG_LR]) f[F_SAME_STRONG_LR] = bestCr;
      }
    }

    let isAlt = false;
    if (idx > 0 && isRefVetoed[idx - 1] === 0 && candidates[idx - 1].code !== cand.code) {
      if (isAlternativeBetween(doc, candidates[idx - 1].endCp, cand.startCp, altSpans)) isAlt = true;
    }
    if (!isAlt && idx + 1 < candCount && isRefVetoed[idx + 1] === 0 && candidates[idx + 1].code !== cand.code) {
      if (isAlternativeBetween(doc, cand.endCp, candidates[idx + 1].startCp, altSpans)) isAlt = true;
    }
    f[F_IS_ALTERNATIVE] = isAlt ? 1 : 0;
    f[F_IS_VETOED] = vetoes[idx] !== 0 ? 1 : 0;

    f[F_IS_ALPHANUMERIC] = cand.isAlphanumeric ? 1 : 0;
    f[F_ALPHA_RANDOMNESS] = cand.alphaRandomness;

    const stBits = doc.styleBits[cand.startCp];
    let prom = 0;
    if ((stBits & STYLE_BOLD) !== 0) prom += 40;
    if ((stBits & STYLE_LARGE_FONT) !== 0) prom += 60;
    if ((stBits & STYLE_CENTERED) !== 0) prom += 40;
    if ((stBits & STYLE_ISOLATED_BLOCK) !== 0) prom += 50;
    if ((stBits & STYLE_CODE_TAG) !== 0) prom += 40;
    f[F_HTML_PROMINENCE] = Math.min(255, prom);
    f[F_HTML_IN_LINK] = (stBits & STYLE_IN_LINK) !== 0 ? 1 : 0;
    f[F_IS_SENDER_HEADER] = isSenderHeaderCandidate(doc, cand, candidates) ? 1 : 0;

    allFeatures.push(f);
  }

  return { vetoes, features: allFeatures };
}
