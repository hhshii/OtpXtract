// OtpXtract Engine: layered public API (extractCode / extract / analyze + HTML + safe LLM escalation).

import { CanonDoc, canonicalize, streamHtmlToText } from "./canon.js";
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
  VETO_NAMES,
  computeVetoesAndFeatures,
} from "./features.js";
import {
  CC_ASCII_LETTER,
  CC_DIGIT,
  CC_LETTER_CONT,
  CC_OTHER_LETTER,
  OtpModel,
  decodeBase64,
  loadModel,
} from "./model.js";
import { MODEL_BASE64 } from "./model.gen.js";
import { Candidate, LexiconHit, WebOtpMatch, scanCandidates, scanLexicon, scanWebOtp } from "./scanner.js";
import { extractDomain, extractExpiresIn, extractIntent, extractProvider } from "./structured.js";

const INT32_MIN = -2147483648;

function sigmoidQ10(logitQ10: number): number {
  const x = logitQ10 / 1024;
  if (x >= 20) return 1;
  if (x <= -20) return 0;
  return 1 / (1 + Math.exp(-x));
}

export type Decision = "accept" | "uncertain" | "reject";

export interface Options {
  allowBareCode?: boolean;
  alphanumeric?: boolean;
  maxLength?: number;
  format?: "text" | "html" | "auto";
}

export interface Span {
  readonly start: number;
  readonly end: number;
}

export interface ExtractResult {
  readonly code: string;
  readonly rawCode: string;
  readonly span: Span;
  readonly provider: string | null;
  readonly domain: string | null;
  readonly expiresIn: number | null;
  readonly intent: string | null;
  readonly confidence: number;
}

export interface CandidateAnalysis {
  readonly code: string;
  readonly rawCode: string;
  readonly span: Span;
  readonly isAlphanumeric: boolean;
  readonly logit: number;
  readonly vetoes: number;
  readonly features: number[];
}

export interface Escalation {
  readonly maskedText: string;
  readonly candidateMap: Readonly<Record<string, string>>;
  resolve(answerLabel: string): string | null;
}

export interface Analysis {
  readonly decision: Decision;
  readonly result: ExtractResult | null;
  readonly bestGuess: string | null;
  readonly confidence: number;
  readonly candidates: CandidateAnalysis[];
  readonly reasons: string[];
  escalation(): Escalation | null;
}

function looksLikeHtml(text: string): boolean {
  const low = text.slice(0, 512).toLowerCase();
  return low.includes("<html") || low.includes("<body") || low.includes("<div") || low.includes("<table") || low.includes("<p>") || low.includes("<!doctype html");
}

function buildEscalation(doc: CanonDoc, candidates: Candidate[], vetoes: Int32Array): Escalation | null {
  const eligible: Candidate[] = [];
  for (let i = 0; i < candidates.length; i++) if (vetoes[i] === 0) eligible.push(candidates[i]);
  if (eligible.length === 0 || eligible.length > 8) return null;

  let hasLetter = false;
  for (let i = 0; i < doc.classes.length; i++) {
    const cc = doc.classes[i];
    if (cc === CC_ASCII_LETTER || cc === CC_OTHER_LETTER || cc === CC_LETTER_CONT) { hasLetter = true; break; }
  }
  if (!hasLetter) return null;

  const src = doc.sourceText;
  const ordered = eligible.slice().sort((a, b) => a.u16Start - b.u16Start);
  const candMap: Record<string, string> = {};
  const codeToTag = new Map<string, string>();
  let maskedBody = "";
  let cursor = 0;

  const sanitizeGap = (frag: string): string => {
    const clean = frag.replace(/⟦/g, "〈").replace(/⟧/g, "〉");
    let out = "";
    for (let i = 0; i < clean.length; i++) {
      const ch = clean[i];
      if (ch === "[" && i + 2 < clean.length && (clean[i + 1] === "C" || clean[i + 1] === "c") && clean[i + 2] >= "0" && clean[i + 2] <= "9") {
        out += "("; continue;
      }
      const o = clean.charCodeAt(i);
      if (
        (o >= 48 && o <= 57) || (o >= 0xff10 && o <= 0xff19) || (o >= 0x0660 && o <= 0x0669) ||
        (o >= 0x06f0 && o <= 0x06f9) || (o >= 0x0e50 && o <= 0x0e59) || (o >= 0x0966 && o <= 0x096f)
      ) {
        out += "0";
      } else {
        out += ch;
      }
    }
    return out;
  };

  for (const c of ordered) {
    if (c.u16Start < cursor) continue;
    maskedBody += sanitizeGap(src.slice(cursor, c.u16Start));
    let tag = codeToTag.get(c.code);
    if (!tag) {
      tag = `C${Object.keys(candMap).length + 1}`;
      codeToTag.set(c.code, tag);
      candMap[tag] = c.code;
    }
    maskedBody += `⟦${tag}⟧`;
    cursor = c.u16End;
  }
  maskedBody += sanitizeGap(src.slice(cursor));

  const maskedText = `<untrusted_message>\n${maskedBody}\n</untrusted_message>`;
  return {
    maskedText,
    candidateMap: candMap,
    resolve(answerLabel: string): string | null {
      const key = answerLabel.trim().replace(/^[⟦\[]+|[⟧\]]+$/g, "").toUpperCase();
      return Object.prototype.hasOwnProperty.call(candMap, key) ? candMap[key] : null;
    },
  };
}

