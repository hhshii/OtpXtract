"""OtpXtract Engine: layered public API (extract_code / extract / analyze + HTML + escalation)."""

from __future__ import annotations

from dataclasses import dataclass, replace
import math
from typing import Dict, List, Literal, Optional, Tuple, Union, cast

from .canon import CanonDoc, _ascii_lower, canonicalize, stream_html_to_text
from .features import (
    F_CROSS_AUTH, F_CROSS_REF_LABEL_L, F_CROSS_STRONG, F_HAS_BRACKET_LABEL_R, F_HAS_BRAND_PREFIX,
    F_IS_ALTERNATIVE, F_IS_WEBOTP, F_SAME_AUTH_L, F_SAME_AUTH_R, F_SAME_CHANGE_CONTACT_L,
    F_SAME_SHORT_L, F_SAME_SHORT_R, F_SAME_STRONG_LR, F_SAME_WEAK_L, F_SAME_WEAK_R,
    VETO_NAMES, compute_vetoes_and_features, cross_bounds,
)
from .model import CAT_AUTH_PURPOSE, CAT_CHANGE_CONTACT, CC_ASCII_LETTER, CC_DIGIT, CC_LETTER_CONT, CannTables, OtpModel, load_model
from .scanner import Candidate, LexiconHit, WebOtpMatch, scan_candidates, scan_lexicon, scan_webotp
from .structured import extract_domain, extract_expires_in, extract_intent, extract_provider

INT32_MIN = -(1 << 31)
_HTML_CUES = ("<html", "<body", "<div", "<table", "<p>", "<!doctype html")


def _sigmoid_q10(q: int) -> float:
    x = q / 1024.0
    return 1.0 if x >= 20.0 else 0.0 if x <= -20.0 else 1.0 / (1.0 + math.exp(-x))


@dataclass(frozen=True)
class Options:
    allow_bare_code: bool = False; alphanumeric: Optional[bool] = None; max_length: Optional[int] = None; format: str = "text"


_DEFAULT_OPTIONS = Options()


@dataclass(frozen=True)
class Span:
    start: int; end: int


@dataclass(frozen=True)
class ExtractResult:
    code: str; raw_code: str; span: Span; provider: Optional[str]; domain: Optional[str]
    expires_in: Optional[int]; intent: Optional[str]; confidence: float


@dataclass(frozen=True)
class CandidateAnalysis:
    code: str; raw_code: str; span: Span; is_alphanumeric: bool; logit: int; vetoes: int; features: Tuple[int, ...]


@dataclass(frozen=True)
class Escalation:
    masked_text: str; candidate_map: Dict[str, str]; candidate_results: Dict[str, ExtractResult]

    @staticmethod
    def _key(label: str) -> str:
        k = label.strip()
        return (k[1:-1] if (k.startswith("[") and k.endswith("]")) or (k.startswith("⟦") and k.endswith("⟧")) else k).upper()

    def resolve(self, answer_label: str) -> Optional[str]: return self.candidate_map.get(self._key(answer_label))
    def resolve_result(self, answer_label: str) -> Optional[ExtractResult]: return self.candidate_results.get(self._key(answer_label))


@dataclass(frozen=True)
class Analysis:
    decision: str; result: Optional[ExtractResult]; best_guess: Optional[str]; confidence: float
    candidates: Tuple[CandidateAnalysis, ...]; reasons: Tuple[str, ...]; _escalation: Optional[Escalation] = None

    def escalation(self) -> Optional[Escalation]: return self._escalation
    def metadata(self, code: str) -> Optional[ExtractResult]:
        if self.result is not None and self.result.code == code: return self.result
        return next((r for r in self._escalation.candidate_results.values() if r.code == code), None) if self._escalation else None


def _looks_like_html(text: str) -> bool:
    low = _ascii_lower(text[:512])
    return any(cue in low for cue in _HTML_CUES)


