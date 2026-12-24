"""Two-pass hard vetoes and 48-dim u8 closeness feature extraction (FeatureSet 1).

100% pure integer arithmetic; zero floats, zero regex, zero platform Unicode APIs.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

from .canon import (
    STYLE_BOLD,
    STYLE_CENTERED,
    STYLE_CODE_TAG,
    STYLE_IN_LINK,
    STYLE_ISOLATED_BLOCK,
    STYLE_LARGE_FONT,
    CanonDoc,
)
from .model import (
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
    CC_CLOSE_BRACKET,
    CC_COLON,
    CC_CURRENCY,
    CC_NEWLINE,
    CC_OPEN_BRACKET,
    CC_SPACE,
    FEATURE_COUNT,
)
from .scanner import Candidate, LexiconHit, WebOtpMatch, _is_in_url_or_email_or_mustache

# Hard veto bitmask flags
VETO_IN_URL = 1 << 0
VETO_DESTINATION = 1 << 1
VETO_CURRENCY = 1 << 2
VETO_REF_DIRECT = 1 << 3
VETO_OTHER_PURPOSE = 1 << 4
VETO_DATE_PHONE = 1 << 5
VETO_LIST_MEMBER = 1 << 6
VETO_ALPHANUM_NOISE = 1 << 7
VETO_WEBOTP_CONFLICT = 1 << 8

VETO_NAMES = (
    (VETO_IN_URL, "in_url"),
    (VETO_DESTINATION, "destination"),
    (VETO_CURRENCY, "currency"),
    (VETO_REF_DIRECT, "ref_direct"),
    (VETO_OTHER_PURPOSE, "other_purpose"),
    (VETO_DATE_PHONE, "date_phone"),
    (VETO_LIST_MEMBER, "list_member"),
    (VETO_ALPHANUM_NOISE, "alphanum_noise"),
    (VETO_WEBOTP_CONFLICT, "webotp_conflict"),
)

# Feature index constants (0..47)
F_DIGIT_LEN = 0
F_IS_SIX_DIGITS = 1
F_IS_GROUPED = 2
F_CANDIDATE_COUNT = 3
F_IS_REPEATED = 4
F_IS_WEBOTP = 5
F_HAS_BRAND_PREFIX = 6
F_IS_FIRST_CLAUSE = 7

F_SAME_STRONG_L = 8
F_SAME_STRONG_R = 9
F_SAME_STRONG_LR = 10
F_SAME_SHORT_L = 11
F_SAME_SHORT_R = 12
F_SAME_WEAK_L = 13
F_SAME_WEAK_R = 14
F_SAME_AUTH_L = 15
F_SAME_AUTH_R = 16
F_SAME_ACTION_L = 17
F_SAME_ACTION_R = 18
F_SAME_EXPIRY_L = 19
F_SAME_EXPIRY_R = 20
F_SAME_SECRECY_L = 21
F_SAME_SECRECY_R = 22
F_SAME_REF_BEFORE_L = 23
F_SAME_REF_AFTER_R = 24
F_SAME_OTHER_PURPOSE_LR = 25
F_SAME_DESTINATION_L = 26
F_SAME_PASSIVE_LR = 27
F_SAME_DISTRACTION_LR = 28
F_SAME_CHANGE_CONTACT_L = 29
F_SAME_APPROVAL_R = 30
F_SAME_COPULA_L = 31

F_CROSS_STRONG = 32
F_CROSS_AUTH = 33
F_CROSS_EXPIRY = 34
F_CROSS_SECRECY = 35
F_CROSS_PASSIVE = 36
F_CROSS_OTHER_PURPOSE = 37

F_HAS_BRACKET_LABEL_R = 38
F_HAS_IMM_CONNECTOR_L = 39
F_CROSS_REF_LABEL_L = 40
F_IS_ALTERNATIVE = 41
F_IS_VETOED = 42

F_IS_ALPHANUMERIC = 43
F_ALPHA_RANDOMNESS = 44
F_HTML_PROMINENCE = 45
F_HTML_IN_LINK = 46
F_IS_SENDER_HEADER = 47

# Monotonic constraints for GBDT training (+1 non-decreasing, -1 non-increasing, 0 unconstrained)
MONOTONIC_CONSTRAINTS: Tuple[int, ...] = (
    0, 0, 0, 0, 0, +1, +1, 0,              # 0..7
    +1, +1, +1, +1, +1, +1, +1, +1,        # 8..15
    +1, +1, +1, +1, +1, +1, +1, -1,        # 16..23
    -1, -1, -1, -1, -1, +1, +1, +1,        # 24..31
    +1, +1, +1, +1, -1, -1,                # 32..37
    +1, +1, +1, -1, -1,                    # 38..42
    0, +1, +1, -1, -1,                     # 43..47
)
assert len(MONOTONIC_CONSTRAINTS) == FEATURE_COUNT

_PURE_SEP_CPS = frozenset((
    32, 9, 10, 40, 91, 34, 39, 35, 61, 45, 58,  # space tab nl ( [ " ' # = - :
    0x2014, 0x3010, 0x300C, 0x300E, 0xFF1A,     # — 【 「 『 ：
))


def _width_dist(doc: CanonDoc, a: int, b: int) -> int:
    if b <= a:
        return 0
    return doc.prefix_width[b] - doc.prefix_width[a]


def _closeness(w_dist: int, max_width: int) -> int:
    if w_dist < 0 or w_dist > max_width:
        return 0
    return 255 - (254 if w_dist > 254 else w_dist)


def _all_pure_sep(doc: CanonDoc, s: int, e: int) -> bool:
    cps = doc.cps
    for k in range(s, e):
        if cps[k] not in _PURE_SEP_CPS:
            return False
    return True


def _clause_delim_kind(doc: CanonDoc, pos: int) -> int:
    """0=none, 1=hard, 2=colon, 3=newline."""
    cc = doc.classes[pos]
    if cc == CC_CLAUSE_HARD:
        return 1
    if cc == CC_COLON:
        return 2
    if cc == CC_NEWLINE:
        return 3
    if doc.cps[pos] == 46:  # '.'
        if pos + 1 >= len(doc.cps):
            return 1
        nxt = doc.cps[pos + 1]
        if nxt in (32, 0x0A, 41, 93, 34, 39, 0x3011, 0x300D, 0x300F):
            return 1
    return 0


def _compute_left_clause_start(doc: CanonDoc, prev_bound: int, cand_start: int, max_w: int) -> int:
    # Walk back up to max_w width without crossing prev_bound
    target_pw = doc.prefix_width[cand_start] - max_w
    min_left = cand_start
    while min_left > prev_bound and doc.prefix_width[min_left] > target_pw:
        min_left -= 1
    clause_start = min_left
    p = min_left
    while p < cand_start:
        kind = _clause_delim_kind(doc, p)
        if kind == 1:
            clause_start = p + 1
        elif kind == 2:
            if not _all_pure_sep(doc, p + 1, cand_start):
                clause_start = p + 1
        elif kind == 3:
            # Break clause on double newline (blank line), OR single newline when non-separator text follows
            prev_nl = p > min_left and doc.classes[p - 1] == CC_NEWLINE
            next_nl = p + 1 < cand_start and doc.classes[p + 1] == CC_NEWLINE
            if prev_nl or next_nl or not _all_pure_sep(doc, p + 1, cand_start):
                clause_start = p + 1
        p += 1
    return clause_start


def _compute_right_clause_end(doc: CanonDoc, cand_end: int, next_bound: int, max_w: int) -> int:
    target_pw = doc.prefix_width[cand_end] + max_w
    p = cand_end
    while p < next_bound and doc.prefix_width[p] < target_pw:
        if _clause_delim_kind(doc, p) != 0:
            return p
        p += 1
    return p


def _compute_cross_left_start(doc: CanonDoc, prev_bound: int, cand_start: int, max_w: int) -> int:
    target_pw = doc.prefix_width[cand_start] - max_w
    min_left = cand_start
    while min_left > prev_bound and doc.prefix_width[min_left] > target_pw:
        min_left -= 1
    cross_start = min_left
    p = min_left
    while p < cand_start:
        if doc.classes[p] == CC_NEWLINE:
            q = p + 1
            while q < cand_start and doc.classes[q] == CC_SPACE:
                q += 1
            if q < cand_start and doc.classes[q] == CC_NEWLINE:
                cross_start = q + 1
                p = q + 1
                continue
        p += 1
    return cross_start


def _compute_cross_right_end(doc: CanonDoc, cand_end: int, next_bound: int, max_w: int) -> int:
    target_pw = doc.prefix_width[cand_end] + max_w
    p = cand_end
    while p < next_bound and doc.prefix_width[p] < target_pw:
        if doc.classes[p] == CC_NEWLINE:
            q = p + 1
            while q < next_bound and doc.classes[q] == CC_SPACE:
                q += 1
            if q < next_bound and doc.classes[q] == CC_NEWLINE:
                return p
        p += 1
    return p


def _is_connector_between(doc: CanonDoc, s: int, e: int, copula_spans: List[Tuple[int, int]]) -> bool:
    """True if [s..e) is pure separators or pure separators + a copula lexicon hit."""
    cps = doc.cps
    while s < e and cps[s] in _PURE_SEP_CPS:
        s += 1
    while e > s and cps[e - 1] in _PURE_SEP_CPS:
        e -= 1
    if s >= e:
        return True
    for cs, ce in copula_spans:
        if cs == s and ce == e:
            return True
    return False


def _has_assignment_cue_immediately_left(
    doc: CanonDoc, left_limit: int, cand_start: int, copula_spans: List[Tuple[int, int]]
) -> bool:
    """Strict gate for crossRefLabelCloseness: `:` / `：` / `-` / `=` or a copula (`is`/`为`/`是`...) directly left."""
    cps = doc.cps
    e = cand_start
    while e > left_limit and cps[e - 1] in (32, 10):
        e -= 1
    if e <= left_limit:
        return False
    # Colon or assignment punctuation directly before candidate
    if cps[e - 1] in (58, 0xFF1A, 61, 45, 0x2014):
        return True
    # Copula ending right at `e`
    for cs, ce in copula_spans:
        if ce == e and cs >= left_limit:
            return True
    return False


def _is_alternative_between(
    doc: CanonDoc, s: int, e: int, alt_spans: List[Tuple[int, int]]
) -> bool:
    if s >= e or e - s > 20:
        return False
    cps = doc.cps
    while s < e and cps[s] in (32, 0x0A):
        s += 1
    while e > s and cps[e - 1] in (32, 0x0A):
        e -= 1
    if s >= e:
        return False
    # Single separator token: ',', '、', '/'
    if e - s == 1 and cps[s] in (44, 0x3001, 47):
        return True
    for a_s, a_e in alt_spans:
        if a_s == s and a_e == e:
            return True
    return False


def _is_list_separator_between(doc: CanonDoc, s: int, e: int, alt_spans: List[Tuple[int, int]]) -> bool:
    return _is_alternative_between(doc, s, e, alt_spans)


def _has_bracketed_label_right(
    doc: CanonDoc, cand_end: int, next_bound: int, hits: List[LexiconHit]
) -> bool:
    cps = doc.cps
    p = cand_end
    while p < next_bound and cps[p] == 32:
        p += 1
    if p >= next_bound:
        return False
    open_cp = cps[p]
    close_map = {40: 41, 91: 93, 0x3010: 0x3011}  # ( ) [ ] 【 】
    close_cp = close_map.get(open_cp)
    if close_cp is None:
        return False
    inner_start = p + 1
    limit = min(next_bound, inner_start + 40)
    inner_end = -1
    for q in range(inner_start, limit):
        if cps[q] == close_cp:
            inner_end = q
            break
        if _clause_delim_kind(doc, q) != 0:
            return False
    if inner_end <= inner_start:
        return False
    has_strong = False
    for h in hits:
        if h.start_cp < inner_start or h.end_cp > inner_end:
            continue
        if h.cat_id in (CAT_SECRECY, CAT_DISTRACTION, CAT_OTHER_PURPOSE, CAT_REF_AFTER, CAT_DESTINATION, CAT_PASSIVE_STATUS):
            return False
        if h.cat_id == CAT_STRONG_LABEL and inner_end - h.end_cp <= 3:
            has_strong = True
    return has_strong


def _has_text_destination_pattern(
    doc: CanonDoc, clause_start: int, cand_start: int, cand_end: int, right_clause_end: int, hits: List[LexiconHit]
) -> bool:
    """Catch both `send/forward ... to <cand>` and `text/reply <cand> to ...`."""
    cps = doc.cps
    # Pattern 1: destination hit before cand, with `to` or direct destination verb (`发至`/`发送到`/`text to`/`send to`)
    for h in hits:
        if h.cat_id != CAT_DESTINATION:
            continue
        if h.start_cp >= clause_start and h.end_cp <= cand_start:
            gap_w = _width_dist(doc, h.end_cp, cand_start)
            # Check if hit itself ends with destination preposition or `to` appears right before candidate
            if gap_w <= 2:
                return True
            # Check if ` to ` appears between h.end_cp and cand_start (e.g. `send this OTP to 88421`)
            tail_s = max(h.end_cp, cand_start - 10)
            seg = "".join(chr(cps[k]) for k in range(tail_s, cand_start) if cps[k] < 128).strip()
            if seg == "to" or seg.endswith(" to") or seg.endswith(":"):
                if gap_w <= 36:
                    return True
            # Pattern 2: `text 16410 to ...` / `reply 16410 to ...`
            if gap_w <= 4 and cand_end < right_clause_end:
                rseg = "".join(
                    chr(cps[k]) for k in range(cand_end, min(right_clause_end, cand_end + 8)) if cps[k] < 128
                ).lstrip()
                if rseg.startswith("to ") or rseg == "to":
                    return True
    return False


def _is_sender_header_candidate(doc: CanonDoc, cand: Candidate, all_cands: List[Candidate]) -> bool:
    """Standalone 4-6 digit shortcode at line 1 followed by blank line (`95555\\n\\n【招商银行】...`)."""
    if len(all_cands) < 2 or cand.is_alphanumeric or cand.start_cp > 2:
        return False
    if not (4 <= len(cand.code) <= 6):
        return False
    cps = doc.cps
    n = len(cps)
    p = cand.end_cp
    while p < n and doc.classes[p] == CC_SPACE:
        p += 1
    if p + 1 < n and doc.classes[p] == CC_NEWLINE and doc.classes[p + 1] == CC_NEWLINE:
        return True
    return False


def compute_vetoes_and_features(
    doc: CanonDoc,
    candidates: List[Candidate],
    hits: List[LexiconHit],
    web_matches: List[WebOtpMatch],
    same_clause_max_w: int = 80,
    cross_clause_max_w: int = 160,
) -> Tuple[List[int], List[List[int]]]:
    """Two-pass hard veto detection + 48-dim u8 feature extraction."""
    cand_count = len(candidates)
    if cand_count == 0:
        return [], []

    n = len(doc.cps)
    copula_spans = [(h.start_cp, h.end_cp) for h in hits if h.cat_id == CAT_COPULA]
    alt_spans = [(h.start_cp, h.end_cp) for h in hits if h.cat_id == CAT_ALTERNATIVE]
    web_codes = {w.code for w in web_matches}

    # Precompute clause bounds with strict prevBound / nextBound
    left_starts: List[int] = []
    right_ends: List[int] = []
    cross_lefts: List[int] = []
    cross_rights: List[int] = []

    for idx, cand in enumerate(candidates):
        pb = candidates[idx - 1].end_cp if idx > 0 else 0
        nb = candidates[idx + 1].start_cp if idx + 1 < cand_count else n
        left_starts.append(_compute_left_clause_start(doc, pb, cand.start_cp, same_clause_max_w))
        right_ends.append(_compute_right_clause_end(doc, cand.end_cp, nb, same_clause_max_w))
        cross_lefts.append(_compute_cross_left_start(doc, pb, cand.start_cp, cross_clause_max_w))
        cross_rights.append(_compute_cross_right_end(doc, cand.end_cp, nb, cross_clause_max_w))

    # ---- Pass 1: Hard Vetoes ----
    vetoes = [0] * cand_count
    is_ref_vetoed = [False] * cand_count  # True when vetoed specifically as a reference/amount/order

    for idx, cand in enumerate(candidates):
        v = 0
        if cand.is_alpha_noise:
            v |= VETO_ALPHANUM_NOISE
        if _is_in_url_or_email_or_mustache(cand.start_cp, cand.end_cp, doc):
            v |= VETO_IN_URL

        # Currency immediately before candidate
        p = cand.start_cp - 1
        while p >= left_starts[idx] and doc.classes[p] == CC_SPACE:
            p -= 1
        if p >= left_starts[idx] and doc.classes[p] == CC_CURRENCY:
            v |= VETO_CURRENCY
            is_ref_vetoed[idx] = True

        # Destination shortcode (`send ... to 88421`, `text 16410 to ...`, `发至 106909`)
        if _has_text_destination_pattern(doc, left_starts[idx], cand.start_cp, cand.end_cp, right_ends[idx], hits):
            v |= VETO_DESTINATION
            is_ref_vetoed[idx] = True

        # Direct reference prefix/suffix (tight gap)
        for h in hits:
            if h.cat_id == CAT_REF_BEFORE and h.start_cp >= left_starts[idx] and h.end_cp <= cand.start_cp:
                gap_w = _width_dist(doc, h.end_cp, cand.start_cp)
                if gap_w <= 6 and _all_pure_sep(doc, h.end_cp, cand.start_cp):
                    v |= VETO_REF_DIRECT
                    is_ref_vetoed[idx] = True
                elif gap_w <= 8 and _is_connector_between(doc, h.end_cp, cand.start_cp, copula_spans):
                    v |= VETO_REF_DIRECT
                    is_ref_vetoed[idx] = True
            elif h.cat_id in (CAT_REF_AFTER, CAT_UNIT_TIME) and h.start_cp >= cand.end_cp and h.end_cp <= right_ends[idx]:
                gap_w = _width_dist(doc, cand.end_cp, h.start_cp)
                if gap_w <= 4 and _all_pure_sep(doc, cand.end_cp, h.start_cp):
                    v |= VETO_REF_DIRECT
                    is_ref_vetoed[idx] = True
            elif h.cat_id == CAT_OTHER_PURPOSE and h.start_cp >= left_starts[idx] and h.end_cp <= right_ends[idx]:
                # Same-clause otherPurpose (door code, delivery code, coupon, flight, member id, etc.)
                v |= VETO_OTHER_PURPOSE
                is_ref_vetoed[idx] = True

        # Percent right after candidate (`20%`) or promo percentage in same right clause (`for 20% off`, `to save 15%`)
        if cand.end_cp < right_ends[idx] and doc.cps[cand.end_cp] == 37:  # '%'
            v |= VETO_DATE_PHONE
            is_ref_vetoed[idx] = True
        else:
            # Promo percentage within same right clause (e.g. `Use code 014275 for 20% off`)
            for k in range(cand.end_cp, right_ends[idx]):
                if doc.cps[k] == 37:  # '%'
                    v |= VETO_OTHER_PURPOSE
                    is_ref_vetoed[idx] = True
                    break

        # Sender header candidate (`95555\n\n...`)
        if _is_sender_header_candidate(doc, cand, candidates):
            v |= VETO_REF_DIRECT
            is_ref_vetoed[idx] = True

        # HTML link candidate
        if doc.style_bits[cand.start_cp] & STYLE_IN_LINK:
            v |= VETO_IN_URL

        vetoes[idx] = v

    # List detection: >= 3 comma/conjunction-separated candidates of same shape (backup codes!)
    # AND list-inheritance of ref veto (`orders 998877, 445566`)
    run_start = 0
    while run_start < cand_count:
        run_end = run_start
        while run_end + 1 < cand_count:
            if _is_list_separator_between(doc, candidates[run_end].end_cp, candidates[run_end + 1].start_cp, alt_spans):
                run_end += 1
            else:
                break
        run_len = run_end - run_start + 1
        if run_len >= 3:
            # Check if distinct values >= 3 (backup recovery codes list)
            distinct = {candidates[k].code for k in range(run_start, run_end + 1)}
            if len(distinct) >= 3:
                for k in range(run_start, run_end + 1):
                    vetoes[k] |= VETO_LIST_MEMBER
        elif run_len == 2:
            # Propagate reference veto across list conjunction (`orders 998877, 445566`)
            # ONLY when the second candidate has NO own right-side OTP label or bracketed label
            if is_ref_vetoed[run_start] and candidates[run_start].is_alphanumeric == candidates[run_end].is_alphanumeric:
                c2 = candidates[run_end]
                r2_end = right_ends[run_end]
                has_own_right_otp = _has_bracketed_label_right(doc, c2.end_cp, candidates[run_end + 1].start_cp if run_end + 1 < cand_count else n, hits)
                if not has_own_right_otp:
                    for h in hits:
                        if h.cat_id in (CAT_STRONG_LABEL, CAT_SHORT_LABEL) and h.start_cp >= c2.end_cp and h.end_cp <= r2_end:
                            has_own_right_otp = True
                            break
                if not has_own_right_otp:
                    vetoes[run_end] |= VETO_LIST_MEMBER
                    is_ref_vetoed[run_end] = True
        run_start = run_end + 1

    # Also veto if `listIntro` (`backup codes`, `recovery codes`) precedes a multi-candidate sequence
    has_list_intro = any(h.cat_id == CAT_LIST_INTRO for h in hits)
    if has_list_intro and len({c.code for c in candidates}) >= 2:
        for idx in range(cand_count):
            vetoes[idx] |= VETO_LIST_MEMBER

    # ---- Pass 2: 48-dim u8 Feature Extraction ----
    value_counts: Dict[str, int] = {}
    for c in candidates:
        value_counts[c.code] = value_counts.get(c.code, 0) + 1

    all_features: List[List[int]] = []

    for idx, cand in enumerate(candidates):
        feats = [0] * FEATURE_COUNT
        ls = left_starts[idx]
        re_ = right_ends[idx]
        cls = cross_lefts[idx]
        cre = cross_rights[idx]

        # Intrinsics (0..7)
        feats[F_DIGIT_LEN] = min(255, len(cand.code))
        feats[F_IS_SIX_DIGITS] = 1 if (not cand.is_alphanumeric and len(cand.code) == 6) else 0
        feats[F_IS_GROUPED] = 1 if cand.is_grouped else 0
        feats[F_CANDIDATE_COUNT] = min(8, cand_count)
        feats[F_IS_REPEATED] = 1 if value_counts[cand.code] > 1 else 0
        feats[F_IS_WEBOTP] = 1 if cand.code in web_codes else 0
        feats[F_HAS_BRAND_PREFIX] = 1 if cand.brand_prefix is not None else 0
        feats[F_IS_FIRST_CLAUSE] = 1 if ls == 0 else 0

        # Ignore distraction hit if it is a domain TLD (e.g. `.invalid` in `alex@example.invalid`)
        def _is_tld_hit(h: LexiconHit) -> bool:
            return h.start_cp >= 2 and doc.cps[h.start_cp - 1] == 46 and (97 <= doc.cps[h.start_cp - 2] <= 122 or 48 <= doc.cps[h.start_cp - 2] <= 57)

        def _has_digit_between(a: int, b: int) -> bool:
            for k in range(a, b):
                if 48 <= doc.cps[k] <= 57:
                    return True
            return False

        # Blocker scan inside same-clause gaps (FIXED: min_right_blocker_start!)
        max_left_blocker_end = -1
        min_right_blocker_start = n + 1
        has_cross_left_passive = False

        for h in hits:
            if h.cat_id == CAT_DISTRACTION and _is_tld_hit(h):
                continue
            if h.start_cp >= ls and h.end_cp <= cand.start_cp:
                if h.cat_id in (CAT_REF_BEFORE, CAT_DESTINATION, CAT_OTHER_PURPOSE, CAT_DISTRACTION):
                    if h.end_cp > max_left_blocker_end:
                        max_left_blocker_end = h.end_cp
            elif h.start_cp >= cand.end_cp and h.end_cp <= re_:
                if h.cat_id in (CAT_SECRECY, CAT_DISTRACTION, CAT_REF_AFTER, CAT_OTHER_PURPOSE, CAT_DESTINATION, CAT_UNIT_TIME):
                    if h.cat_id in (CAT_REF_AFTER, CAT_DISTRACTION, CAT_UNIT_TIME) and _has_digit_between(cand.end_cp, h.start_cp):
                        continue
                    if h.start_cp < min_right_blocker_start:
                        min_right_blocker_start = h.start_cp
            elif h.start_cp >= cls and h.end_cp <= ls:
                if h.cat_id == CAT_PASSIVE_STATUS:
                    has_cross_left_passive = True

        has_imm_conn = False

        for h in hits:
            cat = h.cat_id
            if cat == CAT_DISTRACTION and _is_tld_hit(h):
                continue
            # Same-clause LEFT
            if h.start_cp >= ls and h.end_cp <= cand.start_cp:
                wdist = _width_dist(doc, h.end_cp, cand.start_cp)
                cl = _closeness(wdist, same_clause_max_w)
                if cat == CAT_STRONG_LABEL:
                    if h.end_cp > max_left_blocker_end:
                        if cl > feats[F_SAME_STRONG_L]:
                            feats[F_SAME_STRONG_L] = cl
                        if not has_imm_conn and _is_connector_between(doc, h.end_cp, cand.start_cp, copula_spans):
                            has_imm_conn = True
                elif cat == CAT_SHORT_LABEL:
                    if h.end_cp > max_left_blocker_end:
                        if cl > feats[F_SAME_SHORT_L]:
                            feats[F_SAME_SHORT_L] = cl
                        if not has_imm_conn and _is_connector_between(doc, h.end_cp, cand.start_cp, copula_spans):
                            has_imm_conn = True
                elif cat == CAT_WEAK_LABEL:
                    if h.end_cp > max_left_blocker_end:
                        if cl > feats[F_SAME_WEAK_L]:
                            feats[F_SAME_WEAK_L] = cl
                        if not has_imm_conn and _is_connector_between(doc, h.end_cp, cand.start_cp, copula_spans):
                            has_imm_conn = True
                elif cat == CAT_AUTH_PURPOSE:
                    if h.end_cp > max_left_blocker_end and cl > feats[F_SAME_AUTH_L]:
                        feats[F_SAME_AUTH_L] = cl
                elif cat == CAT_INPUT_ACTION:
                    if cl > feats[F_SAME_ACTION_L]:
                        feats[F_SAME_ACTION_L] = cl
                elif cat == CAT_EXPIRY:
                    if cl > feats[F_SAME_EXPIRY_L]:
                        feats[F_SAME_EXPIRY_L] = cl
                elif cat == CAT_SECRECY:
                    if cl > feats[F_SAME_SECRECY_L]:
                        feats[F_SAME_SECRECY_L] = cl
                elif cat == CAT_REF_BEFORE:
                    if cl > feats[F_SAME_REF_BEFORE_L]:
                        feats[F_SAME_REF_BEFORE_L] = cl
                elif cat == CAT_OTHER_PURPOSE:
                    if cl > feats[F_SAME_OTHER_PURPOSE_LR]:
                        feats[F_SAME_OTHER_PURPOSE_LR] = cl
                elif cat == CAT_DESTINATION:
                    if cl > feats[F_SAME_DESTINATION_L]:
                        feats[F_SAME_DESTINATION_L] = cl
                elif cat == CAT_PASSIVE_STATUS:
                    if cl > feats[F_SAME_PASSIVE_LR]:
                        feats[F_SAME_PASSIVE_LR] = cl
                elif cat == CAT_DISTRACTION:
                    if cl > feats[F_SAME_DISTRACTION_LR]:
                        feats[F_SAME_DISTRACTION_LR] = cl
                elif cat == CAT_CHANGE_CONTACT:
                    if cl > feats[F_SAME_CHANGE_CONTACT_L]:
                        feats[F_SAME_CHANGE_CONTACT_L] = cl
                elif cat == CAT_COPULA:
                    if cl > feats[F_SAME_COPULA_L]:
                        feats[F_SAME_COPULA_L] = cl

            # Same-clause RIGHT (fixed blocker guard: h.end_cp <= min_right_blocker_start)
            elif h.start_cp >= cand.end_cp and h.end_cp <= re_:
                wdist = _width_dist(doc, cand.end_cp, h.start_cp)
                cl = _closeness(wdist, same_clause_max_w)
                if cat == CAT_STRONG_LABEL:
                    if h.end_cp <= min_right_blocker_start and cl > feats[F_SAME_STRONG_R]:
                        feats[F_SAME_STRONG_R] = cl
                elif cat == CAT_SHORT_LABEL:
                    if h.end_cp <= min_right_blocker_start and cl > feats[F_SAME_SHORT_R]:
                        feats[F_SAME_SHORT_R] = cl
                elif cat == CAT_WEAK_LABEL:
                    if h.end_cp <= min_right_blocker_start and cl > feats[F_SAME_WEAK_R]:
                        feats[F_SAME_WEAK_R] = cl
                elif cat == CAT_AUTH_PURPOSE:
                    if h.end_cp <= min_right_blocker_start and cl > feats[F_SAME_AUTH_R]:
                        feats[F_SAME_AUTH_R] = cl
                elif cat == CAT_INPUT_ACTION:
                    if cl > feats[F_SAME_ACTION_R]:
                        feats[F_SAME_ACTION_R] = cl
                elif cat == CAT_EXPIRY:
                    if cl > feats[F_SAME_EXPIRY_R]:
                        feats[F_SAME_EXPIRY_R] = cl
                elif cat == CAT_SECRECY:
                    if cl > feats[F_SAME_SECRECY_R]:
                        feats[F_SAME_SECRECY_R] = cl
                elif cat == CAT_REF_AFTER:
                    # Only apply refAfter directly to this candidate (not after an intervening digit or right before next candidate)
                    if wdist <= 4 and not _has_digit_between(cand.end_cp, h.start_cp) and cl > feats[F_SAME_REF_AFTER_R]:
                        feats[F_SAME_REF_AFTER_R] = cl
                elif cat == CAT_OTHER_PURPOSE:
                    if cl > feats[F_SAME_OTHER_PURPOSE_LR]:
                        feats[F_SAME_OTHER_PURPOSE_LR] = cl
                elif cat == CAT_PASSIVE_STATUS:
                    if cl > feats[F_SAME_PASSIVE_LR]:
                        feats[F_SAME_PASSIVE_LR] = cl
                elif cat == CAT_DISTRACTION:
                    if not _has_digit_between(cand.end_cp, h.start_cp) and cl > feats[F_SAME_DISTRACTION_LR]:
                        feats[F_SAME_DISTRACTION_LR] = cl
                elif cat == CAT_APPROVAL:
                    if cl > feats[F_SAME_APPROVAL_R]:
                        feats[F_SAME_APPROVAL_R] = cl

            # Cross-clause LEFT
            elif h.start_cp >= cls and h.end_cp <= ls:
                wdist = _width_dist(doc, h.end_cp, cand.start_cp)
                cl = _closeness(wdist, cross_clause_max_w)
                if cat == CAT_STRONG_LABEL and cl > feats[F_CROSS_STRONG]:
                    feats[F_CROSS_STRONG] = cl
                elif cat == CAT_AUTH_PURPOSE and not has_cross_left_passive and cl > feats[F_CROSS_AUTH]:
                    feats[F_CROSS_AUTH] = cl
                elif cat == CAT_EXPIRY and cl > feats[F_CROSS_EXPIRY]:
                    feats[F_CROSS_EXPIRY] = cl
                elif cat == CAT_SECRECY and cl > feats[F_CROSS_SECRECY]:
                    feats[F_CROSS_SECRECY] = cl
                elif cat == CAT_PASSIVE_STATUS and cl > feats[F_CROSS_PASSIVE]:
                    feats[F_CROSS_PASSIVE] = cl
                elif cat == CAT_OTHER_PURPOSE and cl > feats[F_CROSS_OTHER_PURPOSE]:
                    feats[F_CROSS_OTHER_PURPOSE] = cl

            # Cross-clause RIGHT
            elif h.start_cp >= re_ and h.end_cp <= cre:
                wdist = _width_dist(doc, cand.end_cp, h.start_cp)
                cl = _closeness(wdist, cross_clause_max_w)
                if cat == CAT_STRONG_LABEL and cl > feats[F_CROSS_STRONG]:
                    feats[F_CROSS_STRONG] = cl
                elif cat == CAT_AUTH_PURPOSE and cl > feats[F_CROSS_AUTH]:
                    feats[F_CROSS_AUTH] = cl
                elif cat == CAT_EXPIRY and cl > feats[F_CROSS_EXPIRY]:
                    feats[F_CROSS_EXPIRY] = cl
                elif cat == CAT_SECRECY and cl > feats[F_CROSS_SECRECY]:
                    feats[F_CROSS_SECRECY] = cl
                elif cat == CAT_PASSIVE_STATUS and cl > feats[F_CROSS_PASSIVE]:
                    feats[F_CROSS_PASSIVE] = cl
                elif cat == CAT_OTHER_PURPOSE and cl > feats[F_CROSS_OTHER_PURPOSE]:
                    feats[F_CROSS_OTHER_PURPOSE] = cl

        feats[F_SAME_STRONG_LR] = max(feats[F_SAME_STRONG_L], feats[F_SAME_STRONG_R])

        # Structural & relational (38..42)
        nb = candidates[idx + 1].start_cp if idx + 1 < cand_count else n
        feats[F_HAS_BRACKET_LABEL_R] = 1 if _has_bracketed_label_right(doc, cand.end_cp, nb, hits) else 0
        feats[F_HAS_IMM_CONNECTOR_L] = 1 if has_imm_conn else 0

        # Gated crossRefLabelCloseness:
        # Cross at most 1 hard-vetoed reference candidate in same clause AND assignment cue right before cand
        if (
            idx > 0
            and vetoes[idx] == 0
            and is_ref_vetoed[idx - 1]
            and _has_assignment_cue_immediately_left(doc, candidates[idx - 1].end_cp, cand.start_cp, copula_spans)
        ):
            # Ensure no hard clause break between candidates[idx-1].end_cp and cand.start_cp
            no_hard_break = True
            for k in range(candidates[idx - 1].end_cp, cand.start_cp):
                if _clause_delim_kind(doc, k) == 1:
                    no_hard_break = False
                    break
            if no_hard_break:
                prev_prev = candidates[idx - 2].end_cp if idx >= 2 else 0
                ext_ls = _compute_left_clause_start(doc, prev_prev, candidates[idx - 1].start_cp, same_clause_max_w)
                best_cr = 0
                for h in hits:
                    if h.cat_id == CAT_STRONG_LABEL and h.start_cp >= ext_ls and h.end_cp <= candidates[idx - 1].start_cp:
                        wdist = _width_dist(doc, h.end_cp, cand.start_cp)
                        cl = _closeness(wdist, same_clause_max_w)
                        if cl > best_cr:
                            best_cr = cl
                feats[F_CROSS_REF_LABEL_L] = best_cr
                if best_cr > feats[F_SAME_STRONG_LR]:
                    feats[F_SAME_STRONG_LR] = best_cr

        is_alt = False
        if idx > 0 and not is_ref_vetoed[idx - 1] and candidates[idx - 1].code != cand.code:
            if _is_alternative_between(doc, candidates[idx - 1].end_cp, cand.start_cp, alt_spans):
                is_alt = True
        if not is_alt and idx + 1 < cand_count and not is_ref_vetoed[idx + 1] and candidates[idx + 1].code != cand.code:
            if _is_alternative_between(doc, cand.end_cp, candidates[idx + 1].start_cp, alt_spans):
                is_alt = True
        feats[F_IS_ALTERNATIVE] = 1 if is_alt else 0
        feats[F_IS_VETOED] = 1 if vetoes[idx] != 0 else 0

        # Alphanumeric & HTML layout (43..47)
        feats[F_IS_ALPHANUMERIC] = 1 if cand.is_alphanumeric else 0
        feats[F_ALPHA_RANDOMNESS] = cand.alpha_randomness

        st_bits = doc.style_bits[cand.start_cp]
        prom = 0
        if st_bits & STYLE_BOLD:
            prom += 40
        if st_bits & STYLE_LARGE_FONT:
            prom += 60
        if st_bits & STYLE_CENTERED:
            prom += 40
        if st_bits & STYLE_ISOLATED_BLOCK:
            prom += 50
        if st_bits & STYLE_CODE_TAG:
            prom += 40
        feats[F_HTML_PROMINENCE] = min(255, prom)
        feats[F_HTML_IN_LINK] = 1 if (st_bits & STYLE_IN_LINK) else 0
        feats[F_IS_SENDER_HEADER] = 1 if _is_sender_header_candidate(doc, cand, candidates) else 0

        all_features.append(feats)

    return vetoes, all_features