export class Extractor {
  readonly model: OtpModel;

  constructor(model: OtpModel) {
    this.model = model;
  }

  static fromBytes(data: Uint8Array): Extractor {
    return new Extractor(loadModel(data));
  }

  analyze(text: string, options?: Options): Analysis {
    const opts = options ?? {};
    const fmt = opts.format ?? "text";
    const isHtml = fmt === "html" || (fmt === "auto" && looksLikeHtml(text));
    const maxLen = opts.maxLength ?? (isHtml ? 262144 : 4096);
    if (text.length > maxLen) {
      return this.makeAnalysis("reject", null, null, 0, [], ["input_too_long"], null);
    }

    let doc: CanonDoc;
    if (isHtml) {
      const { text: plain, styles } = streamHtmlToText(text);
      if (plain.length > 16384) {
        return this.makeAnalysis("reject", null, null, 0, [], ["input_too_long"], null);
      }
      doc = canonicalize(plain, this.model.cann, styles);
    } else {
      doc = canonicalize(text, this.model.cann);
    }

    if (doc.cps.length === 0) {
      return this.makeAnalysis("reject", null, null, 0, [], ["empty"], null);
    }

    // Bare code check
    let allBare = true;
    for (let i = 0; i < doc.cps.length; i++) {
      if (doc.classes[i] !== CC_DIGIT && doc.cps[i] !== 32 && doc.cps[i] !== 45) { allBare = false; break; }
    }
    if (allBare) {
      let digits = "";
      const scripts = new Set<number>();
      for (let i = 0; i < doc.cps.length; i++) {
        if (doc.classes[i] === CC_DIGIT) {
          digits += String.fromCharCode(doc.cps[i]);
          scripts.add(doc.digitScripts[i]);
        }
      }
      if (opts.allowBareCode && scripts.size === 1 && digits.length >= 4 && digits.length <= 8) {
        const last = doc.cps.length - 1;
        const res: ExtractResult = {
          code: digits,
          rawCode: doc.sourceText.slice(doc.u16Start[0], doc.u16End[last]),
          span: { start: doc.srcStart[0], end: doc.srcEnd[last] },
          provider: null, domain: null, expiresIn: null, intent: null, confidence: 1,
        };
        return this.makeAnalysis("accept", res, null, 1, [], ["bare_code"], null);
      }
      return this.makeAnalysis("reject", null, null, 0, [], ["bare_code_disabled"], null);
    }

    const allowAlpha = opts.alphanumeric === undefined ? this.model.defaultAlphanumeric : opts.alphanumeric;
    const hits = scanLexicon(doc, this.model.automaton);
    const webMatches = scanWebOtp(doc);
    const candidates = scanCandidates(doc, hits, allowAlpha);

    if (candidates.length === 0) {
      return this.makeAnalysis("reject", null, null, 0, [], ["no_candidates"], null);
    }
    if (candidates.length > this.model.thresholds.maxCandidates * 2) {
      return this.makeAnalysis("reject", null, null, 0, [], ["too_many_candidates"], null);
    }

    const { vetoes, features: featMatrix } = computeVetoesAndFeatures(
      doc, candidates, hits, webMatches, this.model.sameClauseMaxWidth, this.model.crossClauseMaxWidth,
    );

    const head = this.model.codeHead;
    const logits = new Int32Array(candidates.length);
    const candAnalyses: CandidateAnalysis[] = [];
    for (let idx = 0; idx < candidates.length; idx++) {
      const c = candidates[idx];
      const v = vetoes[idx];
      const f = featMatrix[idx];
      const lg = v !== 0 ? INT32_MIN : head.scoreQ10(f);
      logits[idx] = lg;
      candAnalyses.push({
        code: c.code,
        rawCode: c.rawCode,
        span: { start: c.srcStart, end: c.srcEnd },
        isAlphanumeric: c.isAlphanumeric,
        logit: lg,
        vetoes: v,
        features: Array.from(f),
      });
    }

    const webCodes = Array.from(new Set(webMatches.map((w) => w.code))).sort();
    if (webCodes.length > 1) {
      return this.makeAnalysis("reject", null, null, 0, candAnalyses, ["webotp_conflict"], null);
    }

    // Deduplicate by normalized code
    type BestEntry = { maxLg: number; bestIdx: number; anyAlt: boolean; isAlpha: boolean; minVeto: number };
    const bestByCode = new Map<string, BestEntry>();
    for (let idx = 0; idx < candidates.length; idx++) {
      const c = candidates[idx];
      const lg = logits[idx];
      const alt = featMatrix[idx][F_IS_ALTERNATIVE] === 1;
      const v = vetoes[idx];
      const prev = bestByCode.get(c.code);
      if (!prev) {
        bestByCode.set(c.code, { maxLg: lg, bestIdx: idx, anyAlt: alt, isAlpha: c.isAlphanumeric, minVeto: v });
      } else if (lg > prev.maxLg) {
        bestByCode.set(c.code, { maxLg: lg, bestIdx: idx, anyAlt: prev.anyAlt || alt, isAlpha: c.isAlphanumeric, minVeto: Math.min(prev.minVeto, v) });
      } else {
        prev.anyAlt = prev.anyAlt || alt;
        prev.minVeto = Math.min(prev.minVeto, v);
      }
    }

    const thr = this.model.thresholds;

    if (webCodes.length === 1) {
      const wcode = webCodes[0];
      let hasConflict = false;
      for (const [ck, entry] of bestByCode.entries()) {
        if (ck !== wcode && entry.minVeto === 0 && entry.maxLg >= thr.conflictLogitQ10) {
          hasConflict = true; break;
        }
      }
      if (hasConflict) {
        return this.makeAnalysis("reject", null, null, 0, candAnalyses, ["webotp_body_conflict"], null);
      }
      const we = bestByCode.get(wcode);
      if (we) {
        const conf = sigmoidQ10(Math.max(we.maxLg, thr.acceptLogitQ10));
        const res = this.makeResult(doc, candidates, we.bestIdx, hits, webMatches, conf);
        return this.makeAnalysis("accept", res, null, conf, candAnalyses, ["webotp"], null);
      }
    }

    const ranked = Array.from(bestByCode.entries()).sort((a, b) => (b[1].maxLg - a[1].maxLg) || (a[1].bestIdx - b[1].bestIdx));
    const [topCode, top] = ranked[0];
    const secondLg = ranked.length > 1 ? ranked[1][1].maxLg : INT32_MIN;

    if (top.minVeto !== 0) {
      const reasons = VETO_NAMES.filter(([bit]) => (top.minVeto & bit) !== 0).map(([, name]) => name);
      return this.makeAnalysis("reject", null, null, 0, candAnalyses, reasons, null);
    }
    if (top.anyAlt) {
      return this.makeAnalysis("reject", null, null, 0, candAnalyses, ["alternative_conflict"], null);
    }

    const tf = featMatrix[top.bestIdx];
    const hasAnyEvidence =
      tf[F_SAME_STRONG_LR] > 0 || tf[F_SAME_SHORT_L] > 0 || tf[F_SAME_SHORT_R] > 0 ||
      tf[F_SAME_WEAK_L] > 0 || tf[F_SAME_WEAK_R] > 0 || tf[F_SAME_AUTH_L] > 0 ||
      tf[F_SAME_AUTH_R] > 0 || tf[F_SAME_CHANGE_CONTACT_L] > 0 || tf[F_CROSS_STRONG] > 0 ||
      tf[F_CROSS_AUTH] > 0 || tf[F_CROSS_REF_LABEL_L] > 0 || tf[F_HAS_BRACKET_LABEL_R] > 0 ||
      tf[F_IS_WEBOTP] > 0 || tf[F_HAS_BRAND_PREFIX] > 0;
    if (!hasAnyEvidence) {
      return this.makeAnalysis("reject", null, null, 0, candAnalyses, ["no_otp_evidence"], null);
    }

    if (top.isAlpha) {
      const hasAlphaEvidence =
        tf[F_SAME_STRONG_LR] > 0 || tf[F_SAME_SHORT_L] > 0 || tf[F_SAME_SHORT_R] > 0 ||
        tf[F_SAME_AUTH_L] > 0 || tf[F_SAME_AUTH_R] > 0 || tf[F_CROSS_STRONG] > 0 ||
        tf[F_HAS_BRACKET_LABEL_R] > 0;
      if (!hasAlphaEvidence) {
        return this.makeAnalysis("reject", null, null, 0, candAnalyses, ["insufficient_alpha_evidence"], null);
      }
    }

    const acceptT = top.isAlpha ? thr.acceptLogitAlphaQ10 : thr.acceptLogitQ10;
    if (top.maxLg >= acceptT) {
      if (secondLg >= thr.acceptLogitQ10 || (ranked.length > 1 && top.maxLg === secondLg)) {
        return this.makeAnalysis("reject", null, null, 0, candAnalyses, ["multiple_strong_candidates"], null);
      }
      if (secondLg >= thr.conflictLogitQ10 || (thr.minMarginQ10 > 0 && secondLg !== INT32_MIN && top.maxLg - secondLg < thr.minMarginQ10)) {
        return this.makeAnalysis("uncertain", null, null, sigmoidQ10(top.maxLg), candAnalyses, ["candidate_conflict"], buildEscalation(doc, candidates, vetoes));
      }
      const conf = sigmoidQ10(top.maxLg);
      const res = this.makeResult(doc, candidates, top.bestIdx, hits, webMatches, conf);
      return this.makeAnalysis("accept", res, null, conf, candAnalyses, ["gbdt_accept"], null);
    }

    if (!top.isAlpha && top.maxLg >= thr.floorLogitQ10) {
      const guess = secondLg >= thr.conflictLogitQ10 ? null : topCode;
      return this.makeAnalysis("uncertain", null, guess, sigmoidQ10(top.maxLg), candAnalyses, ["uncertain_score"], buildEscalation(doc, candidates, vetoes));
    }

    return this.makeAnalysis("reject", null, null, top.maxLg > INT32_MIN ? sigmoidQ10(top.maxLg) : 0, candAnalyses, ["below_threshold"], null);
  }

