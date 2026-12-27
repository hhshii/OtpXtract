"""Zero-regex scanners: Aho-Corasick lexicon hits, WebOTP lines, and digit-anchored candidates."""

from __future__ import annotations

from typing import List, NamedTuple, Optional, Sequence, Tuple, Union

from .canon import CanonDoc
from .model import (
    ACAutomaton,
    CAT_UNIT_TIME,
    CC_ASCII_LETTER,
    CC_DIGIT,
    CC_LETTER_CONT,
    CC_OTHER_LETTER,
)


LexiconHit = Tuple[int, int, int]


class WebOtpMatch(NamedTuple):
    code: str
    domain: str
    start_cp: int
    end_cp: int


class Candidate(NamedTuple):
    code: str
    raw_code: str
    start_cp: int
    end_cp: int
    src_start: int
    src_end: int
    is_grouped: bool
    is_alphanumeric: bool
    brand_prefix: Optional[str]
    alpha_randomness: int
    is_alpha_noise: bool


def _is_word_char(cc: int) -> bool:
    return CC_ASCII_LETTER <= cc <= CC_LETTER_CONT


def scan_lexicon(
    doc: CanonDoc, automaton: ACAutomaton, start_idx: int = 0, end_idx: Optional[int] = None
) -> List[LexiconHit]:
    """Emit suffix hits in increasing length order at each scalar boundary."""
    cps, classes = doc.cps, doc.classes
    n = len(cps)
    stop = n if end_idx is None else min(end_idx, n)
    hits: List[LexiconHit] = []
    append, root_ascii, merged_get, outputs = hits.append, automaton.root_ascii, automaton.merged_get, automaton.outputs
    state, end = 0, start_idx
    if isinstance(cps, bytes):
        for cp in (cps if start_idx == 0 and stop == n else cps[start_idx:stop]):
            end += 1
            state = (merged_get[state](cp) or root_ascii[cp]) if state else root_ascii[cp]
            outs = outputs[state]
            if outs:
                for cid, length, boundary in outs:
                    start = end - length
                    if start < start_idx: continue
                    if boundary:
                        if start and (CC_ASCII_LETTER <= classes[start - 1] <= CC_LETTER_CONT or classes[start - 1] == classes[start] == CC_DIGIT): continue
                        if end < n and (CC_ASCII_LETTER <= classes[end] <= CC_LETTER_CONT or classes[end - 1] == classes[end] == CC_DIGIT): continue
                    append((cid, start, end))
    else:
        root_get = automaton.root_get
        for cp in (cps if start_idx == 0 and stop == n else cps[start_idx:stop]):
            end += 1
            if state:
                state = merged_get[state](cp) or (root_ascii[cp] if cp < 128 else root_get(cp, 0))
            else:
                state = root_ascii[cp] if cp < 128 else root_get(cp, 0)
            outs = outputs[state]
            if outs:
                for cid, length, boundary in outs:
                    start = end - length
                    if start < start_idx: continue
                    if boundary:
                        if start and (CC_ASCII_LETTER <= classes[start - 1] <= CC_LETTER_CONT or classes[start - 1] == classes[start] == CC_DIGIT): continue
                        if end < n and (CC_ASCII_LETTER <= classes[end] <= CC_LETTER_CONT or classes[end - 1] == classes[end] == CC_DIGIT): continue
                    append((cid, start, end))
    return hits


def _has_unit_time_at_automaton(doc: CanonDoc, pos: int, automaton: ACAutomaton) -> bool:
    cps, classes = doc.cps, doc.classes
    n = len(cps)
    if pos >= n:
        return False
    goto_get = automaton.goto_get
    ut_outs = automaton.unit_time_outs
    state = 0
    for end in range(pos + 1, n + 1):
        nxt = goto_get[state](cps[end - 1])
        if nxt is None:
            return False
        state = nxt
        ut = ut_outs[state]
        if ut is not None and ut[0] == end - pos:
            if ut[1]:
                if pos and (CC_ASCII_LETTER <= classes[pos - 1] <= CC_LETTER_CONT or classes[pos - 1] == classes[pos] == CC_DIGIT):
                    continue
                if end < n and (CC_ASCII_LETTER <= classes[end] <= CC_LETTER_CONT or classes[end - 1] == classes[end] == CC_DIGIT):
                    continue
            return True
    return False


