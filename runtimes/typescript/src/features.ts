// Two-pass hard vetoes and 48-dim u8 closeness feature extraction over flat HitBuffer (zero closures).

import { CanonDoc, STYLE_BOLD, STYLE_CENTERED, STYLE_CODE_TAG, STYLE_ISOLATED_BLOCK, STYLE_LARGE_FONT } from "./canon.js";
import {
  CAT_ALTERNATIVE, CAT_AUTH_PURPOSE, CAT_COPULA, CAT_DESTINATION, CAT_DISTRACTION, CAT_LIST_INTRO,
  CAT_OTHER_PURPOSE, CAT_PASSIVE_STATUS, CAT_REF_AFTER, CAT_REF_BEFORE, CAT_SECRECY,
  CAT_SHORT_LABEL, CAT_STRONG_LABEL, CAT_UNIT_TIME, CAT_WEAK_LABEL,
  CC_CLAUSE_HARD, CC_COLON, CC_CURRENCY, CC_NEWLINE, CC_SPACE, FEATURE_COUNT,
} from "./model.js";
import { Candidate, HitBuffer, WebOtpMatch, inLink, isInUrlOrEmailOrMustache } from "./scanner.js";

export const VETO_IN_URL = 1, VETO_DESTINATION = 2, VETO_CURRENCY = 4, VETO_REF_DIRECT = 8;
export const VETO_OTHER_PURPOSE = 16, VETO_DATE_PHONE = 32, VETO_LIST_MEMBER = 64, VETO_ALPHANUM_NOISE = 128, VETO_WEBOTP_CONFLICT = 256;

export const VETO_NAMES: ReadonlyArray<[number, string]> = [
  [VETO_IN_URL, "in_url"], [VETO_DESTINATION, "destination"], [VETO_CURRENCY, "currency"],
  [VETO_REF_DIRECT, "ref_direct"], [VETO_OTHER_PURPOSE, "other_purpose"], [VETO_DATE_PHONE, "date_phone"],
  [VETO_LIST_MEMBER, "list_member"], [VETO_ALPHANUM_NOISE, "alphanum_noise"], [VETO_WEBOTP_CONFLICT, "webotp_conflict"],
];

export const F_DIGIT_LEN = 0, F_IS_SIX_DIGITS = 1, F_IS_GROUPED = 2, F_CANDIDATE_COUNT = 3;
export const F_IS_REPEATED = 4, F_IS_WEBOTP = 5, F_HAS_BRAND_PREFIX = 6, F_IS_FIRST_CLAUSE = 7;
export const F_SAME_STRONG_L = 8, F_SAME_STRONG_R = 9, F_SAME_STRONG_LR = 10;
export const F_SAME_SHORT_L = 11, F_SAME_SHORT_R = 12, F_SAME_WEAK_L = 13, F_SAME_WEAK_R = 14;
export const F_SAME_AUTH_L = 15, F_SAME_AUTH_R = 16, F_SAME_CHANGE_CONTACT_L = 29;
export const F_CROSS_STRONG = 32, F_CROSS_AUTH = 33, F_HAS_BRACKET_LABEL_R = 38, F_HAS_IMM_CONNECTOR_L = 39;
export const F_CROSS_REF_LABEL_L = 40, F_IS_ALTERNATIVE = 41, F_IS_VETOED = 42, F_IS_ALPHANUMERIC = 43;
export const F_ALPHA_RANDOMNESS = 44, F_HTML_PROMINENCE = 45, F_HTML_IN_LINK = 46, F_IS_SENDER_HEADER = 47;

const PROX_L = new Int8Array([8, 11, 13, 15, 17, 19, 21, 23, -1, 25, 26, 27, 28, -1, 31, -1, -1, 29, -1]);
const PROX_R = new Int8Array([9, 12, 14, 16, 18, 20, 22, -1, 24, 25, -1, 27, 28, -1, -1, -1, -1, -1, 30]);
const PROX_C = new Int8Array([32, -1, -1, 33, -1, 34, 35, -1, -1, 37, -1, 36, -1, -1, -1, -1, -1, -1, -1]);

