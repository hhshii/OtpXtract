"""OtpXtract Engine: layered public API (extract_code / extract / analyze + HTML + escalation)."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Dict, List, Optional, Tuple

from .canon import CanonDoc, canonicalize, stream_html_to_text
from .features import (
    F_CROSS_AUTH,
    F_CROSS_REF_LABEL_L,
    F_CROSS_STRONG,
    F_HAS_BRAND_PREFIX,
    F_HAS_BRACKET_LABEL_R,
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
    VETO_WEBOTP_CONFLICT,
    compute_vetoes_and_features,
)
from .model import (
    CC_ASCII_LETTER,
    CC_DIGIT,
    CC_LETTER_CONT,
    CC_OTHER_LETTER,
    CannTables,
    OtpModel,
    load_model,
)
from .scanner import (
    Candidate,
    LexiconHit,
    WebOtpMatch,
    scan_candidates,
    scan_lexicon,
    scan_webotp,
)
from .structured import extract_domain, extract_expires_in, extract_intent, extract_provider

INT32_MIN = -(1 << 31)


def _sigmoid_q10(logit_q10: int) -> float:
    x = logit_q10 / 1024.0
    if x >= 20.0:
        return 1.0
    if x <= -20.0:
        return 0.0
    return 1.0 / (1.0 + math.exp(-x))


@dataclass(frozen=True)
class Options:
    allow_bare_code: bool = False
    alphanumeric: Optional[bool] = None
    max_length: int = 4096
    format: str = "text"  # "text" | "html" | "auto"


@dataclass(frozen=True)
class Span:
    start: int
    end: int


@dataclass(frozen=True)
class ExtractResult:
    code: str
    raw_code: str
    span: Span
    provider: Optional[str]
    domain: Optional[str]
    expires_in: Optional[int]
    intent: Optional[str]
    confidence: float


@dataclass(frozen=True)
class CandidateAnalysis:
    code: str
    raw_code: str
    span: Span
    is_alphanumeric: bool
    logit: int
    vetoes: int
    features: Tuple[int, ...]


@dataclass(frozen=True)
class Escalation:
    masked_text: str
    candidate_map: Dict[str, str]
    candidate_results: Dict[str, ExtractResult]

    def resolve(self, answer_label: str) -> Optional[str]:
        key = answer_label.strip().strip("⟦⟧[]").upper()
        return self.candidate_map.get(key)

    def resolve_result(self, answer_label: str) -> Optional[ExtractResult]:
        key = answer_label.strip().strip("⟦⟧[]").upper()
        return self.candidate_results.get(key)


@dataclass(frozen=True)
class Analysis:
    decision: str  # "accept" | "uncertain" | "reject"
    result: Optional[ExtractResult]
    best_guess: Optional[str]
    confidence: float
    candidates: Tuple[CandidateAnalysis, ...]
    reasons: Tuple[str, ...]
    _escalation: Optional[Escalation] = None

    def escalation(self) -> Optional[Escalation]:
        return self._escalation

    def metadata(self, code: str) -> Optional[ExtractResult]:
        if self.result is not None and self.result.code == code:
            return self.result
        if self._escalation is not None:
            for res in self._escalation.candidate_results.values():
                if res.code == code:
                    return res
        return None


def _looks_like_html(text: str) -> bool:
    low = text[:512].lower()
    return ("<html" in low or "<body" in low or "<div" in low or "<table" in low or "<p>" in low or "<!doctype html" in low)


def _build_escalation(
    doc: CanonDoc,
    cann: CannTables,
    candidates: List[Candidate],
    vetoes: List[int],
    hits: List[LexiconHit],
    web_matches: List[WebOtpMatch],
    logits: List[int],
) -> Optional[Escalation]:
    """Build safe LLM escalation payload: escape literal placeholders, mask candidates as ⟦C1⟧..⟦Cn⟧, zero all Nd digits."""
    eligible_pairs = [(idx, c) for idx, (c, v) in enumerate(zip(candidates, vetoes)) if v == 0]
    if not eligible_pairs or len(eligible_pairs) > 8:
        return None
    # Require at least one letter in the message (reject pure-digit/symbol noise)
    has_letter = any(
        cc in (CC_ASCII_LETTER, CC_OTHER_LETTER, CC_LETTER_CONT) for cc in doc.classes
    )
    if not has_letter:
        return None

    src = doc.source_text
    # Deduplicate by span in source order
    ordered = sorted(eligible_pairs, key=lambda pair: pair[1].src_start)
    cand_map: Dict[str, str] = {}
    code_to_tag: Dict[str, str] = {}
    tag_best_idx: Dict[str, int] = {}
    pieces: List[str] = []
    cursor = 0

    def _sanitize_gap(frag: str) -> str:
        # Escape any literal ⟦C..⟧ or [C..] to avoid placeholder collision
        frag = frag.replace("⟦", "〈").replace("⟧", "〉")
        # Escape [C<digits>] and zero out ALL Unicode Nd decimal digits via CannTables.nd_digit
        out: List[str] = []
        i = 0
        nf = len(frag)
        while i < nf:
            ch = frag[i]
            if ch == "[" and i + 2 < nf and frag[i + 1] in ("C", "c") and "0" <= frag[i + 2] <= "9":
                out.append("(")
                i += 1
                continue
            if cann.nd_digit(ord(ch))[0] >= 0:
                out.append("0")
            else:
                out.append(ch)
            i += 1
        return "".join(out)

    for idx, c in ordered:
        if c.src_start < cursor:
            continue
        pieces.append(_sanitize_gap(src[cursor : c.src_start]))
        tag = code_to_tag.get(c.code)
        if tag is None:
            tag = f"C{len(cand_map) + 1}"
            code_to_tag[c.code] = tag
            cand_map[tag] = c.code
            tag_best_idx[tag] = idx
        elif logits[idx] > logits[tag_best_idx[tag]]:
            tag_best_idx[tag] = idx
        pieces.append(f"⟦{tag}⟧")
        cursor = c.src_end
    pieces.append(_sanitize_gap(src[cursor:]))

    exp_secs = extract_expires_in(doc, hits)
    intent = extract_intent(doc, hits)
    cand_results: Dict[str, ExtractResult] = {}
    for tag, best_idx in tag_best_idx.items():
        w = candidates[best_idx]
        lg = logits[best_idx]
        cand_results[tag] = ExtractResult(
            code=w.code,
            raw_code=w.raw_code,
            span=Span(w.src_start, w.src_end),
            provider=extract_provider(doc, candidates, best_idx, hits, web_matches, vetoes),
            domain=extract_domain(web_matches, w.code),
            expires_in=exp_secs,
            intent=intent,
            confidence=_sigmoid_q10(lg) if lg > INT32_MIN else 0.0,
        )

    masked = "<untrusted_message>\n" + "".join(pieces) + "\n</untrusted_message>"
    return Escalation(masked_text=masked, candidate_map=cand_map, candidate_results=cand_results)


class Extractor:
    """Stateless, thread-safe OTP extractor backed by an OtpModel."""

    def __init__(self, model: OtpModel) -> None:
        self.model = model

    @classmethod
    def from_bytes(cls, data: bytes) -> "Extractor":
        return cls(load_model(data))

    def analyze(self, text: str, options: Optional[Options] = None) -> Analysis:
        opts = options or Options()
        is_html = opts.format == "html" or (opts.format == "auto" and _looks_like_html(text))
        max_len = opts.max_length if opts.max_length != 4096 or not is_html else 262144
        if len(text) > max_len:
            return Analysis("reject", None, None, 0.0, (), ("input_too_long",), None)

        if is_html:
            plain, styles = stream_html_to_text(text)
            if len(plain) > 16384:
                return Analysis("reject", None, None, 0.0, (), ("input_too_long",), None)
            doc = canonicalize(plain, self.model.cann, styles)
        else:
            doc = canonicalize(text, self.model.cann)

        if not doc.cps:
            return Analysis("reject", None, None, 0.0, (), ("empty",), None)

        # Bare code check
        all_bare = all(
            cc == CC_DIGIT or cp in (32, 45) for cp, cc in zip(doc.cps, doc.classes)
        )
        if all_bare:
            digits = "".join(chr(cp) for cp, cc in zip(doc.cps, doc.classes) if cc == CC_DIGIT)
            scripts = {s for s, cc in zip(doc.digit_scripts, doc.classes) if cc == CC_DIGIT}
            if opts.allow_bare_code and len(scripts) == 1 and 4 <= len(digits) <= 8:
                res = ExtractResult(
                    code=digits,
                    raw_code=doc.source_text[doc.src_start[0] : doc.src_end[-1]],
                    span=Span(doc.src_start[0], doc.src_end[-1]),
                    provider=None,
                    domain=None,
                    expires_in=None,
                    intent=None,
                    confidence=1.0,
                )
                return Analysis("accept", res, None, 1.0, (), ("bare_code",), None)
            return Analysis("reject", None, None, 0.0, (), ("bare_code_disabled",), None)

        allow_alpha = self.model.default_alphanumeric if opts.alphanumeric is None else opts.alphanumeric

        # Fast-reject when no numeric/alphanumeric candidate can possibly exist
        if (not allow_alpha and doc.digit_count < 4) or doc.digit_count == 0:
            return Analysis("reject", None, None, 0.0, (), ("no_candidates",), None)

        hits = scan_lexicon(doc, self.model.automaton)
        web_matches = scan_webotp(doc) if (doc.has_at and doc.has_hash) else []
        candidates = scan_candidates(doc, hits, allow_alphanumeric=allow_alpha)

        if not candidates:
            return Analysis("reject", None, None, 0.0, (), ("no_candidates",), None)
        if len(candidates) > self.model.thresholds.max_candidates * 2:
            return Analysis("reject", None, None, 0.0, (), ("too_many_candidates",), None)

        vetoes, feat_matrix = compute_vetoes_and_features(
            doc,
            candidates,
            hits,
            web_matches,
            same_clause_max_w=self.model.same_clause_max_width,
            cross_clause_max_w=self.model.cross_clause_max_width,
        )

        # Score every candidate with integer Q10 GBDT
        head = self.model.code_head
        logits: List[int] = []
        cand_analyses: List[CandidateAnalysis] = []
        for idx, cand in enumerate(candidates):
            v = vetoes[idx]
            f = feat_matrix[idx]
            logit = INT32_MIN if v != 0 else head.score_q10(f)
            logits.append(logit)
            cand_analyses.append(
                CandidateAnalysis(
                    code=cand.code,
                    raw_code=cand.raw_code,
                    span=Span(cand.src_start, cand.src_end),
                    is_alphanumeric=cand.is_alphanumeric,
                    logit=logit,
                    vetoes=v,
                    features=tuple(f),
                )
            )

        # WebOTP deterministic check
        web_codes = sorted({w.code for w in web_matches})
        if len(web_codes) > 1:
            return Analysis("reject", None, None, 0.0, tuple(cand_analyses), ("webotp_conflict",), None)

        # Deduplicate by normalized code, keeping best logit & representative index
        best_by_code: Dict[str, Tuple[int, int, bool, bool, int]] = {}
        # value -> (max_logit, best_idx, any_alt, is_alpha, min_veto)
        for idx, cand in enumerate(candidates):
            lg = logits[idx]
            alt = feat_matrix[idx][F_IS_ALTERNATIVE] == 1
            v = vetoes[idx]
            prev = best_by_code.get(cand.code)
            if prev is None:
                best_by_code[cand.code] = (lg, idx, alt, cand.is_alphanumeric, v)
            else:
                p_lg, p_idx, p_alt, p_alpha, p_v = prev
                if lg > p_lg:
                    best_by_code[cand.code] = (lg, idx, p_alt or alt, cand.is_alphanumeric, min(p_v, v))
                else:
                    best_by_code[cand.code] = (p_lg, p_idx, p_alt or alt, p_alpha, min(p_v, v))

        thr = self.model.thresholds

        # If single WebOTP code exists, check for conflicting strong non-WebOTP candidate
        if len(web_codes) == 1:
            wcode = web_codes[0]
            has_conflict = False
            for code_k, (lg, _, _, _, v) in best_by_code.items():
                if code_k != wcode and v == 0 and lg >= thr.conflict_logit_q10:
                    has_conflict = True
                    break
            if has_conflict:
                return Analysis("reject", None, None, 0.0, tuple(cand_analyses), ("webotp_body_conflict",), None)
            if wcode in best_by_code:
                w_lg, w_idx, _, _, _ = best_by_code[wcode]
                conf = _sigmoid_q10(max(w_lg, thr.accept_logit_q10))
                res = self._make_result(doc, candidates, w_idx, hits, web_matches, vetoes, conf)
                return Analysis("accept", res, None, conf, tuple(cand_analyses), ("webotp",), None)

        # Rank unique codes by logit descending
        ranked = sorted(best_by_code.items(), key=lambda kv: (-kv[1][0], kv[1][1]))
        top_code, (top_lg, top_idx, top_alt, top_alpha, top_v) = ranked[0]
        second_lg = ranked[1][1][0] if len(ranked) > 1 else INT32_MIN

        if top_v != 0:
            reasons = [name for bit, name in VETO_NAMES if top_v & bit]
            return Analysis("reject", None, None, 0.0, tuple(cand_analyses), tuple(reasons), None)

        if top_alt:
            return Analysis("reject", None, None, 0.0, tuple(cand_analyses), ("alternative_conflict",), None)

        # Structural zero-evidence guardrail: never accept a candidate with ZERO OTP evidence
        top_feats = feat_matrix[top_idx]
        has_any_evidence = (
            top_feats[F_SAME_STRONG_LR] > 0
            or top_feats[F_SAME_SHORT_L] > 0
            or top_feats[F_SAME_SHORT_R] > 0
            or top_feats[F_SAME_WEAK_L] > 0
            or top_feats[F_SAME_WEAK_R] > 0
            or top_feats[F_SAME_AUTH_L] > 0
            or top_feats[F_SAME_AUTH_R] > 0
            or top_feats[F_SAME_CHANGE_CONTACT_L] > 0
            or top_feats[F_CROSS_STRONG] > 0
            or top_feats[F_CROSS_AUTH] > 0
            or top_feats[F_CROSS_REF_LABEL_L] > 0
            or top_feats[F_HAS_BRACKET_LABEL_R] > 0
            or top_feats[F_IS_WEBOTP] > 0
            or top_feats[F_HAS_BRAND_PREFIX] > 0
        )
        if not has_any_evidence:
            return Analysis("reject", None, None, 0.0, tuple(cand_analyses), ("no_otp_evidence",), None)

        if top_alpha:
            # Alphanumeric requires explicit label or active auth context (never bare passive/weak)
            has_alpha_evidence = (
                top_feats[F_SAME_STRONG_LR] > 0
                or top_feats[F_SAME_SHORT_L] > 0
                or top_feats[F_SAME_SHORT_R] > 0
                or top_feats[F_SAME_AUTH_L] > 0
                or top_feats[F_SAME_AUTH_R] > 0
                or top_feats[F_CROSS_STRONG] > 0
                or top_feats[F_HAS_BRACKET_LABEL_R] > 0
            )
            if not has_alpha_evidence:
                return Analysis("reject", None, None, 0.0, tuple(cand_analyses), ("insufficient_alpha_evidence",), None)

        accept_t = thr.accept_logit_alpha_q10 if top_alpha else thr.accept_logit_q10

        if top_lg >= accept_t:
            if second_lg >= thr.accept_logit_q10 or (len(ranked) > 1 and top_lg == second_lg):
                return Analysis("reject", None, None, 0.0, tuple(cand_analyses), ("multiple_strong_candidates",), None)
            if second_lg >= thr.conflict_logit_q10 or (thr.min_margin_q10 > 0 and second_lg != INT32_MIN and top_lg - second_lg < thr.min_margin_q10):
                esc = _build_escalation(doc, self.model.cann, candidates, vetoes, hits, web_matches, logits)
                return Analysis("uncertain", None, None, _sigmoid_q10(top_lg), tuple(cand_analyses), ("candidate_conflict",), esc)
            conf = _sigmoid_q10(top_lg)
            res = self._make_result(doc, candidates, top_idx, hits, web_matches, vetoes, conf)
            return Analysis("accept", res, None, conf, tuple(cand_analyses), ("gbdt_accept",), None)

        if not top_alpha and top_lg >= thr.floor_logit_q10:
            esc = _build_escalation(doc, self.model.cann, candidates, vetoes, hits, web_matches, logits)
            guess = None if second_lg >= thr.conflict_logit_q10 else top_code
            return Analysis("uncertain", None, guess, _sigmoid_q10(top_lg), tuple(cand_analyses), ("uncertain_score",), esc)

        return Analysis("reject", None, None, _sigmoid_q10(top_lg) if top_lg > INT32_MIN else 0.0, tuple(cand_analyses), ("below_threshold",), None)

    def _make_result(
        self,
        doc: CanonDoc,
        candidates: List[Candidate],
        winner_idx: int,
        hits: List[LexiconHit],
        web_matches: List[WebOtpMatch],
        vetoes: List[int],
        confidence: float,
    ) -> ExtractResult:
        winner = candidates[winner_idx]
        return ExtractResult(
            code=winner.code,
            raw_code=winner.raw_code,
            span=Span(winner.src_start, winner.src_end),
            provider=extract_provider(doc, candidates, winner_idx, hits, web_matches, vetoes),
            domain=extract_domain(web_matches, winner.code),
            expires_in=extract_expires_in(doc, hits),
            intent=extract_intent(doc, hits),
            confidence=confidence,
        )

    def extract(self, text: str, options: Optional[Options] = None) -> Optional[ExtractResult]:
        return self.analyze(text, options).result

    def extract_code(self, text: str, options: Optional[Options] = None) -> Optional[str]:
        opts = options or Options()
        is_html = opts.format == "html" or (opts.format == "auto" and _looks_like_html(text))
        max_len = opts.max_length if opts.max_length is not None else (262144 if is_html else 4096)
        if len(text) > max_len:
            return None
        if is_html:
            plain, styles = stream_html_to_text(text)
            if len(plain) > 16384:
                return None
            doc = canonicalize(plain, self.model.cann, styles)
        else:
            doc = canonicalize(text, self.model.cann)
        if not doc.cps:
            return None
        all_bare = True
        for cp, cc in zip(doc.cps, doc.classes):
            if cc != CC_DIGIT and cp != 32 and cp != 45:
                all_bare = False
                break
        if all_bare:
            if not opts.allow_bare_code:
                return None
            digits = "".join(chr(cp) for cp, cc in zip(doc.cps, doc.classes) if cc == CC_DIGIT)
            scripts = {s for s, cc in zip(doc.digit_scripts, doc.classes) if cc == CC_DIGIT}
            return digits if len(scripts) == 1 and 4 <= len(digits) <= 8 else None

        allow_alpha = self.model.default_alphanumeric if opts.alphanumeric is None else opts.alphanumeric
        if (not allow_alpha and doc.digit_count < 4) or doc.digit_count == 0:
            return None

        hits = scan_lexicon(doc, self.model.automaton)
        web_matches = scan_webotp(doc) if (doc.has_at and doc.has_hash) else []
        candidates = scan_candidates(doc, hits, allow_alphanumeric=allow_alpha)
        if not candidates or len(candidates) > self.model.thresholds.max_candidates * 2:
            return None

        vetoes, feat_matrix = compute_vetoes_and_features(
            doc, candidates, hits, web_matches,
            same_clause_max_w=self.model.same_clause_max_width,
            cross_clause_max_w=self.model.cross_clause_max_width,
        )
        head = self.model.code_head
        logits = [INT32_MIN if vetoes[i] != 0 else head.score_q10(feat_matrix[i]) for i in range(len(candidates))]
        web_codes = sorted({w.code for w in web_matches}) if web_matches else []
        if len(web_codes) > 1:
            return None

        best_by_code: Dict[str, Tuple[int, int, bool, bool, int]] = {}
        for idx, cand in enumerate(candidates):
            lg = logits[idx]
            alt = feat_matrix[idx][F_IS_ALTERNATIVE] == 1
            v = vetoes[idx]
            prev = best_by_code.get(cand.code)
            if prev is None:
                best_by_code[cand.code] = (lg, idx, alt, cand.is_alphanumeric, v)
            else:
                p_lg, p_idx, p_alt, p_alpha, p_v = prev
                if lg > p_lg:
                    best_by_code[cand.code] = (lg, idx, p_alt or alt, cand.is_alphanumeric, min(p_v, v))
                else:
                    best_by_code[cand.code] = (p_lg, p_idx, p_alt or alt, p_alpha, min(p_v, v))

        thr = self.model.thresholds
        if len(web_codes) == 1:
            wcode = web_codes[0]
            for code_k, (lg, _, _, _, v) in best_by_code.items():
                if code_k != wcode and v == 0 and lg >= thr.conflict_logit_q10:
                    return None
            return wcode if wcode in best_by_code else None

        ranked = sorted(best_by_code.items(), key=lambda kv: (-kv[1][0], kv[1][1]))
        top_code, (top_lg, top_idx, top_alt, top_alpha, top_v) = ranked[0]
        second_lg = ranked[1][1][0] if len(ranked) > 1 else INT32_MIN
        if top_v != 0 or top_alt:
            return None
        tf = feat_matrix[top_idx]
        if not (
            tf[F_SAME_STRONG_LR] or tf[F_SAME_SHORT_L] or tf[F_SAME_SHORT_R]
            or tf[F_SAME_WEAK_L] or tf[F_SAME_WEAK_R] or tf[F_SAME_AUTH_L] or tf[F_SAME_AUTH_R]
            or tf[F_SAME_CHANGE_CONTACT_L] or tf[F_CROSS_STRONG] or tf[F_CROSS_AUTH]
            or tf[F_CROSS_REF_LABEL_L] or tf[F_HAS_BRACKET_LABEL_R] or tf[F_IS_WEBOTP] or tf[F_HAS_BRAND_PREFIX]
        ):
            return None
        if top_alpha and not (
            tf[F_SAME_STRONG_LR] or tf[F_SAME_SHORT_L] or tf[F_SAME_SHORT_R]
            or tf[F_SAME_AUTH_L] or tf[F_SAME_AUTH_R] or tf[F_CROSS_STRONG] or tf[F_HAS_BRACKET_LABEL_R]
        ):
            return None
        accept_t = thr.accept_logit_alpha_q10 if top_alpha else thr.accept_logit_q10
        if top_lg < accept_t:
            return None
        if second_lg >= thr.accept_logit_q10 or (len(ranked) > 1 and top_lg == second_lg):
            return None
        if second_lg >= thr.conflict_logit_q10 or (thr.min_margin_q10 > 0 and second_lg != INT32_MIN and top_lg - second_lg < thr.min_margin_q10):
            return None
        return top_code

    def extract_html(self, html: str, options: Optional[Options] = None) -> Optional[ExtractResult]:
        base = options or Options()
        return self.extract(
            html,
            Options(
                allow_bare_code=base.allow_bare_code,
                alphanumeric=base.alphanumeric,
                max_length=base.max_length if base.max_length != 4096 else 262144,
                format="html",
            ),
        )

    def analyze_html(self, html: str, options: Optional[Options] = None) -> Analysis:
        base = options or Options()
        return self.analyze(
            html,
            Options(
                allow_bare_code=base.allow_bare_code,
                alphanumeric=base.alphanumeric,
                max_length=base.max_length if base.max_length != 4096 else 262144,
                format="html",
            ),
        )


_DEFAULT_EXTRACTOR: Optional[Extractor] = None


def default_extractor() -> Extractor:
    global _DEFAULT_EXTRACTOR
    if _DEFAULT_EXTRACTOR is None:
        from ._model_data import MODEL_BYTES
        _DEFAULT_EXTRACTOR = Extractor.from_bytes(MODEL_BYTES)
    return _DEFAULT_EXTRACTOR


def create_extractor(model_bytes: Optional[bytes] = None) -> Extractor:
    if model_bytes is None:
        return default_extractor()
    return Extractor.from_bytes(model_bytes)


def extract_code(text: str, options: Optional[Options] = None) -> Optional[str]:
    return default_extractor().extract_code(text, options)


def extract(text: str, options: Optional[Options] = None) -> Optional[ExtractResult]:
    return default_extractor().extract(text, options)


def analyze(text: str, options: Optional[Options] = None) -> Analysis:
    return default_extractor().analyze(text, options)


def extract_html(html: str, options: Optional[Options] = None) -> Optional[ExtractResult]:
    return default_extractor().extract_html(html, options)


def analyze_html(html: str, options: Optional[Options] = None) -> Analysis:
    return default_extractor().analyze_html(html, options)
