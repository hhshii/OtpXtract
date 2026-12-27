// Shared zero-overhead core code extraction decision path (used by both otpxtract and otpxtract/code).

import { allocateColumns, CanonDoc, Columns, prepareText } from "./canon.js";
import {
  F_CROSS_AUTH, F_CROSS_REF_LABEL_L, F_CROSS_STRONG, F_HAS_BRACKET_LABEL_R, F_HAS_BRAND_PREFIX,
  F_IS_ALTERNATIVE, F_IS_WEBOTP, F_SAME_AUTH_L, F_SAME_AUTH_R, F_SAME_CHANGE_CONTACT_L,
  F_SAME_SHORT_L, F_SAME_SHORT_R, F_SAME_STRONG_LR, F_SAME_WEAK_L, F_SAME_WEAK_R,
  FeatureScratch, allocateFeatureScratch, computeCrossLeftStart, computeCrossRightEnd, computeVetoesAndFeatures,
} from "./features.js";
import { CAT_AUTH_PURPOSE, CAT_CHANGE_CONTACT, CC_DIGIT, OtpModel } from "./model.js";
import { allocateHitBuffer, Candidate, HitBuffer, WebOtpMatch, scanCandidates, scanLexicon, scanWebOtp } from "./scanner.js";

const INT32_MIN = -2147483648;
const EVIDENCE_MASK = (1 << 0) | (1 << 1) | (1 << 2) | (1 << CAT_AUTH_PURPOSE) | (1 << CAT_CHANGE_CONTACT);

interface Scores {
  candidates: Candidate[]; hits: HitBuffer; webMatches: WebOtpMatch[];
  vetoes: Int32Array; features: Uint8Array[]; logits: Int32Array; best: number;
}
type Evaluation =
  | { code: string | null; reason: string; scores?: undefined }
  | { code: string | null; reason: string; scores: Scores; logit: number; guess?: string | null; veto?: number };

export interface CodeOptions { allowBareCode?: boolean; alphanumeric?: boolean; maxLength?: number; }

interface Scratch { columns: Columns; hits: HitBuffer; feat: FeatureScratch; }
let spare: Scratch | undefined;

export function codeFromText(text: string, model: OtpModel, options: CodeOptions = {}): string | null {
  const sc = text.length <= 256 ? (spare ?? { columns: allocateColumns(256), hits: allocateHitBuffer(64), feat: allocateFeatureScratch() }) : undefined;
  if (sc) spare = undefined;
  let usedLen = 0;
  try {
    const doc = prepareText(text, model.cann, options.maxLength, false, sc?.columns, true);
    if (!doc) return null;
    usedLen = doc.len;
    return evaluate(doc, model, !!options.allowBareCode, options.alphanumeric, false, sc?.hits, sc?.feat, false).code;
  } finally {
    if (sc) {
      if (usedLen) sc.columns.cps.fill(0, 0, usedLen);
      spare = sc;
    }
  }
}

function evidenceCheck(f: Uint8Array, isAlphanumeric: boolean): string | null {
  const strong = f[F_SAME_STRONG_LR] | f[F_SAME_SHORT_L] | f[F_SAME_SHORT_R] |
    f[F_SAME_AUTH_L] | f[F_SAME_AUTH_R] | f[F_CROSS_STRONG] | f[F_HAS_BRACKET_LABEL_R];
  if (strong) return null;
  const weak = f[F_SAME_WEAK_L] | f[F_SAME_WEAK_R] | f[F_SAME_CHANGE_CONTACT_L] |
    f[F_CROSS_AUTH] | f[F_CROSS_REF_LABEL_L] | f[F_IS_WEBOTP] | f[F_HAS_BRAND_PREFIX];
  return !weak ? "no_otp_evidence" : isAlphanumeric ? "insufficient_alpha_evidence" : null;
}