def _is_host_char(cp: int) -> bool:
    return (97 <= cp <= 122) or (48 <= cp <= 57) or cp in (45, 46)


def _is_valid_host(cps: Sequence[int], s: int, e: int) -> bool:
    if e - s < 3:
        return False
    has_dot = False
    label_len = 0
    for k in range(s, e):
        c = cps[k]
        if c == 46:
            if label_len == 0 or cps[k - 1] == 45:
                return False
            has_dot = True
            label_len = 0
        elif (97 <= c <= 122) or (48 <= c <= 57):
            label_len += 1
        elif c == 45:
            if label_len == 0:
                return False
            label_len += 1
        else:
            return False
    return has_dot and label_len >= 2 and cps[e - 1] != 45


def scan_webotp(doc: CanonDoc, candidates: Optional[List[Candidate]] = None) -> List[WebOtpMatch]:
    if not (doc.has_at and doc.has_hash):
        return []
    if candidates is None:
        candidates = scan_candidates(doc, [], allow_alphanumeric=False)
    cps = doc.cps
    n = len(cps)
    matches: List[WebOtpMatch] = []
    for c in candidates:
        start, end = c.start_cp, c.end_cp
        if c.is_alphanumeric or start < 2 or cps[start - 1] != 35 or cps[start - 2] != 32:
            continue
        host_end = start - 2
        host = host_end
        while host and _is_host_char(cps[host - 1]):
            host -= 1
        if not host or cps[host - 1] != 64 or (host > 1 and cps[host - 2] != 10):
            continue
        if not _is_valid_host(cps, host, host_end) or doc.in_link(start, end):
            continue
        if end < n and cps[end] != 10:
            if end + 1 >= n or cps[end] != 32 or cps[end + 1] != 64:
                continue
            tail = end + 2
            while tail < n and cps[tail] != 10:
                tail += 1
            if not _is_valid_host(cps, end + 2, tail):
                continue
        domain = "".join(map(chr, cps[host:host_end]))
        matches.append(WebOtpMatch(c.code, domain, start, end))
    return matches


_DECIMAL_JOINERS = frozenset((46, 44, 0x060C, 0x066B, 0x066C, 47, 45))
_BRAND_PREFIX_MAP = {"g": "Google", "fb": "Facebook", "ig": "Instagram", "wa": "WhatsApp", "tw": "X"}
_TECH_NOISE_TOKENS = frozenset(
    "utf8 utf16 utf32 sha1 sha256 sha512 md5 base64 base32 http2 http3 https2 h264 h265 av1 mp3 mp4 m3u8 "
    "ipv4 ipv6 tls12 tls13 es2024 es2025 es2026 ios18 ios19 ios26 ios27 macos15 macos26 win11 4k60 1080p "
    "2160p 720p wifi6 wifi7 oauth2 web3 ec2 s3 k8s gpt4 gpt5".split()
)
_ALPHA_PREFIX_DENY = frozenset(
    "ord sku inv tkt ref case pkg save vip deal off promo sale spring fall summer winter room gate seat "
    "ver ios rtx gtx m4 a18 s26 tx id no num ca mu cz aa dl ba lh af nh sq ua".split()
)
_URL_BREAKS = frozenset((32, 10, 60, 62, 40, 41, 91, 93, 34, 39))
_URL_NEEDLES = ("http://", "https://", "www.", "?code=", "&code=", "?otp=", "&otp=", "?pin=", "&pin=")


def _has_trailing_unit_time(end_cp: int, doc: CanonDoc, src: Union[List[LexiconHit], ACAutomaton]) -> bool:
    cps, classes = doc.cps, doc.classes
    n = len(cps)
    if end_cp >= n or cps[end_cp] != 32:
        return False
    p = end_cp + 1
    d_cnt = 0
    while p < n and d_cnt < 4 and classes[p] == CC_DIGIT:
        d_cnt += 1
        p += 1
    if not (1 <= d_cnt <= 3):
        return False
    while p < n and cps[p] == 32:
        p += 1
    if isinstance(src, ACAutomaton):
        return _has_unit_time_at_automaton(doc, p, src)
    return any(cid == CAT_UNIT_TIME and hs == p for cid, hs, _ in src)


