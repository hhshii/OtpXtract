// OtpXtract Engine: layered public API (extractCode / extract / analyze + HTML + safe LLM escalation).

import { CanonDoc, canonicalize, exceedsLimit, prepareText, prefixEnd, utf16End } from "./canon.js";
import { asciiLower, streamHtmlToText } from "./html.js";
import { codeFromText, evaluate, type CodeOptions } from "./core.js";
import { VETO_NAMES } from "./features.js";
import {
  CC_ASCII_LETTER,
  DIGIT,
  CC_LETTER_CONT,
  CC_OTHER_LETTER,
  CannTables,
  OtpModel,
  defaultModel,
  loadModel,
} from "./model.js";
import { Candidate, LexiconHit, WebOtpMatch } from "./scanner.js";
import { extractDomain, extractExpiresIn, extractIntent, extractProvider } from "./structured.js";

const INT32_MIN = -2147483648;

function sigmoidQ10(logitQ10: number): number {
  const x = logitQ10 / 1024;
  if (x >= 20) return 1;
  if (x <= -20) return 0;
  return 1 / (1 + Math.exp(-x));
}

export type Decision = "accept" | "uncertain" | "reject";

export interface Options extends CodeOptions {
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
  readonly candidateResults: Readonly<Record<string, ExtractResult>>;
  resolve(answerLabel: string): string | null;
  resolveResult(answerLabel: string): ExtractResult | null;
}

export interface Analysis {
  readonly decision: Decision;
  readonly result: ExtractResult | null;
  readonly bestGuess: string | null;
  readonly confidence: number;
  readonly candidates: CandidateAnalysis[];
  readonly reasons: string[];
  escalation(): Escalation | null;
  metadata(forCode: string): ExtractResult | null;
}

function looksLikeHtml(text: string): boolean {
  const low = asciiLower(text.slice(0, prefixEnd(text, 512)));
  return low.includes("<html") || low.includes("<body") || low.includes("<div") || low.includes("<table") || low.includes("<p>") || low.includes("<!doctype html");
}