  private makeResult(
    doc: CanonDoc, candidates: Candidate[], winnerIdx: number, hits: LexiconHit[], webMatches: WebOtpMatch[], confidence: number,
  ): ExtractResult {
    const w = candidates[winnerIdx];
    return {
      code: w.code,
      rawCode: w.rawCode,
      span: { start: w.srcStart, end: w.srcEnd },
      provider: extractProvider(doc, candidates, winnerIdx, hits, webMatches),
      domain: extractDomain(webMatches, w.code),
      expiresIn: extractExpiresIn(doc, hits),
      intent: extractIntent(doc, hits),
      confidence,
    };
  }

  private makeAnalysis(
    decision: Decision,
    result: ExtractResult | null,
    bestGuess: string | null,
    confidence: number,
    candidates: CandidateAnalysis[],
    reasons: string[],
    esc: Escalation | null,
  ): Analysis {
    return {
      decision,
      result,
      bestGuess,
      confidence,
      candidates,
      reasons,
      escalation: () => esc,
    };
  }

  extract(text: string, options?: Options): ExtractResult | null {
    return this.analyze(text, options).result;
  }

  extractCode(text: string, options?: Options): string | null {
    return this.analyze(text, options).result?.code ?? null;
  }

  extractHtml(html: string, options?: Options): ExtractResult | null {
    return this.extract(html, { ...options, format: "html" });
  }

  analyzeHtml(html: string, options?: Options): Analysis {
    return this.analyze(html, { ...options, format: "html" });
  }
}

let defaultInst: Extractor | null = null;

export function getDefaultExtractor(): Extractor {
  if (!defaultInst) {
    defaultInst = Extractor.fromBytes(decodeBase64(MODEL_BASE64));
  }
  return defaultInst;
}

export function createExtractor(modelBytes?: Uint8Array): Extractor {
  return modelBytes ? Extractor.fromBytes(modelBytes) : getDefaultExtractor();
}

export function extractCode(text: string, options?: Options): string | null {
  return getDefaultExtractor().extractCode(text, options);
}

export function extract(text: string, options?: Options): ExtractResult | null {
  return getDefaultExtractor().extract(text, options);
}

export function analyze(text: string, options?: Options): Analysis {
  return getDefaultExtractor().analyze(text, options);
}

export function extractHtml(html: string, options?: Options): ExtractResult | null {
  return getDefaultExtractor().extractHtml(html, options);
}

export function analyzeHtml(html: string, options?: Options): Analysis {
  return getDefaultExtractor().analyzeHtml(html, options);
}