def _check_brand_prefix(start_cp: int, doc: CanonDoc) -> Optional[str]:
    cps, classes = doc.cps, doc.classes
    if start_cp < 2 or cps[start_cp - 1] != 45:
        return None
    for plen in (2, 1):
        ps = start_cp - 1 - plen
        if ps < 0 or (ps > 0 and (_is_word_char(classes[ps - 1]) or classes[ps - 1] == CC_DIGIT)):
            continue
        if all(classes[k] == CC_ASCII_LETTER for k in range(ps, start_cp - 1)):
            brand = _BRAND_PREFIX_MAP.get("".join(chr(cps[k]) for k in range(ps, start_cp - 1)))
            if brand is not None:
                return brand
    return None


def _is_in_url_or_email_or_mustache(start_cp: int, end_cp: int, doc: CanonDoc) -> bool:
    cps = doc.cps
    n = len(cps)
    if start_cp >= 2:
        p, lim = start_cp - 1, max(0, start_cp - 24)
        while p > lim and cps[p] not in (32, 10, 125):
            if p > 0 and cps[p] == 123 and cps[p - 1] == 123:
                return True
            p -= 1
    if (start_cp > 0 and cps[start_cp - 1] == 64) or (end_cp < n and cps[end_cp] == 64):
        return True
    p, min_p = start_cp, max(0, start_cp - 80)
    while p > min_p and cps[p - 1] not in _URL_BREAKS:
        p -= 1
    if p < start_cp:
        tok = "".join(chr(cps[k]) for k in range(p, start_cp) if cps[k] < 128)
        if any(nd in tok for nd in _URL_NEEDLES) or ("." in tok and tok.endswith("/")):
            return True
    return False


def _score_alphanumeric_shape(doc: CanonDoc, start_cp: int, end_cp: int, compact_lower: str) -> Tuple[int, bool]:
    cps = doc.cps
    if (start_cp > 0 and cps[start_cp - 1] == 35) or _is_in_url_or_email_or_mustache(start_cp, end_cp, doc) or compact_lower in _TECH_NOISE_TOKENS:
        return (0, True)
    n_digits = n_letters = transitions = 0
    prev_is_d: Optional[bool] = None
    first_digit_idx = last_letter_idx = -1
    has_upper = has_lower = False
    src_text, src_start = doc.source_text, doc.src_start

    for k in range(start_cp, end_cp):
        c = cps[k]
        if c == 45:
            continue
        is_d = 48 <= c <= 57
        if is_d:
            n_digits += 1
            if first_digit_idx < 0:
                first_digit_idx = n_digits + n_letters - 1
        else:
            n_letters += 1
            last_letter_idx = n_digits + n_letters - 1
            raw = ord(src_text[src_start[k]])
            if 65 <= raw <= 90 or 0xFF21 <= raw <= 0xFF3A:
                has_upper = True
            else:
                has_lower = True
        if prev_is_d is not None and prev_is_d != is_d:
            transitions += 1
        prev_is_d = is_d

    if n_digits == 0 or n_letters == 0:
        return (0, True)
    if transitions == 1 and last_letter_idx < first_digit_idx:
        prefix = compact_lower[:first_digit_idx]
        if prefix in _ALPHA_PREFIX_DENY or (prefix == "v" and not has_upper):
            return (0, True)
        if len(prefix) <= 2 and n_digits >= 3:
            return (40, True)
        if len(prefix) >= 3:
            return (30, True)
    if not has_upper:
        return (20, True) if transitions <= 1 else (50, True) if transitions < 3 else (min(255, 80 + min(transitions, 5) * 28 + (20 if 2 <= n_digits <= len(compact_lower) - 1 else 0)), False)
    score = 80 + min(transitions, 5) * 28 + (35 if not has_lower else 10) + (20 if 2 <= n_digits <= len(compact_lower) - 1 else 0)
    return (min(255, score), False)