const VETO_CAT_MASK = (1 << CAT_REF_BEFORE) | (1 << CAT_REF_AFTER) | (1 << CAT_UNIT_TIME) | (1 << CAT_OTHER_PURPOSE);
const BLOCKER_CAT_MASK = (1 << CAT_REF_BEFORE) | (1 << CAT_DESTINATION) | (1 << CAT_OTHER_PURPOSE) |
  (1 << CAT_DISTRACTION) | (1 << CAT_SECRECY) | (1 << CAT_REF_AFTER) | (1 << CAT_UNIT_TIME) | (1 << CAT_PASSIVE_STATUS);
const LEFT_BLOCK_MASK = (1 << CAT_REF_BEFORE) | (1 << CAT_DESTINATION) | (1 << CAT_OTHER_PURPOSE) | (1 << CAT_DISTRACTION);
const RIGHT_BLOCK_MASK = (1 << CAT_SECRECY) | (1 << CAT_DISTRACTION) | (1 << CAT_REF_AFTER) | (1 << CAT_OTHER_PURPOSE) | (1 << CAT_DESTINATION) | (1 << CAT_UNIT_TIME);
const BRACKET_BAD_MASK = (1 << CAT_SECRECY) | (1 << CAT_DISTRACTION) | (1 << CAT_OTHER_PURPOSE) | (1 << CAT_REF_AFTER) | (1 << CAT_DESTINATION) | (1 << CAT_PASSIVE_STATUS);

export interface FeatureScratch {
  leftStarts: Int32Array; rightEnds: Int32Array; vetoes: Int32Array; isRefVetoed: Uint8Array; row: Uint8Array;
}
export const allocateFeatureScratch = (): FeatureScratch => ({
  leftStarts: new Int32Array(17), rightEnds: new Int32Array(17),
  vetoes: new Int32Array(17), isRefVetoed: new Uint8Array(17), row: new Uint8Array(FEATURE_COUNT),
});

const isPureSep = (cp: number) =>
  cp === 32 || cp === 9 || cp === 10 || cp === 40 || cp === 91 || cp === 34 || cp === 39 ||
  cp === 35 || cp === 61 || cp === 45 || cp === 58 || cp === 0x2014 || cp === 0x3010 || cp === 0x300c || cp === 0x300e || cp === 0xff1a;
const widthDist = (doc: CanonDoc, a: number, b: number) => b <= a ? 0 : doc.unitWidth ? b - a : doc.prefixWidth[b] - doc.prefixWidth[a];
const closeness = (w: number, maxW: number) => w < 0 || w > maxW ? 0 : 255 - (w > 254 ? 254 : w);
const isTldHit = (cps: Int32Array, hs: number) => hs >= 2 && cps[hs - 1] === 46 && ((cps[hs - 2] >= 97 && cps[hs - 2] <= 122) || (cps[hs - 2] >= 48 && cps[hs - 2] <= 57));
function hasDigitBetween(cps: Int32Array, a: number, b: number): boolean {
  for (let k = a; k < b; k++) if (cps[k] >= 48 && cps[k] <= 57) return true;
  return false;
}

function clauseDelimKind(doc: CanonDoc, pos: number): number {
  const cc = doc.classes[pos];
  if (cc === CC_CLAUSE_HARD) return 1;
  if (cc === CC_COLON) return 2;
  if (cc === CC_NEWLINE) return 3;
  if (doc.cps[pos] === 46) {
    if (pos + 1 >= doc.len) return 1;
    const nxt = doc.cps[pos + 1];
    if (nxt === 32 || nxt === 10 || nxt === 41 || nxt === 93 || nxt === 34 || nxt === 39 || nxt === 0x3011 || nxt === 0x300d || nxt === 0x300f) return 1;
  }
  return 0;
}

function computeLeftClauseStart(doc: CanonDoc, prevBound: number, candStart: number, maxW: number): number {
  const unit = doc.unitWidth, target = unit ? candStart - maxW : doc.prefixWidth[candStart] - maxW;
  let pos = candStart, pure = true;
  while (pos > prevBound && (unit ? pos : doc.prefixWidth[pos]) > target) {
    pos--;
    const kind = clauseDelimKind(doc, pos);
    if (kind === 1 || (kind && !pure)) return pos + 1;
    if (kind === 3 && pos > prevBound && (unit ? pos : doc.prefixWidth[pos]) > target && doc.classes[pos - 1] === CC_NEWLINE) return pos + 1;
    if (pure && !isPureSep(doc.cps[pos])) pure = false;
  }
  return pos;
}

