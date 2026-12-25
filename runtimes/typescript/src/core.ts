// Shared zero-overhead core code extraction decision path (used by both otpxtract and otpxtract/code).

import { CanonDoc } from "./canon.js";
import {
  F_CROSS_AUTH,
  F_CROSS_REF_LABEL_L,
  F_CROSS_STRONG,
  F_HAS_BRACKET_LABEL_R,
  F_HAS_BRAND_PREFIX,
  F_IS_ALTERNATIVE,
  F_IS_WEBOTP,
  F_SAME_AUTH_L,
  F_SAME_AUTH_R,
  F_SAME_CHANGE_CONTACT_L,
  F_SAME_SHORT_L,
  F_SAME_SHORT_R,
  F_SAME_STRONG_LR,
  F_SAME_WEAK_L,
  F_SAME_WEAK_R,
  computeVetoesAndFeatures,
} from "./features.js";
import { CC_DIGIT, OtpModel } from "./model.js";
import { scanCandidates, scanLexicon, scanWebOtp } from "./scanner.js";

const INT32_MIN = -2147483648;

export function hasAnyOtpEvidence(tf: Uint8Array): boolean {
  return (
    tf[F_SAME_STRONG_LR] > 0 || tf[F_SAME_SHORT_L] > 0 || tf[F_SAME_SHORT_R] > 0 ||
    tf[F_SAME_WEAK_L] > 0 || tf[F_SAME_WEAK_R] > 0 || tf[F_SAME_AUTH_L] > 0 ||
    tf[F_SAME_AUTH_R] > 0 || tf[F_SAME_CHANGE_CONTACT_L] > 0 || tf[F_CROSS_STRONG] > 0 ||
    tf[F_CROSS_AUTH] > 0 || tf[F_CROSS_REF_LABEL_L] > 0 || tf[F_HAS_BRACKET_LABEL_R] > 0 ||
    tf[F_IS_WEBOTP] > 0 || tf[F_HAS_BRAND_PREFIX] > 0
  );
}

export function hasAlphaOtpEvidence(tf: Uint8Array): boolean {
  return (
    tf[F_SAME_STRONG_LR] > 0 || tf[F_SAME_SHORT_L] > 0 || tf[F_SAME_SHORT_R] > 0 ||
    tf[F_SAME_AUTH_L] > 0 || tf[F_SAME_AUTH_R] > 0 || tf[F_CROSS_STRONG] > 0 ||
    tf[F_HAS_BRACKET_LABEL_R] > 0
  );
}

export function extractCodeFromDoc(
  doc: CanonDoc,
  model: OtpModel,
  allowBareCode: boolean,
  alphanumeric?: boolean,
): string | null {
  const n = doc.cps.length;
  if (n === 0) return null;

  let allBare = true;
  for (let i = 0; i < n; i++) {
    if (doc.classes[i] !== CC_DIGIT && doc.cps[i] !== 32 && doc.cps[i] !== 45) { allBare = false; break; }
  }
  if (allBare) {
    if (!allowBareCode) return null;
    let digits = "", sc0 = 0;
    for (let i = 0; i < n; i++) {
      if (doc.classes[i] === CC_DIGIT) {
        const sc = doc.digitScripts[i];
        if (sc0 === 0) sc0 = sc; else if (sc !== sc0) return null;
        digits += String.fromCharCode(doc.cps[i]);
      }
    }
    return digits.length >= 4 && digits.length <= 8 ? digits : null;
  }

  const allowAlpha = alphanumeric === undefined ? model.defaultAlphanumeric : alphanumeric;
  if ((!allowAlpha && doc.digitCount < 4) || doc.digitCount === 0) return null;

  const hits = scanLexicon(doc, model.automaton);
  const webMatches = doc.hasAt && doc.hasHash ? scanWebOtp(doc) : [];
  const candidates = scanCandidates(doc, hits, allowAlpha);
  const nCand = candidates.length;
  if (nCand === 0 || nCand > model.thresholds.maxCandidates * 2) return null;

  const { vetoes, features: featMatrix } = computeVetoesAndFeatures(
    doc, candidates, hits, webMatches, model.sameClauseMaxWidth, model.crossClauseMaxWidth,
  );
  const head = model.codeHead;
  const thr = model.thresholds;

  let webCode: string | null = null;
  if (webMatches.length > 0) {
    webCode = webMatches[0].code;
    for (let i = 1; i < webMatches.length; i++) if (webMatches[i].code !== webCode) return null;
  }

  if (nCand === 1) {
    const c = candidates[0];
    if (webCode !== null) return c.code === webCode ? webCode : null;
    if (vetoes[0] !== 0) return null;
    const tf = featMatrix[0];
    if (tf[F_IS_ALTERNATIVE] === 1 || !hasAnyOtpEvidence(tf)) return null;
    if (c.isAlphanumeric && !hasAlphaOtpEvidence(tf)) return null;
    const lg = head.scoreQ10(tf);
    return lg >= (c.isAlphanumeric ? thr.acceptLogitAlphaQ10 : thr.acceptLogitQ10) ? c.code : null;
  }

  const bestByCode = new Map<string, { maxLg: number; bestIdx: number; anyAlt: boolean; isAlpha: boolean; minVeto: number }>();
  for (let idx = 0; idx < nCand; idx++) {
    const c = candidates[idx], v = vetoes[idx];
    const lg = v !== 0 ? INT32_MIN : head.scoreQ10(featMatrix[idx]);
    const alt = featMatrix[idx][F_IS_ALTERNATIVE] === 1;
    const prev = bestByCode.get(c.code);
    if (!prev) bestByCode.set(c.code, { maxLg: lg, bestIdx: idx, anyAlt: alt, isAlpha: c.isAlphanumeric, minVeto: v });
    else if (lg > prev.maxLg) {
      prev.maxLg = lg; prev.bestIdx = idx; prev.isAlpha = c.isAlphanumeric;
      prev.anyAlt = prev.anyAlt || alt; prev.minVeto = Math.min(prev.minVeto, v);
    } else { prev.anyAlt = prev.anyAlt || alt; prev.minVeto = Math.min(prev.minVeto, v); }
  }
  if (webCode !== null) {
    for (const [ck, e] of bestByCode.entries()) if (ck !== webCode && e.minVeto === 0 && e.maxLg >= thr.conflictLogitQ10) return null;
    return bestByCode.has(webCode) ? webCode : null;
  }
  const ranked = Array.from(bestByCode.entries()).sort((a, b) => (b[1].maxLg - a[1].maxLg) || (a[1].bestIdx - b[1].bestIdx));
  const [topCode, top] = ranked[0];
  const secondLg = ranked.length > 1 ? ranked[1][1].maxLg : INT32_MIN;
  if (top.minVeto !== 0 || top.anyAlt) return null;
  const tf = featMatrix[top.bestIdx];
  if (!hasAnyOtpEvidence(tf)) return null;
  if (top.isAlpha && !hasAlphaOtpEvidence(tf)) return null;
  const acceptT = top.isAlpha ? thr.acceptLogitAlphaQ10 : thr.acceptLogitQ10;
  if (top.maxLg < acceptT) return null;
  if (secondLg >= thr.acceptLogitQ10 || (ranked.length > 1 && top.maxLg === secondLg)) return null;
  if (secondLg >= thr.conflictLogitQ10 || (thr.minMarginQ10 > 0 && secondLg !== INT32_MIN && top.maxLg - secondLg < thr.minMarginQ10)) return null;
  return topCode;
}