def _try_alphanum(doc: CanonDoc, i: int) -> Tuple[Optional[Candidate], int]:
    """Attempt Branch B alphanumeric match at `i`. Returns (candidate_or_None, next_pos)."""
    cps, classes, scripts = doc.cps, doc.classes, doc.digit_scripts
    n = len(cps)
    if i > 0:
        pcc = classes[i - 1]
        if pcc in (CC_ASCII_LETTER, CC_OTHER_LETTER, CC_DIGIT, CC_LETTER_CONT) or cps[i - 1] in (45, 95, 43, 47):
            return None, i + 1
    p = i
    while p < n and (classes[p] == CC_ASCII_LETTER or (classes[p] == CC_DIGIT and scripts[p] == 1)):
        p += 1
    seg1_len, cand_end, is_grouped = p - i, p, False
    if seg1_len in (3, 4) and p + 1 < n and cps[p] == 45:
        q = p + 1
        while q < n and (classes[q] == CC_ASCII_LETTER or (classes[q] == CC_DIGIT and scripts[q] == 1)):
            q += 1
        if q - (p + 1) in (3, 4) and not (q < n and cps[q] == 45):
            cand_end, is_grouped = q, True

    right_ok = True
    if cand_end < n:
        ncc = classes[cand_end]
        if ncc in (CC_ASCII_LETTER, CC_OTHER_LETTER, CC_DIGIT, CC_LETTER_CONT) or cps[cand_end] in (95, 43, 47):
            right_ok = False
        elif cand_end + 1 < n and cps[cand_end] == 45 and classes[cand_end + 1] in (CC_ASCII_LETTER, CC_DIGIT):
            right_ok = False

    if right_ok and 5 <= cand_end - i - is_grouped <= 8:
        compact_l = "".join(chr(cps[k]) for k in range(i, cand_end) if cps[k] != 45)
        has_l = any("a" <= c <= "z" for c in compact_l)
        has_d = any("0" <= c <= "9" for c in compact_l)
        if has_l and has_d:
            rand_score, is_noise = _score_alphanumeric_shape(doc, i, cand_end, compact_l)
            s_src, e_src = doc.src_start[i], doc.src_start[cand_end - 1] + 1
            return Candidate(
                compact_l.upper(), doc.source_text[s_src:e_src], i, cand_end, s_src, e_src,
                is_grouped, True, None, 0 if is_noise else rand_score, is_noise,
            ), cand_end
    return None, max(i + 1, cand_end)