function computeRightClauseEnd(doc: CanonDoc, candEnd: number, nextBound: number, maxW: number): number {
  const unit = doc.unitWidth, target = unit ? candEnd + maxW : doc.prefixWidth[candEnd] + maxW;
  let p = candEnd;
  while (p < nextBound && (unit ? p : doc.prefixWidth[p]) < target) { if (clauseDelimKind(doc, p)) return p; p++; }
  return p;
}

export function computeCrossLeftStart(doc: CanonDoc, prevBound: number, candStart: number, maxW: number): number {
  let left = doc.unitWidth ? Math.max(prevBound, candStart - maxW) : candStart;
  if (!doc.unitWidth) { const target = doc.prefixWidth[candStart] - maxW; while (left > prevBound && doc.prefixWidth[left] > target) left--; }
  for (let p = left; p + 1 < candStart; p++) if (doc.classes[p] === CC_NEWLINE && doc.classes[p + 1] === CC_NEWLINE) { left = p + 2; p++; }
  return left;
}

export function computeCrossRightEnd(doc: CanonDoc, candEnd: number, nextBound: number, maxW: number): number {
  const unit = doc.unitWidth, target = unit ? candEnd + maxW : doc.prefixWidth[candEnd] + maxW;
  let p = candEnd;
  while (p < nextBound && (unit ? p : doc.prefixWidth[p]) < target) {
    if (doc.classes[p] === CC_NEWLINE && p + 1 < nextBound && doc.classes[p + 1] === CC_NEWLINE) break;
    p++;
  }
  return p;
}

function isConnectorBetween(doc: CanonDoc, s: number, e: number, hits: HitBuffer, hasCopula: boolean): boolean {
  const cps = doc.cps;
  while (s < e && isPureSep(cps[s])) s++;
  while (e > s && isPureSep(cps[e - 1])) e--;
  if (s >= e) return true;
  if (!hasCopula) return false;
  for (let i = 0; i < hits.len; i++) if (hits.cat[i] === CAT_COPULA && hits.start[i] === s && hits.end[i] === e) return true;
  return false;
}

function hasAssignmentCueLeft(doc: CanonDoc, leftLimit: number, candStart: number, hits: HitBuffer, hasCopula: boolean): boolean {
  const cps = doc.cps;
  let e = candStart;
  while (e > leftLimit && (cps[e - 1] === 32 || cps[e - 1] === 10)) e--;
  if (e <= leftLimit) return false;
  const last = cps[e - 1];
  if (last === 58 || last === 0xff1a || last === 61 || last === 45 || last === 0x2014) return true;
  if (!hasCopula) return false;
  for (let i = 0; i < hits.len; i++) if (hits.cat[i] === CAT_COPULA && hits.end[i] === e && hits.start[i] >= leftLimit) return true;
  return false;
}

function isAlternativeBetween(doc: CanonDoc, s: number, e: number, hits: HitBuffer, hasAlt: boolean): boolean {
  if (s >= e || e - s > 20) return false;
  const cps = doc.cps;
  while (s < e && (cps[s] === 32 || cps[s] === 10)) s++;
  while (e > s && (cps[e - 1] === 32 || cps[e - 1] === 10)) e--;
  if (s >= e) return false;
  if (e - s === 1 && (cps[s] === 44 || cps[s] === 0x3001 || cps[s] === 47)) return true;
  if (!hasAlt) return false;
  for (let i = 0; i < hits.len; i++) if (hits.cat[i] === CAT_ALTERNATIVE && hits.start[i] === s && hits.end[i] === e) return true;
  return false;
}