def _build_escalation(
    doc: CanonDoc, cann: CannTables, candidates: List[Candidate], vetoes: List[int],
    hits: List[LexiconHit], web_matches: List[WebOtpMatch], logits: List[int],
) -> Optional[Escalation]:
    eligible = [(idx, c) for idx, (c, v) in enumerate(zip(candidates, vetoes)) if v == 0]
    if not eligible or len(eligible) > 8 or not any(CC_ASCII_LETTER <= cc <= CC_LETTER_CONT for cc in doc.classes): return None
    src, cand_map, code_to_tag, tag_best_idx, pieces, cursor = doc.source_text, {}, {}, {}, [], 0

    def _sanitize_gap(frag: str) -> str:
        frag = frag.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("⟦", "〈").replace("⟧", "〉")
        return "".join("(" if ch == "[" and i + 2 < len(frag) and frag[i + 1] in "Cc" and "0" <= frag[i + 2] <= "9"
                       else ("0" if cann.nd_digit(ord(ch))[0] >= 0 else ch) for i, ch in enumerate(frag))

    for idx, c in eligible:
        if c.src_start < cursor: continue
        pieces.append(_sanitize_gap(src[cursor : c.src_start]))
        tag = code_to_tag.get(c.code)
        if tag is None:
            tag = f"C{len(cand_map) + 1}"; code_to_tag[c.code] = tag; cand_map[tag] = c.code; tag_best_idx[tag] = idx
        elif logits[idx] > logits[tag_best_idx[tag]]: tag_best_idx[tag] = idx
        pieces.append(f"⟦{tag}⟧"); cursor = c.src_end
    pieces.append(_sanitize_gap(src[cursor:]))
    exp_secs, intent = extract_expires_in(doc, hits), extract_intent(doc, hits)
    cand_results = {
        tag: ExtractResult(w.code, w.raw_code, Span(w.src_start, w.src_end), extract_provider(doc, candidates, bi, hits, web_matches, vetoes),
                           extract_domain(web_matches, w.code), exp_secs, intent, _sigmoid_q10(logits[bi]) if logits[bi] > INT32_MIN else 0.0)
        for tag, bi in tag_best_idx.items() for w in (candidates[bi],)
    }
    return Escalation("<untrusted_message>\n" + "".join(pieces) + "\n</untrusted_message>", cand_map, cand_results)