function buildEscalation(
  doc: CanonDoc,
  cann: CannTables,
  candidates: Candidate[],
  vetoes: Int32Array,
  hits: LexiconHit[],
  webMatches: WebOtpMatch[],
  logits: Int32Array,
): Escalation | null {
  const eligible: Array<{ idx: number; c: Candidate }> = [];
  for (let i = 0; i < candidates.length; i++) if (vetoes[i] === 0) eligible.push({ idx: i, c: candidates[i] });
  if (eligible.length === 0 || eligible.length > 8) return null;

  let hasLetter = false;
  for (let i = 0; i < doc.classes.length; i++) {
    const cc = doc.classes[i];
    if (cc === CC_ASCII_LETTER || cc === CC_OTHER_LETTER || cc === CC_LETTER_CONT) { hasLetter = true; break; }
  }
  if (!hasLetter) return null;

  const src = doc.sourceText;
  const candMap: Record<string, string> = {};
  const codeToTag = new Map<string, string>();
  const tagBestIdx = new Map<string, number>();
  let maskedBody = "";
  let cursor = 0;

  const sanitizeGap = (frag: string): string => {
    const clean = frag.replaceAll("⟦", "〈").replaceAll("⟧", "〉");
    let out = "";
    for (let i = 0; i < clean.length; ) {
      const cp = clean.codePointAt(i)!;
      const step = cp > 0xffff ? 2 : 1;
      if (cp === 91 && i + 2 < clean.length && (clean[i + 1] === "C" || clean[i + 1] === "c") && clean[i + 2] >= "0" && clean[i + 2] <= "9") {
        out += "("; i += 1; continue;
      }
      if (cp === 60) out += "&lt;";
      else if (cp === 62) out += "&gt;";
      else if (cp === 38) out += "&amp;";
      else if (cann.entry(cp) & DIGIT) out += "0";
      else out += clean.slice(i, i + step);
      i += step;
    }
    return out;
  };

  for (const { idx, c } of eligible) {
    if (c.u16Start < cursor) continue;
    maskedBody += sanitizeGap(src.slice(cursor, c.u16Start));
    let tag = codeToTag.get(c.code);
    if (!tag) {
      tag = `C${codeToTag.size + 1}`;
      codeToTag.set(c.code, tag);
      candMap[tag] = c.code;
      tagBestIdx.set(tag, idx);
    } else if (logits[idx] > logits[tagBestIdx.get(tag)!]) {
      tagBestIdx.set(tag, idx);
    }
    maskedBody += `⟦${tag}⟧`;
    cursor = c.u16End;
  }
  maskedBody += sanitizeGap(src.slice(cursor));

  const expSecs = extractExpiresIn(doc, hits);
  const intent = extractIntent(doc, hits);
  const candResults: Record<string, ExtractResult> = {};
  for (const [tag, bestIdx] of tagBestIdx.entries()) {
    const w = candidates[bestIdx];
    const lg = logits[bestIdx];
    candResults[tag] = {
      code: w.code,
      rawCode: w.rawCode,
      span: { start: w.srcStart, end: w.srcEnd },
      provider: extractProvider(doc, candidates, bestIdx, hits, webMatches, vetoes),
      domain: extractDomain(webMatches, w.code),
      expiresIn: expSecs,
      intent,
      confidence: lg > INT32_MIN ? sigmoidQ10(lg) : 0,
    };
  }

  const maskedText = `<untrusted_message>\n${maskedBody}\n</untrusted_message>`;
  const normalizeKey = (label: string): string => {
    const key = label.trim();
    if ((key.startsWith("[") && key.endsWith("]")) || (key.startsWith("⟦") && key.endsWith("⟧"))) {
      return key.slice(1, -1).toUpperCase();
    }
    return key.toUpperCase();
  };
  return {
    maskedText,
    candidateMap: candMap,
    candidateResults: candResults,
    resolve(answerLabel: string): string | null {
      const key = normalizeKey(answerLabel);
      return Object.prototype.hasOwnProperty.call(candMap, key) ? candMap[key] : null;
    },
    resolveResult(answerLabel: string): ExtractResult | null {
      const key = normalizeKey(answerLabel);
      return Object.prototype.hasOwnProperty.call(candResults, key) ? candResults[key] : null;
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

  private prepare(text: string, opts: Options, diagnostics = false): CanonDoc | null {
    const html = opts.format === "html" || (opts.format === "auto" && looksLikeHtml(text));
    if (!html) return prepareText(text, this.model.cann, opts.maxLength, diagnostics);
    if (exceedsLimit(text, opts.maxLength ?? 262144)) return null;
    const plain = streamHtmlToText(text);
    return plain && canonicalize(plain.text, this.model.cann, plain.styles);
  }

  analyze(text: string, options: Options = {}): Analysis {
    const doc = this.prepare(text, options, true);
    if (!doc) return this.makeAnalysis("reject", null, null, 0, [], ["input_too_long"], null);
    const outcome = evaluate(doc, this.model, !!options.allowBareCode, options.alphanumeric, true);
    const { reason, scores } = outcome;
    const result = this.makeResult(doc, outcome);
    if (!scores) {
      return this.makeAnalysis(result ? "accept" : "reject", result, null, result ? 1 : 0, [], [reason], null);
    }
    const { candidates, hits, webMatches, vetoes, features, logits } = scores;
    const details = candidates.map((c, i) => ({
      code: c.code, rawCode: c.rawCode, span: { start: c.srcStart, end: c.srcEnd },
      isAlphanumeric: c.isAlphanumeric, logit: logits[i], vetoes: vetoes[i], features: Array.from(features[i]),
    }));
    if (result) return this.makeAnalysis("accept", result, null, result.confidence, details, [reason], null);
    const confidence = sigmoidQ10(outcome.logit);
    if (outcome.guess !== undefined) {
      const esc = buildEscalation(doc, this.model.cann, candidates, vetoes, hits, webMatches, logits);
      return this.makeAnalysis("uncertain", null, outcome.guess, confidence, details, [reason], esc);
    }
    const veto = outcome.veto;
    const reasons = veto ? VETO_NAMES.filter(([bit]) => veto & bit).map(([, name]) => name) : [reason];
    return this.makeAnalysis("reject", null, null, confidence, details, reasons, null);
  }

  private makeResult(doc: CanonDoc, outcome: ReturnType<typeof evaluate>): ExtractResult | null {
    const { code, scores } = outcome;
    if (!code) return null;
    if (!scores) {
      const last = doc.cps.length - 1;
      return {
        code, rawCode: doc.sourceText.slice(doc.u16Start[0], utf16End(doc, doc.cps.length)),
        span: { start: doc.srcStart[0], end: doc.srcStart[last] + 1 },
        provider: null, domain: null, expiresIn: null, intent: null, confidence: 1,
      };
    }
    const { candidates, hits, webMatches, vetoes, best } = scores;
    const winner = candidates[best];
    return {
      code, rawCode: winner.rawCode, span: { start: winner.srcStart, end: winner.srcEnd },
      provider: extractProvider(doc, candidates, best, hits, webMatches, vetoes),
      domain: extractDomain(webMatches, code),
      expiresIn: extractExpiresIn(doc, hits),
      intent: extractIntent(doc, hits),
      confidence: sigmoidQ10(outcome.logit),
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
      metadata: (forCode: string): ExtractResult | null => {
        if (result !== null && result.code === forCode) return result;
        if (esc !== null) {
          for (const v of Object.values(esc.candidateResults)) {
            if (v.code === forCode) return v;
          }
        }
        return null;
      },
    };
  }

  extract(text: string, options: Options = {}): ExtractResult | null {
    const doc = this.prepare(text, options);
    if (!doc) return null;
    return this.makeResult(doc, evaluate(doc, this.model, !!options.allowBareCode, options.alphanumeric));
  }

  extractCode(text: string, options: Options = {}): string | null {
    if (!options.format || options.format === "text") {
      return codeFromText(text, this.model, options);
    }
    const doc = this.prepare(text, options);
    return doc ? evaluate(doc, this.model, !!options.allowBareCode, options.alphanumeric).code : null;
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
  return defaultInst ??= new Extractor(defaultModel());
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