function hasBracketedLabelRight(doc: CanonDoc, candEnd: number, nextBound: number, hits: HitBuffer): boolean {
  if (!(hits.mask & (1 << CAT_STRONG_LABEL))) return false;
  const cps = doc.cps;
  let p = candEnd;
  while (p < nextBound && cps[p] === 32) p++;
  if (p >= nextBound) return false;
  const openCp = cps[p], closeCp = openCp === 40 ? 41 : openCp === 91 ? 93 : openCp === 0x3010 ? 0x3011 : -1;
  if (closeCp < 0) return false;
  const innerStart = p + 1, limit = Math.min(nextBound, innerStart + 40);
  let innerEnd = -1;
  for (let q = innerStart; q < limit; q++) {
    if (cps[q] === closeCp) { innerEnd = q; break; }
    if (clauseDelimKind(doc, q)) return false;
  }
  if (innerEnd <= innerStart) return false;
  let hasStrong = false;
  for (let i = 0; i < hits.len; i++) {
    if (hits.start[i] < innerStart || hits.end[i] > innerEnd) continue;
    const cid = hits.cat[i];
    if (BRACKET_BAD_MASK & (1 << cid)) return false;
    if (cid === CAT_STRONG_LABEL && innerEnd - hits.end[i] <= 3) hasStrong = true;
  }
  return hasStrong;
}

function hasTextDestinationPattern(doc: CanonDoc, clauseStart: number, candStart: number, candEnd: number, rightClauseEnd: number, hits: HitBuffer): boolean {
  const cps = doc.cps;
  for (let i = 0; i < hits.len; i++) {
    if (hits.cat[i] !== CAT_DESTINATION || hits.start[i] < clauseStart || hits.end[i] > candStart) continue;
    const gapW = widthDist(doc, hits.end[i], candStart);
    if (gapW <= 2) return true;
    let seg = "";
    for (let k = Math.max(hits.end[i], candStart - 10); k < candStart; k++) if (cps[k] < 128) seg += String.fromCharCode(cps[k]);
    seg = seg.trim();
    if ((seg === "to" || seg.endsWith(" to") || seg.endsWith(":")) && gapW <= 36) return true;
    if (gapW <= 4 && candEnd < rightClauseEnd) {
      let rseg = "";
      for (let k = candEnd, lim = Math.min(rightClauseEnd, candEnd + 8); k < lim; k++) if (cps[k] < 128) rseg += String.fromCharCode(cps[k]);
      rseg = rseg.trimStart();
      if (rseg.startsWith("to ") || rseg === "to") return true;
    }
  }
  return false;
}

function isSenderHeaderCandidate(doc: CanonDoc, cand: Candidate, candCount: number): boolean {
  if (candCount < 2 || cand.isAlphanumeric || cand.startCp > 2 || cand.code.length < 4 || cand.code.length > 6) return false;
  let p = cand.endCp;
  while (p < doc.len && doc.classes[p] === CC_SPACE) p++;
  return p + 1 < doc.len && doc.classes[p] === CC_NEWLINE && doc.classes[p + 1] === CC_NEWLINE;
}