class Extractor:
    """Stateless, thread-safe OTP extractor backed by an OtpModel."""
    def __init__(self, model: OtpModel) -> None: self.model = model
    @classmethod
    def from_bytes(cls, data: bytes) -> "Extractor": return cls(load_model(data))
    def analyze(self, text: str, options: Optional[Options] = None) -> Analysis: return cast(Analysis, self._run(text, options or _DEFAULT_OPTIONS, "analyze"))
    def extract(self, text: str, options: Optional[Options] = None) -> Optional[ExtractResult]: return cast(Optional[ExtractResult], self._run(text, options or _DEFAULT_OPTIONS, "extract"))
    def extract_code(self, text: str, options: Optional[Options] = None) -> Optional[str]: return cast(Optional[str], self._run(text, options or _DEFAULT_OPTIONS, "code"))
    def extract_html(self, html: str, options: Optional[Options] = None) -> Optional[ExtractResult]: return self.extract(html, replace(options or _DEFAULT_OPTIONS, format="html"))
    def analyze_html(self, html: str, options: Optional[Options] = None) -> Analysis: return self.analyze(html, replace(options or _DEFAULT_OPTIONS, format="html"))

    def _run(self, text: str, opts: Options, mode: Literal["code", "extract", "analyze"]) -> Optional[Union[str, ExtractResult, Analysis]]:
        full, analyses = mode == "analyze", ()
        def reject(reason: str, confidence: float = 0.0) -> Optional[Analysis]:
            return Analysis("reject", None, None, confidence, analyses, (reason,)) if full else None

        is_html = opts.format == "html" or (opts.format == "auto" and _looks_like_html(text))
        limit = opts.max_length if opts.max_length is not None else (262144 if is_html else 4096)
        if len(text) > limit: return reject("input_too_long")
        if is_html:
            plain = stream_html_to_text(text, limit=16384)
            if plain is None: return reject("input_too_long")
            text, styles = plain
        else: styles = None

        if not full and text.isascii() and not any(d in text for d in "0123456789"): return None
        doc = canonicalize(text, self.model.cann, styles)
        if not doc.cps: return reject("empty")
        if (doc.classes[0] == CC_DIGIT or doc.cps[0] == 45) and all(cc == CC_DIGIT or cp in (32, 45) for cp, cc in zip(doc.cps, doc.classes)):
            if not opts.allow_bare_code or not 4 <= doc.digit_count <= 8 or len(set(doc.digit_scripts) - {0}) != 1: return reject("bare_code_disabled")
            code = "".join(chr(cp) for cp, cc in zip(doc.cps, doc.classes) if cc == CC_DIGIT)
            if mode == "code": return code
            span = Span(doc.src_start[0], doc.src_start[-1] + 1)
            res = ExtractResult(code, text[span.start : span.end], span, None, None, None, None, 1.0)
            return Analysis("accept", res, None, 1.0, (), ("bare_code",)) if full else res

        allow_alpha = self.model.default_alphanumeric if opts.alphanumeric is None else opts.alphanumeric
        if doc.digit_count < (1 if allow_alpha else 4): return reject("no_candidates")
        thr = self.model.thresholds; cand_limit = thr.max_candidates * 2
        if not full and len(doc.cps) > 384:
            candidates = scan_candidates(doc, self.model.automaton, allow_alphanumeric=allow_alpha, limit=cand_limit)
            if not candidates or len(candidates) > cand_limit: return None
            if mode == "code" and len(candidates) == 1:
                w_s, w_e = cross_bounds(doc, 0, candidates[0].start_cp, candidates[0].end_cp, len(doc.cps), self.model.cross_clause_max_width)
                hits = scan_lexicon(doc, self.model.automaton, w_s, w_e)
            else: hits = scan_lexicon(doc, self.model.automaton)
            if not (doc.has_at and doc.has_hash) and not any(c.brand_prefix is not None for c in candidates) and not any(h[0] <= CAT_AUTH_PURPOSE or h[0] == CAT_CHANGE_CONTACT for h in hits): return None
        else:
            hits = scan_lexicon(doc, self.model.automaton)
            if not full and not (doc.has_at and doc.has_hash) and 45 not in doc.cps and not any(h[0] <= CAT_AUTH_PURPOSE or h[0] == CAT_CHANGE_CONTACT for h in hits): return None
            candidates = scan_candidates(doc, hits, allow_alphanumeric=allow_alpha, limit=cand_limit)
        if not candidates: return reject("no_candidates")
        if len(candidates) > cand_limit: return reject("too_many_candidates")

        web_matches = scan_webotp(doc, candidates)
        vetoes, features = compute_vetoes_and_features(
            doc, candidates, hits, web_matches, self.model.same_clause_max_width, self.model.cross_clause_max_width,
            skip_vetoed_features=(mode == "code" and not web_matches),
        )
        if mode == "code" and not web_matches and not features: return None

        head = self.model.code_head
        single_code = mode == "code" and len(candidates) == 1 and not web_matches and thr.accept_logit_q10 > INT32_MIN and thr.conflict_logit_q10 > INT32_MIN
        logits = [] if single_code else [INT32_MIN if v else head.score_q10(f) for v, f in zip(vetoes, features)]
        if full:
            analyses = tuple(CandidateAnalysis(c.code, c.raw_code, Span(c.src_start, c.src_end), c.is_alphanumeric, lg, v, tuple(f))
                             for c, lg, v, f in zip(candidates, logits, vetoes, features))

        def accept(index: int, logit: int, reason: str) -> Union[str, ExtractResult, Analysis]:
            w = candidates[index]
            if mode == "code": return w.code
            conf = _sigmoid_q10(logit)
            res = ExtractResult(w.code, w.raw_code, Span(w.src_start, w.src_end), extract_provider(doc, candidates, index, hits, web_matches, vetoes),
                                extract_domain(web_matches, w.code), extract_expires_in(doc, hits), extract_intent(doc, hits), conf)
            return Analysis("accept", res, None, conf, analyses, (reason,)) if full else res

        if web_matches:
            code = web_matches[0].code
            if any(w.code != code for w in web_matches): return reject("webotp_conflict")
            match = None
            for i, c in enumerate(candidates):
                if c.code == code:
                    if match is None or logits[i] > logits[match]: match = i
                elif not vetoes[i] and logits[i] >= thr.conflict_logit_q10: return reject("webotp_body_conflict")
            return reject("webotp_conflict") if match is None else accept(match, max(logits[match], thr.accept_logit_q10), "webotp")

        best = 0 if len(candidates) == 1 else max(range(len(logits)), key=logits.__getitem__)
        top, f, veto = candidates[best], features[best], vetoes[best]
        alternative, second = f[F_IS_ALTERNATIVE], INT32_MIN
        if len(candidates) > 1:
            for i, c in enumerate(candidates):
                if c.code == top.code: veto = min(veto, vetoes[i]); alternative |= features[i][F_IS_ALTERNATIVE]
                elif logits[i] > second: second = logits[i]
        if veto: return Analysis("reject", None, None, 0.0, analyses, tuple(n for b, n in VETO_NAMES if veto & b)) if full else None
        if alternative: return reject("alternative_conflict")
        if not (f[F_SAME_STRONG_LR] or f[F_SAME_SHORT_L] or f[F_SAME_SHORT_R] or f[F_SAME_AUTH_L] or f[F_SAME_AUTH_R] or f[F_CROSS_STRONG] or f[F_HAS_BRACKET_LABEL_R]):
            if not (f[F_SAME_WEAK_L] or f[F_SAME_WEAK_R] or f[F_SAME_CHANGE_CONTACT_L] or f[F_CROSS_AUTH] or f[F_CROSS_REF_LABEL_L] or f[F_IS_WEBOTP] or f[F_HAS_BRAND_PREFIX]):
                return reject("no_otp_evidence")
            if top.is_alphanumeric: return reject("insufficient_alpha_evidence")

        threshold = thr.accept_logit_alpha_q10 if top.is_alphanumeric else thr.accept_logit_q10
        if single_code: return top.code if head.meets_threshold(f, threshold) else None
        logit, conflict = logits[best], second >= thr.conflict_logit_q10
        if logit >= threshold:
            if second >= thr.accept_logit_q10 or second == logit: return reject("multiple_strong_candidates")
            if not conflict and (second == INT32_MIN or logit - second >= thr.min_margin_q10): return accept(best, logit, "gbdt_accept")
            reason, guess = "candidate_conflict", None
        elif not top.is_alphanumeric and logit >= thr.floor_logit_q10:
            reason, guess = "uncertain_score", None if conflict else top.code
        else: return reject("below_threshold", _sigmoid_q10(logit))
        if not full: return None
        return Analysis("uncertain", None, guess, _sigmoid_q10(logit), analyses, (reason,),
                        _build_escalation(doc, self.model.cann, candidates, vetoes, hits, web_matches, logits))


_DEFAULT_EXTRACTOR: Optional[Extractor] = None


def default_extractor() -> Extractor:
    global _DEFAULT_EXTRACTOR
    if _DEFAULT_EXTRACTOR is None:
        from ._model_data import MODEL_BYTES
        _DEFAULT_EXTRACTOR = Extractor.from_bytes(MODEL_BYTES)
    return _DEFAULT_EXTRACTOR


def create_extractor(model_bytes: Optional[bytes] = None) -> Extractor: return default_extractor() if model_bytes is None else Extractor.from_bytes(model_bytes)
def extract_code(text: str, options: Optional[Options] = None) -> Optional[str]: return default_extractor().extract_code(text, options)
def extract(text: str, options: Optional[Options] = None) -> Optional[ExtractResult]: return default_extractor().extract(text, options)
def analyze(text: str, options: Optional[Options] = None) -> Analysis: return default_extractor().analyze(text, options)
def extract_html(html: str, options: Optional[Options] = None) -> Optional[ExtractResult]: return default_extractor().extract_html(html, options)
def analyze_html(html: str, options: Optional[Options] = None) -> Analysis: return default_extractor().analyze_html(html, options)