def scan_candidates(
    doc: CanonDoc,
    lex_src: Union[List[LexiconHit], ACAutomaton],
    allow_alphanumeric: bool = True,
    limit: Optional[int] = None,
) -> List[Candidate]:
    """Digit-anchored zero-regex candidate scanner using C-speed `bytes.find`."""
    cps, classes, scripts = doc.cps, doc.classes, doc.digit_scripts
    n = len(cps)
    if n == 0:
        return []

    candidates: List[Candidate] = []
    pos = 0
    while pos < n and (limit is None or len(candidates) <= limit):
        d = classes.find(CC_DIGIT, pos)
        if d < 0:
            break

        # When alphanumeric is enabled and this is an ASCII digit, check if an ASCII
        # alphanumeric token begins before `d` (letters before `d`, or 3..4 alnums + '-').
        if allow_alphanumeric and scripts[d] == 1:
            seg_start = d
            while seg_start > pos and classes[seg_start - 1] == CC_ASCII_LETTER:
                seg_start -= 1
            alpha_start = seg_start
            if seg_start >= 4 and cps[seg_start - 1] == 45:
                p = seg_start - 1
                while p > pos and (classes[p - 1] == CC_ASCII_LETTER or (classes[p - 1] == CC_DIGIT and scripts[p - 1] == 1)):
                    p -= 1
                if 3 <= (seg_start - 1) - p <= 4:
                    alpha_start = p
            if alpha_start < d:
                cand, nxt = _try_alphanum(doc, alpha_start)
                if cand is not None:
                    candidates.append(cand)
                    pos = nxt
                    continue
                if seg_start < d:
                    # Preceded by ASCII letter: neither Branch A at `d` nor Branch B inside this alnum run can match.
                    end_run = d + 1
                    while end_run < n and (classes[end_run] == CC_ASCII_LETTER or (classes[end_run] == CC_DIGIT and scripts[end_run] == 1)):
                        end_run += 1
                    pos = max(nxt, end_run)
                    continue
                # Else alpha_start < seg_start == d (e.g. `ABCD-123456` or `ABCD-EFGH-1234`): fall through to Branch A at `d`.

        # Branch A: Pure Numeric Candidate at `d`
        brand_prefix = _check_brand_prefix(d, doc)
        left_bad = False
        if d > 0:
            pcc = classes[d - 1]
            if pcc in (CC_DIGIT, CC_ASCII_LETTER, CC_LETTER_CONT):
                left_bad = True
            elif brand_prefix is None and d >= 2 and classes[d - 2] == CC_DIGIT and (cps[d - 1] in _DECIMAL_JOINERS or cps[d - 1] == 32):
                left_bad = True
        if left_bad:
            p = d
            while p < n and classes[p] in (CC_DIGIT, CC_ASCII_LETTER):
                p += 1
            pos = p
            continue

        script0 = scripts[d]
        r1_end = d
        mixed_script = False
        while r1_end < n and classes[r1_end] == CC_DIGIT:
            if scripts[r1_end] != script0:
                mixed_script = True
            r1_end += 1
        r1_len = r1_end - d
        if mixed_script:
            pos = r1_end
            continue

        suffix = r1_end
        if r1_len in (3, 4) and suffix < n and cps[suffix] == 45:
            suffix += 1
            while suffix < n and suffix < r1_end + 4 and classes[suffix] == CC_DIGIT:
                suffix += 1
        if suffix < n and classes[suffix] == CC_ASCII_LETTER:
            if allow_alphanumeric and script0 == 1:
                cand, nxt = _try_alphanum(doc, d)
                if cand is not None:
                    candidates.append(cand)
                pos = nxt
            else:
                while r1_end < n and classes[r1_end] in (CC_DIGIT, CC_ASCII_LETTER):
                    r1_end += 1
                pos = r1_end
            continue

        def _same_group(start: int) -> bool:
            end = start + r1_len
            if end > n:
                return False
            for k in range(start, end):
                if scripts[k] != script0:
                    return False
            return end == n or classes[end] not in (CC_DIGIT, CC_ASCII_LETTER)

        cand_end = r1_end if 4 <= r1_len <= 8 else -1
        if r1_len in (3, 4) and r1_end < n and cps[r1_end] in (32, 45) and _same_group(r1_end + 1):
            cand_end = r1_end + 1 + r1_len
        elif r1_len in (1, 2):
            minimum, maximum = (4, 8) if r1_len == 1 else (3, 4)
            p, groups = r1_end, 1
            while groups < maximum and p < n and cps[p] == 32 and _same_group(p + 1):
                if groups >= minimum and _has_trailing_unit_time(p, doc, lex_src):
                    break
                p += 1 + r1_len
                groups += 1
            if groups >= minimum:
                cand_end = p

        if cand_end > d:
            right_bad = False
            if cand_end < n:
                ncc = classes[cand_end]
                if ncc in (CC_DIGIT, CC_ASCII_LETTER, CC_LETTER_CONT):
                    right_bad = True
                elif cand_end + 1 < n and cps[cand_end] in _DECIMAL_JOINERS and classes[cand_end + 1] == CC_DIGIT:
                    right_bad = True
                elif cand_end + 1 < n and cps[cand_end] == 32 and classes[cand_end + 1] == CC_DIGIT:
                    if not _has_trailing_unit_time(cand_end, doc, lex_src):
                        right_bad = True
            if not right_bad:
                code_digits = (cps[d:cand_end].decode("ascii") if cand_end == r1_end and isinstance(cps, bytes)
                               else "".join(chr(cps[k]) for k in range(d, cand_end) if classes[k] == CC_DIGIT))
                s_src, e_src = doc.src_start[d], doc.src_start[cand_end - 1] + 1
                candidates.append(Candidate(
                    code_digits, doc.source_text[s_src:e_src], d, cand_end, s_src, e_src,
                    cand_end > r1_end, False, brand_prefix, 0, False,
                ))
                pos = cand_end
                continue
        pos = max(d + 1, r1_end)

    return candidates
