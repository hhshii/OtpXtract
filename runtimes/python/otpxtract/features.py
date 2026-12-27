"""Two-pass hard vetoes and 48-dim u8 closeness feature extraction (FeatureSet 1)."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from typing import Dict, List, Tuple

from .canon import (
    STYLE_BOLD, STYLE_CENTERED, STYLE_CODE_TAG, STYLE_ISOLATED_BLOCK, STYLE_LARGE_FONT, CanonDoc,
)
from .model import (
    CAT_ALTERNATIVE, CAT_APPROVAL, CAT_AUTH_PURPOSE, CAT_CHANGE_CONTACT, CAT_COPULA,
    CAT_DESTINATION, CAT_DISTRACTION, CAT_EXPIRY, CAT_INPUT_ACTION, CAT_LIST_INTRO,
    CAT_OTHER_PURPOSE, CAT_PASSIVE_STATUS, CAT_REF_AFTER, CAT_REF_BEFORE, CAT_SECRECY,
    CAT_SHORT_LABEL, CAT_STRONG_LABEL, CAT_UNIT_TIME, CAT_WEAK_LABEL,
    CC_CLAUSE_HARD, CC_COLON, CC_CURRENCY, CC_NEWLINE, CC_SPACE, FEATURE_COUNT,
)
from .scanner import Candidate, LexiconHit, WebOtpMatch, _is_in_url_or_email_or_mustache

(
    VETO_IN_URL, VETO_DESTINATION, VETO_CURRENCY, VETO_REF_DIRECT,
    VETO_OTHER_PURPOSE, VETO_DATE_PHONE, VETO_LIST_MEMBER, VETO_ALPHANUM_NOISE, VETO_WEBOTP_CONFLICT,
) = (1 << i for i in range(9))

VETO_NAMES = (
    (VETO_IN_URL, "in_url"), (VETO_DESTINATION, "destination"), (VETO_CURRENCY, "currency"),
    (VETO_REF_DIRECT, "ref_direct"), (VETO_OTHER_PURPOSE, "other_purpose"), (VETO_DATE_PHONE, "date_phone"),
    (VETO_LIST_MEMBER, "list_member"), (VETO_ALPHANUM_NOISE, "alphanum_noise"), (VETO_WEBOTP_CONFLICT, "webotp_conflict"),
)

(
    F_DIGIT_LEN, F_IS_SIX_DIGITS, F_IS_GROUPED, F_CANDIDATE_COUNT,
    F_IS_REPEATED, F_IS_WEBOTP, F_HAS_BRAND_PREFIX, F_IS_FIRST_CLAUSE,
    F_SAME_STRONG_L, F_SAME_STRONG_R, F_SAME_STRONG_LR,
    F_SAME_SHORT_L, F_SAME_SHORT_R, F_SAME_WEAK_L, F_SAME_WEAK_R,
    F_SAME_AUTH_L, F_SAME_AUTH_R, F_SAME_ACTION_L, F_SAME_ACTION_R,
    F_SAME_EXPIRY_L, F_SAME_EXPIRY_R, F_SAME_SECRECY_L, F_SAME_SECRECY_R,
    F_SAME_REF_BEFORE_L, F_SAME_REF_AFTER_R, F_SAME_OTHER_PURPOSE_LR,
    F_SAME_DESTINATION_L, F_SAME_PASSIVE_LR, F_SAME_DISTRACTION_LR,
    F_SAME_CHANGE_CONTACT_L, F_SAME_APPROVAL_R, F_SAME_COPULA_L,
    F_CROSS_STRONG, F_CROSS_AUTH, F_CROSS_EXPIRY, F_CROSS_SECRECY, F_CROSS_PASSIVE, F_CROSS_OTHER_PURPOSE,
    F_HAS_BRACKET_LABEL_R, F_HAS_IMM_CONNECTOR_L, F_CROSS_REF_LABEL_L, F_IS_ALTERNATIVE, F_IS_VETOED,
    F_IS_ALPHANUMERIC, F_ALPHA_RANDOMNESS, F_HTML_PROMINENCE, F_HTML_IN_LINK, F_IS_SENDER_HEADER,
) = range(48)

MONOTONIC_CONSTRAINTS: Tuple[int, ...] = (
    0, 0, 0, 0, 0, +1, +1, 0,
    +1, +1, +1, +1, +1, +1, +1, +1,
    +1, +1, +1, +1, +1, +1, +1, -1,
    -1, -1, -1, -1, -1, +1, +1, +1,
    +1, +1, +1, +1, -1, -1,
    +1, +1, +1, -1, -1,
    0, +1, +1, -1, -1,
)

_PURE_SEP_CPS = frozenset((32, 9, 10, 40, 91, 34, 39, 35, 61, 45, 58, 0x2014, 0x3010, 0x300C, 0x300E, 0xFF1A))
_PERIOD_NEXT = frozenset((32, 10, 41, 93, 34, 39, 0x3011, 0x300D, 0x300F))
_CLOSE_BRACKET = {40: 41, 91: 93, 0x3010: 0x3011}

_PROXIMITY = (
    (F_SAME_STRONG_L, F_SAME_STRONG_R, F_CROSS_STRONG),         # 0 strongLabel
    (F_SAME_SHORT_L, F_SAME_SHORT_R, None),                     # 1 shortLabel
    (F_SAME_WEAK_L, F_SAME_WEAK_R, None),                       # 2 weakLabel
    (F_SAME_AUTH_L, F_SAME_AUTH_R, F_CROSS_AUTH),               # 3 authPurpose
    (F_SAME_ACTION_L, F_SAME_ACTION_R, None),                   # 4 inputAction
    (F_SAME_EXPIRY_L, F_SAME_EXPIRY_R, F_CROSS_EXPIRY),         # 5 expiry
    (F_SAME_SECRECY_L, F_SAME_SECRECY_R, F_CROSS_SECRECY),      # 6 secrecy
    (F_SAME_REF_BEFORE_L, None, None),                          # 7 refBefore
    (None, F_SAME_REF_AFTER_R, None),                           # 8 refAfter
    (F_SAME_OTHER_PURPOSE_LR, F_SAME_OTHER_PURPOSE_LR, F_CROSS_OTHER_PURPOSE),  # 9 otherPurpose
    (F_SAME_DESTINATION_L, None, None),                         # 10 destination
    (F_SAME_PASSIVE_LR, F_SAME_PASSIVE_LR, F_CROSS_PASSIVE),    # 11 passiveStatus
    (F_SAME_DISTRACTION_LR, F_SAME_DISTRACTION_LR, None),       # 12 distraction
    None,                                                       # 13 unitTime
    (F_SAME_COPULA_L, None, None),                              # 14 copula
    None,                                                       # 15 alternative
    None,                                                       # 16 listIntro
    (F_SAME_CHANGE_CONTACT_L, None, None),                      # 17 changeContact
    (None, F_SAME_APPROVAL_R, None),                            # 18 approval
)

_VETO_CAT_MASK = (1 << CAT_REF_BEFORE) | (1 << CAT_REF_AFTER) | (1 << CAT_UNIT_TIME) | (1 << CAT_OTHER_PURPOSE)
_BLOCKER_CAT_MASK = (
    (1 << CAT_REF_BEFORE) | (1 << CAT_DESTINATION) | (1 << CAT_OTHER_PURPOSE) | (1 << CAT_DISTRACTION)
    | (1 << CAT_SECRECY) | (1 << CAT_REF_AFTER) | (1 << CAT_UNIT_TIME) | (1 << CAT_PASSIVE_STATUS)
)
_BRACKET_BAD_CATS = frozenset((CAT_SECRECY, CAT_DISTRACTION, CAT_OTHER_PURPOSE, CAT_REF_AFTER, CAT_DESTINATION, CAT_PASSIVE_STATUS))
_LEFT_BLOCK_CATS = frozenset((CAT_REF_BEFORE, CAT_DESTINATION, CAT_OTHER_PURPOSE, CAT_DISTRACTION))
_RIGHT_BLOCK_CATS = frozenset((CAT_SECRECY, CAT_DISTRACTION, CAT_REF_AFTER, CAT_OTHER_PURPOSE, CAT_DESTINATION, CAT_UNIT_TIME))


def _clause_delim_kind(doc: CanonDoc, pos: int) -> int:
    cc = doc.classes[pos]
    if cc == CC_CLAUSE_HARD:
        return 1
    if cc == CC_COLON:
        return 2
    if cc == CC_NEWLINE:
        return 3
    if doc.cps[pos] == 46:
        return 1 if pos + 1 >= len(doc.cps) or doc.cps[pos + 1] in _PERIOD_NEXT else 0
    return 0


def _compute_left_clause_start(doc: CanonDoc, prev_bound: int, cand_start: int, max_w: int) -> int:
    if doc.unit_width:
        left = max(prev_bound, cand_start - max_w)
    else:
        left = max(prev_bound, bisect_right(doc.prefix_width, doc.prefix_width[cand_start] - max_w, prev_bound, cand_start + 1) - 1)
    pure, cps, classes, n = True, doc.cps, doc.classes, len(doc.cps)
    seps, pnext = _PURE_SEP_CPS, _PERIOD_NEXT
    for pos in range(cand_start - 1, left - 1, -1):
        cc = classes[pos]
        if cc == CC_CLAUSE_HARD: return pos + 1
        if cc == CC_COLON:
            if not pure: return pos + 1
        elif cc == CC_NEWLINE:
            if not pure or (pos > left and classes[pos - 1] == CC_NEWLINE): return pos + 1
        elif cps[pos] == 46 and (pos + 1 >= n or cps[pos + 1] in pnext):
            return pos + 1
        if pure and cps[pos] not in seps:
            pure = False
    return left


def _compute_right_clause_end(doc: CanonDoc, cand_end: int, next_bound: int, max_w: int) -> int:
    stop = min(next_bound, cand_end + max_w) if doc.unit_width else bisect_left(doc.prefix_width, doc.prefix_width[cand_end] + max_w, cand_end, next_bound)
    cps, classes, n, pnext = doc.cps, doc.classes, len(doc.cps), _PERIOD_NEXT
    for p in range(cand_end, stop):
        cc = classes[p]
        if cc == CC_CLAUSE_HARD or cc == CC_COLON or cc == CC_NEWLINE or (cps[p] == 46 and (p + 1 >= n or cps[p + 1] in pnext)):
            return p
    return stop


def cross_bounds(doc: CanonDoc, prev: int, start: int, end: int, following: int, width: int) -> Tuple[int, int]:
    if doc.unit_width:
        left, right = max(prev, start - width), min(following, end + width)
    else:
        pw = doc.prefix_width
        left = max(prev, bisect_right(pw, pw[start] - width, prev, start + 1) - 1)
        right = bisect_left(pw, pw[end] + width, end, following)
    classes = doc.classes
    p = left
    while p + 1 < start:
        if classes[p] == CC_NEWLINE and classes[p + 1] == CC_NEWLINE:
            left = p + 2
            p += 1
        p += 1
    for p in range(end, min(following - 1, right)):
        if classes[p] == CC_NEWLINE and classes[p + 1] == CC_NEWLINE:
            return left, p
    return left, right


def _is_connector_between(doc: CanonDoc, s: int, e: int, copula_spans: List[Tuple[int, int]]) -> bool:
    cps = doc.cps
    while s < e and cps[s] in _PURE_SEP_CPS:
        s += 1
    while e > s and cps[e - 1] in _PURE_SEP_CPS:
        e -= 1
    return s >= e or (s, e) in copula_spans


def _has_assignment_cue_left(doc: CanonDoc, left_limit: int, cand_start: int, copula_spans: List[Tuple[int, int]]) -> bool:
    cps = doc.cps
    e = cand_start
    while e > left_limit and cps[e - 1] in (32, 10):
        e -= 1
    if e <= left_limit:
        return False
    if cps[e - 1] in (58, 0xFF1A, 61, 45, 0x2014):
        return True
    return any(ce == e and cs >= left_limit for cs, ce in copula_spans)


def _is_alternative_between(doc: CanonDoc, s: int, e: int, alt_spans: List[Tuple[int, int]]) -> bool:
    if s >= e or e - s > 20:
        return False
    cps = doc.cps
    while s < e and cps[s] in (32, 10):
        s += 1
    while e > s and cps[e - 1] in (32, 10):
        e -= 1
    if s >= e:
        return False
    return (e - s == 1 and cps[s] in (44, 0x3001, 47)) or (s, e) in alt_spans


def _has_bracketed_label_right(doc: CanonDoc, cand_end: int, next_bound: int, hits: List[LexiconHit]) -> bool:
    cps = doc.cps
    p = cand_end
    while p < next_bound and cps[p] == 32:
        p += 1
    if p >= next_bound:
        return False
    close_cp = _CLOSE_BRACKET.get(cps[p])
    if close_cp is None:
        return False
    inner_start = p + 1
    inner_end = -1
    for q in range(inner_start, min(next_bound, inner_start + 40)):
        if cps[q] == close_cp:
            inner_end = q
            break
        if _clause_delim_kind(doc, q):
            return False
    if inner_end <= inner_start:
        return False
    has_strong = False
    for cid, hs, he in hits:
        if hs < inner_start or he > inner_end:
            continue
        if cid in _BRACKET_BAD_CATS:
            return False
        if cid == CAT_STRONG_LABEL and inner_end - he <= 3:
            has_strong = True
    return has_strong


def _has_text_destination(doc: CanonDoc, clause_start: int, cand_start: int, cand_end: int, right_end: int, hits: List[LexiconHit]) -> bool:
    cps, pw, unit = doc.cps, doc.prefix_width, doc.unit_width
    for cid, hs, he in hits:
        if cid != CAT_DESTINATION or hs < clause_start or he > cand_start:
            continue
        gap_w = (cand_start - he) if unit else (pw[cand_start] - pw[he])
        if gap_w <= 2:
            return True
        seg = "".join(chr(cps[k]) for k in range(max(he, cand_start - 10), cand_start) if cps[k] < 128).strip()
        if gap_w <= 36 and (seg == "to" or seg.endswith(" to") or seg.endswith(":")):
            return True
        if gap_w <= 4 and cand_end < right_end:
            rseg = "".join(chr(cps[k]) for k in range(cand_end, min(right_end, cand_end + 8)) if cps[k] < 128).lstrip()
            if rseg.startswith("to ") or rseg == "to":
                return True
    return False


def _is_sender_header(doc: CanonDoc, cand: Candidate, cand_count: int) -> bool:
    if cand_count < 2 or cand.is_alphanumeric or cand.start_cp > 2 or not 4 <= len(cand.code) <= 6:
        return False
    classes, n = doc.classes, len(doc.cps)
    p = cand.end_cp
    while p < n and classes[p] == CC_SPACE:
        p += 1
    return p + 1 < n and classes[p] == CC_NEWLINE and classes[p + 1] == CC_NEWLINE


def compute_vetoes_and_features(
    doc: CanonDoc,
    candidates: List[Candidate],
    hits: List[LexiconHit],
    web_matches: List[WebOtpMatch],
    same_clause_max_w: int = 80,
    cross_clause_max_w: int = 160,
    skip_vetoed_features: bool = False,
) -> Tuple[List[int], List[List[int]]]:
    """Two-pass hard veto detection + 48-dim u8 feature extraction."""
    cand_count = len(candidates)
    if cand_count == 0:
        return [], []

    cps, classes, pw, unit = doc.cps, doc.classes, doc.prefix_width, doc.unit_width
    n = len(cps)
    hit_mask = 0
    for cid, _, _ in hits:
        hit_mask |= 1 << cid

    copula_spans = [(hs, he) for cid, hs, he in hits if cid == CAT_COPULA] if (hit_mask & (1 << CAT_COPULA)) else []
    alt_spans = [(hs, he) for cid, hs, he in hits if cid == CAT_ALTERNATIVE] if (cand_count > 1 and (hit_mask & (1 << CAT_ALTERNATIVE))) else []
    web_codes = {w.code for w in web_matches} if web_matches else ()

    left_starts = [_compute_left_clause_start(doc, candidates[i - 1].end_cp if i else 0, c.start_cp, same_clause_max_w) for i, c in enumerate(candidates)]
    right_ends = [_compute_right_clause_end(doc, c.end_cp, candidates[i + 1].start_cp if i + 1 < cand_count else n, same_clause_max_w) for i, c in enumerate(candidates)]

    # Pass 1: Hard Vetoes
    vetoes = [0] * cand_count
    is_ref_vetoed = [False] * cand_count
    has_dest_hits = bool(hit_mask & (1 << CAT_DESTINATION))
    has_veto_hits = bool(hit_mask & _VETO_CAT_MASK)

    for idx, cand in enumerate(candidates):
        ls, re_ = left_starts[idx], right_ends[idx]
        v = 0
        p = cand.start_cp - 1
        while p >= ls and classes[p] == CC_SPACE:
            p -= 1
        if p >= ls and classes[p] == CC_CURRENCY:
            v |= VETO_CURRENCY
        if has_dest_hits and _has_text_destination(doc, ls, cand.start_cp, cand.end_cp, re_, hits):
            v |= VETO_DESTINATION
        if has_veto_hits:
            cs, ce = cand.start_cp, cand.end_cp
            for cid, hs, he in hits:
                if cid == CAT_REF_BEFORE and hs >= ls and he <= cs:
                    gw = (cs - he) if unit else (pw[cs] - pw[he])
                    if gw <= 8 and _is_connector_between(doc, he, cs, copula_spans):
                        v |= VETO_REF_DIRECT
                elif cid in (CAT_REF_AFTER, CAT_UNIT_TIME) and hs >= ce and he <= re_:
                    gw = (hs - ce) if unit else (pw[hs] - pw[ce])
                    if gw <= 4 and all(cps[k] in _PURE_SEP_CPS for k in range(ce, hs)):
                        v |= VETO_REF_DIRECT
                elif cid == CAT_OTHER_PURPOSE and hs >= ls and he <= re_:
                    v |= VETO_OTHER_PURPOSE
        for k in range(cand.end_cp, re_):
            if cps[k] == 37:
                v |= VETO_DATE_PHONE if k == cand.end_cp else VETO_OTHER_PURPOSE
                break
        if _is_sender_header(doc, cand, cand_count):
            v |= VETO_REF_DIRECT
        is_ref_vetoed[idx] = v != 0
        if cand.is_alpha_noise:
            v |= VETO_ALPHANUM_NOISE
        if doc.in_link(cand.start_cp, cand.end_cp) or _is_in_url_or_email_or_mustache(cand.start_cp, cand.end_cp, doc):
            v |= VETO_IN_URL
        vetoes[idx] = v

    value_counts: Dict[str, int] = {}
    if cand_count > 1:
        run_start = 0
        while run_start < cand_count:
            run_end = run_start
            while run_end + 1 < cand_count and _is_alternative_between(doc, candidates[run_end].end_cp, candidates[run_end + 1].start_cp, alt_spans):
                run_end += 1
            run_len = run_end - run_start + 1
            if run_len >= 3:
                if len({candidates[k].code for k in range(run_start, run_end + 1)}) >= 3:
                    for k in range(run_start, run_end + 1):
                        vetoes[k] |= VETO_LIST_MEMBER
            elif run_len == 2 and is_ref_vetoed[run_start] and candidates[run_start].is_alphanumeric == candidates[run_end].is_alphanumeric:
                c2, r2_end = candidates[run_end], right_ends[run_end]
                nb2 = candidates[run_end + 1].start_cp if run_end + 1 < cand_count else n
                has_own = _has_bracketed_label_right(doc, c2.end_cp, nb2, hits) or any(
                    cid in (CAT_STRONG_LABEL, CAT_SHORT_LABEL) and hs >= c2.end_cp and he <= r2_end for cid, hs, he in hits
                )
                if not has_own:
                    vetoes[run_end] |= VETO_LIST_MEMBER
                    is_ref_vetoed[run_end] = True
            run_start = run_end + 1

        for c in candidates:
            value_counts[c.code] = value_counts.get(c.code, 0) + 1
        if len(value_counts) > 1 and (hit_mask & (1 << CAT_LIST_INTRO)):
            for idx in range(cand_count):
                vetoes[idx] |= VETO_LIST_MEMBER

    if skip_vetoed_features and all(vetoes):
        return vetoes, []

    # Pass 2: 48-dim u8 Feature Extraction
    all_features: List[List[int]] = []
    one_paragraph = classes.count(CC_NEWLINE) < 2
    has_blockers = bool(hit_mask & _BLOCKER_CAT_MASK)
    has_strong_hits = bool(hit_mask & (1 << CAT_STRONG_LABEL))
    empty_feats = [0] * FEATURE_COUNT

    for idx, cand in enumerate(candidates):
        if skip_vetoed_features and vetoes[idx] and (cand_count == 1 or value_counts.get(cand.code, 1) == 1):
            all_features.append(empty_feats)
            continue

        feats = [0] * FEATURE_COUNT
        ls, re_ = left_starts[idx], right_ends[idx]
        cs, ce = cand.start_cp, cand.end_cp
        pb = candidates[idx - 1].end_cp if idx > 0 else 0
        nb = candidates[idx + 1].start_cp if idx + 1 < cand_count else n
        if one_paragraph and ((nb - pb) if unit else (pw[nb] - pw[pb])) < cross_clause_max_w:
            cls, cre = pb, nb
        else:
            cls, cre = cross_bounds(doc, pb, cs, ce, nb, cross_clause_max_w)

        clen = len(cand.code)
        feats[F_DIGIT_LEN] = 255 if clen > 255 else clen
        feats[F_IS_SIX_DIGITS] = 1 if (not cand.is_alphanumeric and clen == 6) else 0
        feats[F_IS_GROUPED] = 1 if cand.is_grouped else 0
        feats[F_CANDIDATE_COUNT] = 8 if cand_count > 8 else cand_count
        feats[F_IS_REPEATED] = 1 if cand_count > 1 and value_counts[cand.code] > 1 else 0
        feats[F_IS_WEBOTP] = 1 if cand.code in web_codes else 0
        feats[F_HAS_BRAND_PREFIX] = 1 if cand.brand_prefix is not None else 0
        feats[F_IS_FIRST_CLAUSE] = 1 if ls == 0 else 0

        max_left_blocker_end = -1
        min_right_blocker_start = n + 1
        has_cross_left_passive = False
        if has_blockers:
            for cid, hs, he in hits:
                if cid == CAT_DISTRACTION and hs >= 2 and cps[hs - 1] == 46 and (97 <= cps[hs - 2] <= 122 or 48 <= cps[hs - 2] <= 57):
                    continue
                if hs >= ls and he <= cs:
                    if cid in _LEFT_BLOCK_CATS and he > max_left_blocker_end:
                        max_left_blocker_end = he
                elif hs >= ce and he <= re_:
                    if cid in _RIGHT_BLOCK_CATS:
                        if cid in (CAT_REF_AFTER, CAT_DISTRACTION, CAT_UNIT_TIME) and any(48 <= cps[k] <= 57 for k in range(ce, hs)):
                            continue
                        if hs < min_right_blocker_start:
                            min_right_blocker_start = hs
                elif hs >= cls and he <= ls and cid == CAT_PASSIVE_STATUS:
                    has_cross_left_passive = True

        has_imm_conn = False
        for cid, hs, he in hits:
            slots = _PROXIMITY[cid]
            if slots is None:
                continue
            if cid == CAT_DISTRACTION and hs >= 2 and cps[hs - 1] == 46 and (97 <= cps[hs - 2] <= 122 or 48 <= cps[hs - 2] <= 57):
                continue
            if hs >= ls and he <= cs:
                if cid <= CAT_AUTH_PURPOSE and he <= max_left_blocker_end:
                    continue
                if cid <= CAT_WEAK_LABEL and not has_imm_conn:
                    has_imm_conn = _is_connector_between(doc, he, cs, copula_spans)
                slot = slots[0]
                if slot is None:
                    continue
                dist = (cs - he) if unit else (pw[cs] - pw[he])
                if 0 <= dist <= same_clause_max_w:
                    val = 255 - (254 if dist > 254 else dist)
                    if val > feats[slot]:
                        feats[slot] = val
            elif hs >= ce and he <= re_:
                if cid <= CAT_AUTH_PURPOSE and he > min_right_blocker_start:
                    continue
                slot = slots[1]
                if slot is None:
                    continue
                dist = (hs - ce) if unit else (pw[hs] - pw[ce])
                if cid == CAT_REF_AFTER and dist > 4:
                    continue
                if cid in (CAT_REF_AFTER, CAT_DISTRACTION) and any(48 <= cps[k] <= 57 for k in range(ce, hs)):
                    continue
                if 0 <= dist <= same_clause_max_w:
                    val = 255 - (254 if dist > 254 else dist)
                    if val > feats[slot]:
                        feats[slot] = val
            elif hs >= cls and he <= ls:
                if cid == CAT_AUTH_PURPOSE and has_cross_left_passive:
                    continue
                slot = slots[2]
                if slot is None:
                    continue
                dist = (cs - he) if unit else (pw[cs] - pw[he])
                if 0 <= dist <= cross_clause_max_w:
                    val = 255 - (254 if dist > 254 else dist)
                    if val > feats[slot]:
                        feats[slot] = val
            elif hs >= re_ and he <= cre:
                slot = slots[2]
                if slot is None:
                    continue
                dist = (hs - ce) if unit else (pw[hs] - pw[ce])
                if 0 <= dist <= cross_clause_max_w:
                    val = 255 - (254 if dist > 254 else dist)
                    if val > feats[slot]:
                        feats[slot] = val

        feats[F_SAME_STRONG_LR] = max(feats[F_SAME_STRONG_L], feats[F_SAME_STRONG_R])
        feats[F_HAS_BRACKET_LABEL_R] = 1 if (has_strong_hits and _has_bracketed_label_right(doc, ce, nb, hits)) else 0
        feats[F_HAS_IMM_CONNECTOR_L] = 1 if has_imm_conn else 0

        if idx > 0 and vetoes[idx] == 0 and is_ref_vetoed[idx - 1] and _has_assignment_cue_left(doc, candidates[idx - 1].end_cp, cs, copula_spans):
            if all(_clause_delim_kind(doc, k) != 1 for k in range(candidates[idx - 1].end_cp, cs)):
                ext_ls, prev_cs, best_cr = left_starts[idx - 1], candidates[idx - 1].start_cp, 0
                for cid, hs, he in hits:
                    if cid == CAT_STRONG_LABEL and hs >= ext_ls and he <= prev_cs:
                        dist = (cs - he) if unit else (pw[cs] - pw[he])
                        if 0 <= dist <= same_clause_max_w:
                            cl = 255 - (254 if dist > 254 else dist)
                            if cl > best_cr:
                                best_cr = cl
                feats[F_CROSS_REF_LABEL_L] = best_cr
                if best_cr > feats[F_SAME_STRONG_LR]:
                    feats[F_SAME_STRONG_LR] = best_cr

        is_alt = False
        if idx > 0 and not is_ref_vetoed[idx - 1] and candidates[idx - 1].code != cand.code:
            is_alt = _is_alternative_between(doc, candidates[idx - 1].end_cp, cs, alt_spans)
        if not is_alt and idx + 1 < cand_count and not is_ref_vetoed[idx + 1] and candidates[idx + 1].code != cand.code:
            is_alt = _is_alternative_between(doc, ce, candidates[idx + 1].start_cp, alt_spans)
        feats[F_IS_ALTERNATIVE] = 1 if is_alt else 0
        feats[F_IS_VETOED] = 1 if vetoes[idx] else 0
        feats[F_IS_ALPHANUMERIC] = 1 if cand.is_alphanumeric else 0
        feats[F_ALPHA_RANDOMNESS] = cand.alpha_randomness

        if doc.source_styles is not None:
            st = doc.source_styles[cand.src_start]
            prom = (40 if st & STYLE_BOLD else 0) + (60 if st & STYLE_LARGE_FONT else 0) + (40 if st & STYLE_CENTERED else 0) + (50 if st & STYLE_ISOLATED_BLOCK else 0) + (40 if st & STYLE_CODE_TAG else 0)
            feats[F_HTML_PROMINENCE] = 255 if prom > 255 else prom
            feats[F_HTML_IN_LINK] = 1 if doc.in_link(cs, ce) else 0
        feats[F_IS_SENDER_HEADER] = 1 if _is_sender_header(doc, cand, cand_count) else 0
        all_features.append(feats)

    return vetoes, all_features