export function computeVetoesAndFeatures(
  doc: CanonDoc, candidates: Candidate[], hits: HitBuffer, webMatches: WebOtpMatch[],
  sameClauseMaxW = 80, crossClauseMaxW = 160, skipVetoedFeatures = false, sc?: FeatureScratch,
): { vetoes: Int32Array; features: Uint8Array[] } {
  const candCount = candidates.length;
  if (!candCount) return { vetoes: new Int32Array(0), features: [] };

  const cps = doc.cps, classes = doc.classes, n = doc.len, hitMask = hits.mask;
  const hCat = hits.cat, hStart = hits.start, hEnd = hits.end, hLen = hits.len;
  const hasCopula = (hitMask & (1 << CAT_COPULA)) !== 0;
  const hasAlt = candCount > 1 && (hitMask & (1 << CAT_ALTERNATIVE)) !== 0;
  const hasDest = (hitMask & (1 << CAT_DESTINATION)) !== 0;
  const hasVetoHits = (hitMask & VETO_CAT_MASK) !== 0;

  const useSc = sc !== undefined && candCount <= sc.vetoes.length;
  const leftStarts = useSc ? sc.leftStarts : new Int32Array(candCount);
  const rightEnds = useSc ? sc.rightEnds : new Int32Array(candCount);
  const vetoes = useSc ? sc.vetoes : new Int32Array(candCount);
  const isRefVetoed = useSc ? sc.isRefVetoed : new Uint8Array(candCount);

  for (let idx = 0; idx < candCount; idx++) {
    const c = candidates[idx];
    const ls = leftStarts[idx] = computeLeftClauseStart(doc, idx ? candidates[idx - 1].endCp : 0, c.startCp, sameClauseMaxW);
    const re = rightEnds[idx] = computeRightClauseEnd(doc, c.endCp, idx + 1 < candCount ? candidates[idx + 1].startCp : n, sameClauseMaxW);
    let v = 0, p = c.startCp - 1;
    while (p >= ls && classes[p] === CC_SPACE) p--;
    if (p >= ls && classes[p] === CC_CURRENCY) v |= VETO_CURRENCY;
    if (hasDest && hasTextDestinationPattern(doc, ls, c.startCp, c.endCp, re, hits)) v |= VETO_DESTINATION;
    if (hasVetoHits) {
      for (let i = 0; i < hLen; i++) {
        const cid = hCat[i], hs = hStart[i], he = hEnd[i];
        if (cid === CAT_REF_BEFORE && hs >= ls && he <= c.startCp) {
          if (widthDist(doc, he, c.startCp) <= 8 && isConnectorBetween(doc, he, c.startCp, hits, hasCopula)) v |= VETO_REF_DIRECT;
        } else if ((cid === CAT_REF_AFTER || cid === CAT_UNIT_TIME) && hs >= c.endCp && he <= re) {
          if (widthDist(doc, c.endCp, hs) <= 4) {
            let pure = true;
            for (let k = c.endCp; k < hs; k++) if (!isPureSep(cps[k])) { pure = false; break; }
            if (pure) v |= VETO_REF_DIRECT;
          }
        } else if (cid === CAT_OTHER_PURPOSE && hs >= ls && he <= re) v |= VETO_OTHER_PURPOSE;
      }
    }
    for (let k = c.endCp; k < re; k++) if (cps[k] === 37) { v |= k === c.endCp ? VETO_DATE_PHONE : VETO_OTHER_PURPOSE; break; }
    if (isSenderHeaderCandidate(doc, c, candCount)) v |= VETO_REF_DIRECT;
    isRefVetoed[idx] = v ? 1 : 0;
    if (c.isAlphaNoise) v |= VETO_ALPHANUM_NOISE;
    if (inLink(doc, c) || isInUrlOrEmailOrMustache(c.startCp, c.endCp, doc)) v |= VETO_IN_URL;
    vetoes[idx] = v;
  }

  let valueCounts: Map<string, number> | null = null;
  if (candCount > 1) {
    let runStart = 0;
    while (runStart < candCount) {
      let runEnd = runStart;
      while (runEnd + 1 < candCount && isAlternativeBetween(doc, candidates[runEnd].endCp, candidates[runEnd + 1].startCp, hits, hasAlt)) runEnd++;
      const runLen = runEnd - runStart + 1;
      if (runLen >= 3) {
        const distinct = new Set<string>();
        for (let k = runStart; k <= runEnd; k++) distinct.add(candidates[k].code);
        if (distinct.size >= 3) for (let k = runStart; k <= runEnd; k++) vetoes[k] |= VETO_LIST_MEMBER;
      } else if (runLen === 2 && isRefVetoed[runStart] && candidates[runStart].isAlphanumeric === candidates[runEnd].isAlphanumeric) {
        const c2 = candidates[runEnd], r2End = rightEnds[runEnd];
        let hasOwn = hasBracketedLabelRight(doc, c2.endCp, runEnd + 1 < candCount ? candidates[runEnd + 1].startCp : n, hits);
        if (!hasOwn) for (let i = 0; i < hLen; i++) if ((hCat[i] === CAT_STRONG_LABEL || hCat[i] === CAT_SHORT_LABEL) && hStart[i] >= c2.endCp && hEnd[i] <= r2End) { hasOwn = true; break; }
        if (!hasOwn) { vetoes[runEnd] |= VETO_LIST_MEMBER; isRefVetoed[runEnd] = 1; }
      }
      runStart = runEnd + 1;
    }
    valueCounts = new Map();
    for (const c of candidates) valueCounts.set(c.code, (valueCounts.get(c.code) ?? 0) + 1);
    if (valueCounts.size > 1 && (hitMask & (1 << CAT_LIST_INTRO))) for (let i = 0; i < candCount; i++) vetoes[i] |= VETO_LIST_MEMBER;
  }

  if (skipVetoedFeatures) {
    let anyOk = false;
    for (let i = 0; i < candCount; i++) if (!vetoes[i]) { anyOk = true; break; }
    if (!anyOk) return { vetoes, features: [] };
  }

  const allFeatures: Uint8Array[] = new Array(candCount);
  const oneParagraph = !classes.includes(CC_NEWLINE), hasBlockers = (hitMask & BLOCKER_CAT_MASK) !== 0;

  for (let idx = 0; idx < candCount; idx++) {
    const cand = candidates[idx];
    if (skipVetoedFeatures && vetoes[idx] && (candCount === 1 || (valueCounts?.get(cand.code) ?? 1) === 1)) {
      allFeatures[idx] = useSc ? sc.row.fill(0) : new Uint8Array(FEATURE_COUNT);
      continue;
    }
    const f = (candCount === 1 && useSc) ? sc.row.fill(0) : new Uint8Array(FEATURE_COUNT);
    const ls = leftStarts[idx], re = rightEnds[idx];
    const pb = idx ? candidates[idx - 1].endCp : 0, nb = idx + 1 < candCount ? candidates[idx + 1].startCp : n;
    const within = oneParagraph && widthDist(doc, pb, nb) < crossClauseMaxW;
    const cls = within ? pb : computeCrossLeftStart(doc, pb, cand.startCp, crossClauseMaxW);
    const cre = within ? nb : computeCrossRightEnd(doc, cand.endCp, nb, crossClauseMaxW);

    f[F_DIGIT_LEN] = Math.min(255, cand.code.length);
    f[F_IS_SIX_DIGITS] = !cand.isAlphanumeric && cand.code.length === 6 ? 1 : 0;
    f[F_IS_GROUPED] = cand.isGrouped ? 1 : 0;
    f[F_CANDIDATE_COUNT] = Math.min(8, candCount);
    f[F_IS_REPEATED] = valueCounts !== null && (valueCounts.get(cand.code) ?? 0) > 1 ? 1 : 0;
    f[F_IS_WEBOTP] = webMatches.length > 0 && webMatches.some(w => w.code === cand.code) ? 1 : 0;
    f[F_HAS_BRAND_PREFIX] = cand.brandPrefix !== null ? 1 : 0;
    f[F_IS_FIRST_CLAUSE] = ls === 0 ? 1 : 0;

    let maxLeftBlockerEnd = -1, minRightBlockerStart = n + 1, hasCrossLeftPassive = false;
    if (hasBlockers) {
      for (let i = 0; i < hLen; i++) {
        const cid = hCat[i], hs = hStart[i], he = hEnd[i];
        if (cid === CAT_DISTRACTION && isTldHit(cps, hs)) continue;
        const bit = 1 << cid;
        if (hs >= ls && he <= cand.startCp) {
          if ((LEFT_BLOCK_MASK & bit) && he > maxLeftBlockerEnd) maxLeftBlockerEnd = he;
        } else if (hs >= cand.endCp && he <= re) {
          if (RIGHT_BLOCK_MASK & bit) {
            if ((cid === CAT_REF_AFTER || cid === CAT_DISTRACTION || cid === CAT_UNIT_TIME) && hasDigitBetween(cps, cand.endCp, hs)) continue;
            if (hs < minRightBlockerStart) minRightBlockerStart = hs;
          }
        } else if (hs >= cls && he <= ls && cid === CAT_PASSIVE_STATUS) hasCrossLeftPassive = true;
      }
    }

    let hasImmConn = false;
    for (let i = 0; i < hLen; i++) {
      const cid = hCat[i], hs = hStart[i], he = hEnd[i];
      if (cid === CAT_DISTRACTION && isTldHit(cps, hs)) continue;
      let slot = -1, dist = 0, win = sameClauseMaxW;
      if (hs >= ls && he <= cand.startCp) {
        if (cid <= CAT_AUTH_PURPOSE && he <= maxLeftBlockerEnd) continue;
        if (cid <= CAT_WEAK_LABEL && !hasImmConn) hasImmConn = isConnectorBetween(doc, he, cand.startCp, hits, hasCopula);
        slot = PROX_L[cid]; dist = widthDist(doc, he, cand.startCp);
      } else if (hs >= cand.endCp && he <= re) {
        if (cid <= CAT_AUTH_PURPOSE && he > minRightBlockerStart) continue;
        slot = PROX_R[cid]; if (slot < 0) continue;
        dist = widthDist(doc, cand.endCp, hs);
        if (cid === CAT_REF_AFTER && dist > 4) continue;
        if ((cid === CAT_REF_AFTER || cid === CAT_DISTRACTION) && hasDigitBetween(cps, cand.endCp, hs)) continue;
      } else if (hs >= cls && he <= ls) {
        if (cid === CAT_AUTH_PURPOSE && hasCrossLeftPassive) continue;
        slot = PROX_C[cid]; dist = widthDist(doc, he, cand.startCp); win = crossClauseMaxW;
      } else if (hs >= re && he <= cre) {
        slot = PROX_C[cid]; dist = widthDist(doc, cand.endCp, hs); win = crossClauseMaxW;
      }
      if (slot >= 0) { const cl = closeness(dist, win); if (cl > f[slot]) f[slot] = cl; }
    }

    f[F_SAME_STRONG_LR] = Math.max(f[F_SAME_STRONG_L], f[F_SAME_STRONG_R]);
    f[F_HAS_BRACKET_LABEL_R] = hasBracketedLabelRight(doc, cand.endCp, nb, hits) ? 1 : 0;
    f[F_HAS_IMM_CONNECTOR_L] = hasImmConn ? 1 : 0;

    if (idx > 0 && !vetoes[idx] && isRefVetoed[idx - 1] && hasAssignmentCueLeft(doc, candidates[idx - 1].endCp, cand.startCp, hits, hasCopula)) {
      let noHard = true;
      for (let k = candidates[idx - 1].endCp; k < cand.startCp; k++) if (clauseDelimKind(doc, k) === 1) { noHard = false; break; }
      if (noHard) {
        const extLs = leftStarts[idx - 1], prevStart = candidates[idx - 1].startCp;
        let bestCr = 0;
        for (let i = 0; i < hLen; i++) {
          if (hCat[i] === CAT_STRONG_LABEL && hStart[i] >= extLs && hEnd[i] <= prevStart) {
            const cl = closeness(widthDist(doc, hEnd[i], cand.startCp), sameClauseMaxW);
            if (cl > bestCr) bestCr = cl;
          }
        }
        f[F_CROSS_REF_LABEL_L] = bestCr;
        if (bestCr > f[F_SAME_STRONG_LR]) f[F_SAME_STRONG_LR] = bestCr;
      }
    }

    let isAlt = false;
    if (idx > 0 && !isRefVetoed[idx - 1] && candidates[idx - 1].code !== cand.code) isAlt = isAlternativeBetween(doc, candidates[idx - 1].endCp, cand.startCp, hits, hasAlt);
    if (!isAlt && idx + 1 < candCount && !isRefVetoed[idx + 1] && candidates[idx + 1].code !== cand.code) isAlt = isAlternativeBetween(doc, cand.endCp, candidates[idx + 1].startCp, hits, hasAlt);
    f[F_IS_ALTERNATIVE] = isAlt ? 1 : 0;
    f[F_IS_VETOED] = vetoes[idx] ? 1 : 0;
    f[F_IS_ALPHANUMERIC] = cand.isAlphanumeric ? 1 : 0;
    f[F_ALPHA_RANDOMNESS] = cand.alphaRandomness;

    if (doc.sourceStyles) {
      const st = doc.sourceStyles[cand.srcStart];
      const prom = ((st & STYLE_BOLD) ? 40 : 0) + ((st & STYLE_LARGE_FONT) ? 60 : 0) + ((st & STYLE_CENTERED) ? 40 : 0) + ((st & STYLE_ISOLATED_BLOCK) ? 50 : 0) + ((st & STYLE_CODE_TAG) ? 40 : 0);
      f[F_HTML_PROMINENCE] = prom > 255 ? 255 : prom;
      f[F_HTML_IN_LINK] = inLink(doc, cand) ? 1 : 0;
    }
    f[F_IS_SENDER_HEADER] = isSenderHeaderCandidate(doc, cand, candCount) ? 1 : 0;
    allFeatures[idx] = f;
  }

  return { vetoes, features: allFeatures };
}
