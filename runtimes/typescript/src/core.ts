// Shared zero-overhead core code extraction decision path (used by both otpxtract and otpxtract/code).

import { allocateColumns, CanonDoc, prepareText } from "./canon.js";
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
import { CAT_AUTH_PURPOSE, CAT_CHANGE_CONTACT, CC_DIGIT, OtpModel } from "./model.js";
import { Candidate, LexiconHit, WebOtpMatch, scanCandidates, scanLexicon, scanWebOtp } from "./scanner.js";

const INT32_MIN = -2147483648;

interface Scores {
  candidates: Candidate[];
  hits: LexiconHit[];
  webMatches: WebOtpMatch[];
  vetoes: Int32Array;
  features: Uint8Array[];
  logits: Int32Array;
  best: number;
}

type Evaluation =
  | { code: string | null; reason: string; scores?: undefined }
  | { code: string | null; reason: string; scores: Scores; logit: number; guess?: string | null; veto?: number };

export interface CodeOptions {
  allowBareCode?: boolean;
  alphanumeric?: boolean;
  maxLength?: number;
}

// Short synchronous calls can share one scratch buffer. Detach it during
// evaluation for reentrant calls and erase all input-derived columns on exit.
let spare: ReturnType<typeof allocateColumns> | undefined;
export function codeFromText(text: string, model: OtpModel, options: CodeOptions = {}): string | null {
  const columns = text.length <= 256 ? spare ?? allocateColumns(256) : undefined;
  if (columns) spare = undefined;
  try {
    const doc = prepareText(text, model.cann, options.maxLength, false, columns);
    return doc ? evaluate(doc, model, !!options.allowBareCode, options.alphanumeric).code : null;
  } finally {
    if (columns) {
      columns.data.fill(0);
      spare = columns;
    }
  }
}

export function evaluate(
  doc: CanonDoc, model: OtpModel, allowBareCode: boolean, alphanumeric?: boolean, diagnostics = false,
): Evaluation {
  if (!doc.cps.length) return { code: null, reason: "empty" };
  let bare = true;
  for (let i = 0; i < doc.cps.length; i++) {
    if (doc.classes[i] !== CC_DIGIT && doc.cps[i] !== 32 && doc.cps[i] !== 45) {
      bare = false;
      break;
    }
  }
  if (bare) {
    if (!allowBareCode || doc.digitCount < 4 || doc.digitCount > 8) {
      return { code: null, reason: "bare_code_disabled" };
    }
    let digits = "", script = 0;
    for (let i = 0; i < doc.cps.length; i++) {
      if (doc.classes[i] !== CC_DIGIT) continue;
      if (script && script !== doc.digitScripts[i]) return { code: null, reason: "bare_code_disabled" };
      script = doc.digitScripts[i];
      digits += String.fromCharCode(doc.cps[i]);
    }
    return { code: digits, reason: "bare_code" };
  }

  const allowAlpha = alphanumeric ?? model.defaultAlphanumeric;
  if (doc.digitCount < (allowAlpha ? 1 : 4)) return { code: null, reason: "no_candidates" };
  const hits = scanLexicon(doc, model.automaton);
  // Keep WebOTP and hyphenated brand codes even in the absence of lexicon cues.
  if (!diagnostics && !(doc.hasAt && doc.hasHash) &&
      !hits.some(h => h.catId <= CAT_AUTH_PURPOSE || h.catId === CAT_CHANGE_CONTACT) && !doc.cps.includes(45)) {
    return { code: null, reason: "no_otp_evidence" };
  }
  const thr = model.thresholds;
  const candidates = scanCandidates(doc, hits, allowAlpha, thr.maxCandidates * 2);
  if (!candidates.length) return { code: null, reason: "no_candidates" };
  if (candidates.length > thr.maxCandidates * 2) return { code: null, reason: "too_many_candidates" };
  const webMatches = doc.hasAt && doc.hasHash ? scanWebOtp(doc, candidates) : [];
  const { vetoes, features } = computeVetoesAndFeatures(
    doc, candidates, hits, webMatches, model.sameClauseMaxWidth, model.crossClauseMaxWidth,
  );
  const logits = new Int32Array(candidates.length);
  let best = 0;
  for (let i = 0; i < candidates.length; i++) {
    logits[i] = vetoes[i] ? INT32_MIN : model.codeHead.scoreQ10(features[i]);
    if (logits[i] > logits[best]) best = i;
  }
  const scores = { candidates, hits, webMatches, vetoes, features, logits, best };
  const reject = (reason: string, logit = INT32_MIN): Evaluation => ({ code: null, reason, scores, logit });

  if (webMatches.length) {
    const code = webMatches[0].code;
    if (webMatches.some(w => w.code !== code)) return reject("webotp_conflict");
    let match = -1;
    for (let i = 0; i < candidates.length; i++) {
      if (candidates[i].code === code) {
        if (match < 0 || logits[i] > logits[match]) match = i;
      } else if (!vetoes[i] && logits[i] >= thr.conflictLogitQ10) {
        return reject("webotp_body_conflict");
      }
    }
    if (match < 0) return reject("webotp_conflict");
    scores.best = match;
    return { code, reason: "webotp", scores, logit: Math.max(logits[match], thr.acceptLogitQ10) };
  }

  // Duplicate occurrences contribute vetoes and alternatives, never the runner-up score.
  const { code, isAlphanumeric } = candidates[best];
  const f = features[best];
  const logit = logits[best];
  let veto = vetoes[best], alternative = f[F_IS_ALTERNATIVE], second = INT32_MIN;
  for (let i = 0; i < candidates.length; i++) {
    if (i === best) continue;
    if (candidates[i].code === code) {
      veto = Math.min(veto, vetoes[i]);
      alternative |= features[i][F_IS_ALTERNATIVE];
    } else if (logits[i] > second) second = logits[i];
  }
  if (veto) return { code: null, reason: "veto", scores, logit: INT32_MIN, veto };
  if (alternative) return reject("alternative_conflict");
  const strong = f[F_SAME_STRONG_LR] || f[F_SAME_SHORT_L] || f[F_SAME_SHORT_R] ||
    f[F_SAME_AUTH_L] || f[F_SAME_AUTH_R] || f[F_CROSS_STRONG] || f[F_HAS_BRACKET_LABEL_R];
  if (!strong) {
    if (!(f[F_SAME_WEAK_L] || f[F_SAME_WEAK_R] || f[F_SAME_CHANGE_CONTACT_L] ||
          f[F_CROSS_AUTH] || f[F_CROSS_REF_LABEL_L] || f[F_IS_WEBOTP] || f[F_HAS_BRAND_PREFIX])) {
      return reject("no_otp_evidence");
    }
    if (isAlphanumeric) return reject("insufficient_alpha_evidence");
  }

  const conflict = second >= thr.conflictLogitQ10;
  if (logit >= (isAlphanumeric ? thr.acceptLogitAlphaQ10 : thr.acceptLogitQ10)) {
    if (second >= thr.acceptLogitQ10 || second === logit) return reject("multiple_strong_candidates");
    if (conflict || (second !== INT32_MIN && logit - second < thr.minMarginQ10)) {
      return { code: null, reason: "candidate_conflict", scores, logit, guess: null };
    }
    return { code, reason: "gbdt_accept", scores, logit };
  }
  if (!isAlphanumeric && logit >= thr.floorLogitQ10) {
    return { code: null, reason: "uncertain_score", scores, logit, guess: conflict ? null : code };
  }
  return reject("below_threshold", logit);
}