export function evaluate(
  doc: CanonDoc, model: OtpModel, allowBareCode: boolean, alphanumeric?: boolean,
  diagnostics = false, hitBuf?: HitBuffer, featSc?: FeatureScratch, needRaw = true,
): Evaluation {
  const n = doc.len;
  if (!n) return { code: null, reason: "empty" };
  let bare = doc.classes[0] === CC_DIGIT || doc.cps[0] === 32 || doc.cps[0] === 45;
  if (bare) {
    for (let i = 1; i < n; i++) if (doc.classes[i] !== CC_DIGIT && doc.cps[i] !== 32 && doc.cps[i] !== 45) { bare = false; break; }
  }
  if (bare) {
    if (!allowBareCode || doc.digitCount < 4 || doc.digitCount > 8) return { code: null, reason: "bare_code_disabled" };
    let digits = "", script = 0;
    for (let i = 0; i < n; i++) {
      if (doc.classes[i] !== CC_DIGIT) continue;
      if (script && script !== doc.digitScripts[i]) return { code: null, reason: "bare_code_disabled" };
      script = doc.digitScripts[i]; digits += String.fromCharCode(doc.cps[i]);
    }
    return { code: digits, reason: "bare_code" };
  }

  const allowAlpha = alphanumeric ?? model.defaultAlphanumeric;
  if (doc.digitCount < (allowAlpha ? 1 : 4)) return { code: null, reason: "no_candidates" };

  const thr = model.thresholds, candLimit = thr.maxCandidates * 2;
  let hits: HitBuffer, candidates: Candidate[];
  if (!diagnostics && n > 384) {
    candidates = scanCandidates(doc, null, allowAlpha, candLimit, model.automaton, needRaw);
    if (!candidates.length) return { code: null, reason: "no_candidates" };
    if (candidates.length > candLimit) return { code: null, reason: "too_many_candidates" };
    if (!needRaw && candidates.length === 1) {
      const c0 = candidates[0];
      hits = scanLexicon(doc, model.automaton, hitBuf, computeCrossLeftStart(doc, 0, c0.startCp, model.crossClauseMaxWidth), computeCrossRightEnd(doc, c0.endCp, n, model.crossClauseMaxWidth));
    } else hits = scanLexicon(doc, model.automaton, hitBuf);
    if (!(doc.hasAt && doc.hasHash) && !(hits.mask & EVIDENCE_MASK) && !candidates.some(c => c.brandPrefix !== null)) return { code: null, reason: "no_otp_evidence" };
  } else {
    hits = scanLexicon(doc, model.automaton, hitBuf);
    if (!diagnostics && !(doc.hasAt && doc.hasHash) && !(hits.mask & EVIDENCE_MASK)) {
      let hasHyphen = false;
      for (let i = 0; i < n; i++) if (doc.cps[i] === 45) { hasHyphen = true; break; }
      if (!hasHyphen) return { code: null, reason: "no_otp_evidence" };
    }
    candidates = scanCandidates(doc, hits, allowAlpha, candLimit, undefined, needRaw);
    if (!candidates.length) return { code: null, reason: "no_candidates" };
    if (candidates.length > candLimit) return { code: null, reason: "too_many_candidates" };
  }

  const webMatches = doc.hasAt && doc.hasHash ? scanWebOtp(doc, candidates) : [];
  const skipVetoed = !diagnostics && !needRaw && !webMatches.length;
  const { vetoes, features } = computeVetoesAndFeatures(
    doc, candidates, hits, webMatches, model.sameClauseMaxWidth, model.crossClauseMaxWidth, skipVetoed, featSc,
  );
  if (skipVetoed && !features.length) return { code: null, reason: "veto" };

  if (skipVetoed && candidates.length === 1 && thr.acceptLogitQ10 > INT32_MIN && thr.conflictLogitQ10 > INT32_MIN) {
    const f = features[0], c = candidates[0];
    if (vetoes[0]) return { code: null, reason: "veto" };
    if (f[F_IS_ALTERNATIVE]) return { code: null, reason: "alternative_conflict" };
    const evErr = evidenceCheck(f, c.isAlphanumeric);
    if (evErr) return { code: null, reason: evErr };
    return model.codeHead.meetsThreshold(f, c.isAlphanumeric ? thr.acceptLogitAlphaQ10 : thr.acceptLogitQ10)
      ? { code: c.code, reason: "gbdt_accept" } : { code: null, reason: "below_threshold" };
  }

  const logits = new Int32Array(candidates.length);
  let best = 0;
  for (let i = 0; i < candidates.length; i++) {
    logits[i] = vetoes[i] ? INT32_MIN : model.codeHead.scoreQ10(features[i]);
    if (logits[i] > logits[best]) best = i;
  }
  const scores: Scores = { candidates, hits, webMatches, vetoes, features, logits, best };
  const reject = (reason: string, logit = INT32_MIN): Evaluation => ({ code: null, reason, scores, logit });

  if (webMatches.length) {
    const code = webMatches[0].code;
    if (webMatches.some(w => w.code !== code)) return reject("webotp_conflict");
    let match = -1;
    for (let i = 0; i < candidates.length; i++) {
      if (candidates[i].code === code) { if (match < 0 || logits[i] > logits[match]) match = i; }
      else if (!vetoes[i] && logits[i] >= thr.conflictLogitQ10) return reject("webotp_body_conflict");
    }
    if (match < 0) return reject("webotp_conflict");
    scores.best = match;
    return { code, reason: "webotp", scores, logit: Math.max(logits[match], thr.acceptLogitQ10) };
  }

  const { code, isAlphanumeric } = candidates[best];
  const f = features[best], logit = logits[best];
  let veto = vetoes[best], alternative = f[F_IS_ALTERNATIVE], second = INT32_MIN;
  for (let i = 0; i < candidates.length; i++) {
    if (i === best) continue;
    if (candidates[i].code === code) { veto = Math.min(veto, vetoes[i]); alternative |= features[i][F_IS_ALTERNATIVE]; }
    else if (logits[i] > second) second = logits[i];
  }
  if (veto) return { code: null, reason: "veto", scores, logit: INT32_MIN, veto };
  if (alternative) return reject("alternative_conflict");
  const evErr = evidenceCheck(f, isAlphanumeric);
  if (evErr) return reject(evErr);

  const conflict = second >= thr.conflictLogitQ10;
  if (logit >= (isAlphanumeric ? thr.acceptLogitAlphaQ10 : thr.acceptLogitQ10)) {
    if (second >= thr.acceptLogitQ10 || second === logit) return reject("multiple_strong_candidates");
    if (conflict || (second !== INT32_MIN && logit - second < thr.minMarginQ10)) return { code: null, reason: "candidate_conflict", scores, logit, guess: null };
    return { code, reason: "gbdt_accept", scores, logit };
  }
  if (!isAlphanumeric && logit >= thr.floorLogitQ10) return { code: null, reason: "uncertain_score", scores, logit, guess: conflict ? null : code };
  return reject("below_threshold", logit);
}
