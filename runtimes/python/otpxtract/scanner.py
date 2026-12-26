"""Zero-regex scanners: Aho-Corasick lexicon hits, WebOTP lines, and numeric/alphanumeric candidates."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

from .canon import CanonDoc
from .model import (
    ACAutomaton,
    CAT_UNIT_TIME,
    CC_ASCII_LETTER,
    CC_DIGIT,
    CC_LETTER_CONT,
    CC_NEWLINE,
    CC_OTHER_LETTER,
    CC_SPACE,
)


@dataclass(frozen=True)
class LexiconHit:
    cat_id: int
    start_cp: int
    end_cp: int


@dataclass(frozen=True)
class WebOtpMatch:
    code: str
    domain: str
    start_cp: int
    end_cp: int


@dataclass(frozen=True)
class Candidate:
    code: str               # Compact uppercase/ASCII code
    raw_code: str           # Source slice
    start_cp: int           # Canonical codepoint start
    end_cp: int             # Canonical codepoint end (exclusive)
    src_start: int          # Original source codepoint start
    src_end: int            # Original source codepoint end
    is_grouped: bool
    is_alphanumeric: bool
    brand_prefix: Optional[str]
    alpha_randomness: int   # 0..255 for alphanumeric, 0 for pure numeric
    is_alpha_noise: bool    # True if matches common tech/version/hex noise


def _is_word_char(cc: int) -> bool:
    return cc == CC_ASCII_LETTER or cc == CC_OTHER_LETTER or cc == CC_LETTER_CONT


def scan_lexicon(doc: CanonDoc, automaton: ACAutomaton) -> List[LexiconHit]:
    """Emit suffix hits in increasing length order at each scalar boundary."""
    classes = doc.classes
    n = len(doc.cps)
    hits: List[LexiconHit] = []
    root, advance, outputs = automaton.root_next, automaton.advance, automaton.outputs
    state = 0
    for end, cp in enumerate(doc.cps, 1):
        state = root[cp] if not state and cp < 128 else advance(state, cp)
        for mask, length, boundary in outputs[state]:
            start = end - length
            if boundary:
                if start and (_is_word_char(classes[start - 1]) or classes[start - 1] == classes[start] == CC_DIGIT):
                    continue
                if end < n and (_is_word_char(classes[end]) or classes[end - 1] == classes[end] == CC_DIGIT):
                    continue
            while mask:
                hits.append(LexiconHit((mask & -mask).bit_length() - 1, start, end))
                mask &= mask - 1
    return hits


def _is_host_char(cp: int) -> bool:
    return (97 <= cp <= 122) or (48 <= cp <= 57) or cp == 45 or cp == 46


def _is_valid_host(cps: Tuple[int, ...], s: int, e: int) -> bool:
    if e - s < 3:
        return False
    has_dot = False
    label_len = 0
    for k in range(s, e):
        c = cps[k]
        if c == 46:  # '.'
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
    """Bind a validated numeric candidate to a complete @host #code [@embedded] line."""
    if not (doc.has_at and doc.has_hash):
        return []
    if candidates is None:
        candidates = scan_candidates(doc, [], allow_alphanumeric=False)
    cps = doc.cps
    matches = []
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
        if end < len(cps) and cps[end] != 10:
            if end + 1 >= len(cps) or cps[end] != 32 or cps[end + 1] != 64:
                continue
            tail = end + 2
            while tail < len(cps) and cps[tail] != 10:
                tail += 1
            if not _is_valid_host(cps, end + 2, tail):
                continue
        domain = "".join(map(chr, cps[host:host_end]))
        matches.append(WebOtpMatch(c.code, domain, start, end))
    return matches


_DECIMAL_JOINERS = frozenset((46, 44, 0x060C, 0x066B, 0x066C, 47, 45))  # . , ، ٫ ٬ / -
_BRAND_PREFIX_MAP = {
    "g": "Google",
    "fb": "Facebook",
    "ig": "Instagram",
    "wa": "WhatsApp",
    "tw": "X",
}

_TECH_NOISE_TOKENS = frozenset((
    "utf8", "utf16", "utf32", "sha1", "sha256", "sha512", "md5", "base64", "base32",
    "http2", "http3", "https2", "h264", "h265", "av1", "mp3", "mp4", "m3u8", "ipv4", "ipv6",
    "tls12", "tls13", "es2024", "es2025", "es2026", "ios18", "ios19", "ios26", "ios27",
    "macos15", "macos26", "win11", "4k60", "1080p", "2160p", "720p", "wifi6", "wifi7",
    "oauth2", "web3", "ec2", "s3", "k8s", "gpt4", "gpt5",
))

_ALPHA_PREFIX_DENY = frozenset((
    "ord", "sku", "inv", "tkt", "ref", "case", "pkg", "save", "vip", "deal", "off",
    "promo", "sale", "spring", "fall", "summer", "winter", "room", "gate", "seat",
    "ver", "ios", "rtx", "gtx", "m4", "a18", "s26", "tx", "id", "no", "num",
    "ca", "mu", "cz", "aa", "dl", "ba", "lh", "af", "nh", "sq", "ua",
))


def _has_trailing_unit_time(end_cp: int, doc: CanonDoc, hits: List[LexiconHit]) -> bool:
    """Allow `<code 4..8 digits> <1..3 digits><optional space><unitTime>` (e.g. `014275 5分钟内有效`)."""
    cps = doc.cps
    n = len(cps)
    if end_cp >= n or cps[end_cp] != 32:
        return False
    p = end_cp + 1
    d_cnt = 0
    while p < n and d_cnt < 4 and doc.classes[p] == CC_DIGIT:
        d_cnt += 1
        p += 1
    if not (1 <= d_cnt <= 3):
        return False
    while p < n and cps[p] == 32:
        p += 1
    return any(h.cat_id == CAT_UNIT_TIME and h.start_cp == p for h in hits)


def _check_brand_prefix(start_cp: int, doc: CanonDoc) -> Optional[str]:
    """Detect `G-`, `FB-`, `IG-`, `WA-`, `TW-` directly before a numeric candidate."""
    cps = doc.cps
    classes = doc.classes
    if start_cp < 2 or cps[start_cp - 1] != 45:  # '-'
        return None
    # Check 1-letter or 2-letter ASCII prefix bounded on left
    for plen in (2, 1):
        ps = start_cp - 1 - plen
        if ps < 0:
            continue
        if ps > 0 and (_is_word_char(classes[ps - 1]) or classes[ps - 1] == CC_DIGIT):
            continue
        ok = True
        chars = []
        for k in range(ps, start_cp - 1):
            if classes[k] != CC_ASCII_LETTER:
                ok = False
                break
            chars.append(chr(cps[k]))
        if ok:
            key = "".join(chars)
            if key in _BRAND_PREFIX_MAP:
                return _BRAND_PREFIX_MAP[key]
    return None


def _is_in_url_or_email_or_mustache(start_cp: int, end_cp: int, doc: CanonDoc) -> bool:
    cps = doc.cps
    n = len(cps)
    # Mustache {{...}}
    if start_cp >= 2:
        p = start_cp - 1
        lim = max(0, start_cp - 24)
        while p > lim and cps[p] not in (32, 0x0A, 125):
            if p > 0 and cps[p] == 123 and cps[p - 1] == 123:
                return True
            p -= 1
    # Email local@domain
    if start_cp > 0 and cps[start_cp - 1] == 64:
        return True
    if end_cp < n and cps[end_cp] == 64:
        return True
    # Check enclosing whitespace-delimited token for URL needles
    p = start_cp
    min_p = max(0, start_cp - 80)
    while p > min_p and cps[p - 1] not in (32, 0x0A, 60, 62, 40, 41, 91, 93, 34, 39):
        p -= 1
    if p < start_cp:
        tok = "".join(chr(cps[k]) for k in range(p, start_cp) if cps[k] < 128)
        for needle in ("http://", "https://", "www.", "?code=", "&code=", "?otp=", "&otp=", "?pin=", "&pin="):
            if needle in tok:
                return True
        if "." in tok and tok.endswith("/"):
            return True
    return False


def _score_alphanumeric_shape(
    doc: CanonDoc, start_cp: int, end_cp: int, compact_lower: str
) -> Tuple[int, bool]:
    """Compute (randomness_score 0..255, is_noise) for an ASCII alphanumeric candidate."""
    cps = doc.cps
    # Reject CSS hex colors `#A1B2C3`
    if start_cp > 0 and cps[start_cp - 1] == 35:  # '#'
        return (0, True)
    if _is_in_url_or_email_or_mustache(start_cp, end_cp, doc):
        return (0, True)
    if compact_lower in _TECH_NOISE_TOKENS:
        return (0, True)

    n = len(compact_lower)
    n_digits = 0
    n_letters = 0
    transitions = 0
    prev_is_d = None
    first_digit_idx = -1
    last_letter_idx = -1
    has_upper = False
    has_lower = False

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
            raw = ord(doc.source_text[doc.src_start[k]])
            if 65 <= raw <= 90 or 0xFF21 <= raw <= 0xFF3A:
                has_upper = True
            else:
                has_lower = True
        if prev_is_d is not None and prev_is_d != is_d:
            transitions += 1
        prev_is_d = is_d

    if n_digits == 0 or n_letters == 0:
        return (0, True)

    # Pure prefix-letters + suffix-digits (transitions == 1 and letters come first):
    # e.g. SAVE20, CA1832, ORD8821, G1234, RTX5090, v2026
    is_prefix_letters_only = transitions == 1 and last_letter_idx < first_digit_idx
    if is_prefix_letters_only:
        prefix = compact_lower[: first_digit_idx + 0]
        if prefix in _ALPHA_PREFIX_DENY:
            return (0, True)
        # Single lowercase 'v' + digits (version like v2026)
        if prefix == "v" and not has_upper:
            return (0, True)
        # UK/CA postcode style or common flight/train code: 1-2 letters + 3-4 digits
        if len(prefix) <= 2 and n_digits >= 3:
            return (40, True)
        # 3-4 letters + 2-5 digits (SAVE20, ORD8821, SKU4092) -> high noise risk
        if len(prefix) >= 3:
            return (30, True)

    # All-lowercase single transition (like "room12", "step20") -> noise
    if not has_upper and transitions <= 1:
        return (20, True)

    # Reject pure lowercase alphanumeric unless >= 3 transitions (random lowercase token)
    if not has_upper and transitions < 3:
        return (50, True)

    # Score randomness: reward transitions (>=2), balanced digit ratio, uppercase presence
    score = 80
    score += min(transitions, 5) * 28
    if has_upper and not has_lower:
        score += 35  # Standard ALL-CAPS OTP like A7K9M2, 4F8B-2C1A
    elif has_upper and has_lower:
        score += 10
    if 2 <= n_digits <= n - 1:
        score += 20
    return (min(255, score), False)


def scan_candidates(
    doc: CanonDoc,
    lex_hits: List[LexiconHit],
    allow_alphanumeric: bool = True,
    limit: Optional[int] = None,
) -> List[Candidate]:
    """Zero-regex candidate scanner matching spec/SPEC.md §2.1."""
    cps = doc.cps
    classes = doc.classes
    scripts = doc.digit_scripts
    n = len(cps)
    if n == 0:
        return []

    candidates: List[Candidate] = []

    i = 0
    while i < n and (limit is None or len(candidates) <= limit):
        cc = classes[i]
        # ---- Branch A: Pure Numeric Candidate (possibly grouped) ----
        if cc == CC_DIGIT:
            # Check left boundary: must not be preceded by ASCII letter/digit or [digit][joiner]
            brand_prefix = _check_brand_prefix(i, doc)
            left_bad = False
            if i > 0:
                pcc = classes[i - 1]
                if pcc == CC_DIGIT or pcc == CC_ASCII_LETTER or pcc == CC_LETTER_CONT:
                    left_bad = True
                elif brand_prefix is None and i >= 2 and classes[i - 2] == CC_DIGIT and (
                    cps[i - 1] in _DECIMAL_JOINERS or cps[i - 1] == 32
                ):
                    left_bad = True
            if left_bad:
                # Skip entire contiguous alphanumeric/digit run
                while i < n and (classes[i] == CC_DIGIT or classes[i] == CC_ASCII_LETTER):
                    i += 1
                continue

            script0 = scripts[i]
            # Measure first contiguous digit run of same script
            r1_end = i
            mixed_script = False
            while r1_end < n and classes[r1_end] == CC_DIGIT:
                if scripts[r1_end] != script0:
                    mixed_script = True
                r1_end += 1
            r1_len = r1_end - i

            if mixed_script:
                i = r1_end
                continue

            # A numeric first group can belong to a mixed token such as 1234-1A2B.
            suffix = r1_end
            if r1_len in (3, 4) and suffix < n and cps[suffix] == 45:
                suffix += 1
                while suffix < n and suffix < r1_end + 4 and classes[suffix] == CC_DIGIT:
                    suffix += 1
            if suffix < n and classes[suffix] == CC_ASCII_LETTER:
                if not allow_alphanumeric or script0 != 1:
                    while r1_end < n and (classes[r1_end] == CC_DIGIT or classes[r1_end] == CC_ASCII_LETTER):
                        r1_end += 1
                    i = r1_end
                    continue
            else:
                # Try longest valid grouped numeric candidate first: 4+4, 3+3, 2x3..4, 1x4..8, plain 4..8
                cand_end = -1

                def _digit_run_len(pos: int) -> int:
                    p = pos
                    while p < n and p - pos < r1_len and classes[p] == CC_DIGIT and scripts[p] == script0:
                        p += 1
                    # Must not immediately touch another script digit or ASCII letter
                    if p < n and (classes[p] == CC_DIGIT or classes[p] == CC_ASCII_LETTER):
                        return -1
                    return p - pos

                if r1_len in (3, 4) and r1_end + 1 < n and cps[r1_end] in (32, 45):
                    if _digit_run_len(r1_end + 1) == r1_len:
                        cand_end = r1_end + 1 + r1_len
                elif r1_len in (1, 2):
                    # Space-separated singles (4..8) or pairs (3..4).
                    p = r1_end
                    minimum, maximum = (4, 8) if r1_len == 1 else (3, 4)
                    groups = 1
                    while groups < maximum and p + 1 < n and cps[p] == 32:
                        if _digit_run_len(p + 1) != r1_len:
                            break
                        if groups >= minimum and _has_trailing_unit_time(p, doc, lex_hits):
                            break
                        p += 1 + r1_len
                        groups += 1
                    if groups >= minimum:
                        cand_end = p

                is_grouped = cand_end > r1_end
                if not is_grouped and 4 <= r1_len <= 8:
                    cand_end = r1_end

                if cand_end > i:
                    # Check right boundary
                    right_bad = False
                    if cand_end < n:
                        ncc = classes[cand_end]
                        if ncc == CC_DIGIT or ncc == CC_ASCII_LETTER or ncc == CC_LETTER_CONT:
                            right_bad = True
                        elif cand_end + 1 < n and cps[cand_end] in _DECIMAL_JOINERS and classes[cand_end + 1] == CC_DIGIT:
                            right_bad = True
                        elif cand_end + 1 < n and cps[cand_end] == 32 and classes[cand_end + 1] == CC_DIGIT:
                            if not _has_trailing_unit_time(cand_end, doc, lex_hits):
                                right_bad = True
                    if not right_bad:
                        code_digits = "".join(chr(cps[k]) for k in range(i, cand_end) if classes[k] == CC_DIGIT)
                        s_src = doc.src_start[i]
                        e_src = doc.src_start[cand_end - 1] + 1
                        candidates.append(
                            Candidate(
                                code=code_digits,
                                raw_code=doc.source_text[s_src:e_src],
                                start_cp=i,
                                end_cp=cand_end,
                                src_start=s_src,
                                src_end=e_src,
                                is_grouped=is_grouped,
                                is_alphanumeric=False,
                                brand_prefix=brand_prefix,
                                alpha_randomness=0,
                                is_alpha_noise=False,
                            )
                        )
                        i = cand_end
                        continue
                i = max(i + 1, r1_end)
                continue

        # ---- Branch B: Strict Alphanumeric Candidate (5..8 ASCII, hyphen-only grouping) ----
        if allow_alphanumeric and (cc == CC_ASCII_LETTER or (cc == CC_DIGIT and scripts[i] == 1)):
            # Left boundary: cannot be preceded by letter/digit/letter_cont or - _ + /
            if i > 0:
                pcc = classes[i - 1]
                if pcc == CC_ASCII_LETTER or pcc == CC_OTHER_LETTER or pcc == CC_DIGIT or pcc == CC_LETTER_CONT:
                    i += 1
                    continue
                if cps[i - 1] in (45, 95, 43, 47):  # - _ + /
                    i += 1
                    continue

            # Scan first ASCII alnum segment
            p = i
            while p < n and (classes[p] == CC_ASCII_LETTER or (classes[p] == CC_DIGIT and scripts[p] == 1)):
                p += 1
            seg1_len = p - i
            cand_end = p
            is_grouped = False

            # Optional single hyphen grouping: 3-3, 4-4, 3-4, 4-3
            if seg1_len in (3, 4) and p + 1 < n and cps[p] == 45:
                q = p + 1
                while q < n and (classes[q] == CC_ASCII_LETTER or (classes[q] == CC_DIGIT and scripts[q] == 1)):
                    q += 1
                seg2_len = q - (p + 1)
                if seg2_len in (3, 4) and not (q < n and cps[q] == 45):
                    cand_end = q
                    is_grouped = True

            # Right boundary check
            right_ok = True
            if cand_end < n:
                ncc = classes[cand_end]
                if ncc == CC_ASCII_LETTER or ncc == CC_OTHER_LETTER or ncc == CC_DIGIT or ncc == CC_LETTER_CONT or cps[cand_end] in (95, 43, 47):
                    right_ok = False
                elif cand_end + 1 < n and cps[cand_end] == 45 and (
                    classes[cand_end + 1] == CC_ASCII_LETTER or classes[cand_end + 1] == CC_DIGIT
                ):
                    right_ok = False

            if right_ok and 5 <= cand_end - i - is_grouped <= 8:
                compact_l = "".join(chr(cps[k]) for k in range(i, cand_end) if cps[k] != 45)
                has_l = any("a" <= c <= "z" for c in compact_l)
                has_d = any("0" <= c <= "9" for c in compact_l)
                if has_l and has_d:
                    rand_score, is_noise = _score_alphanumeric_shape(doc, i, cand_end, compact_l)
                    s_src = doc.src_start[i]
                    e_src = doc.src_start[cand_end - 1] + 1
                    # Keep noisy alnum tokens marked is_alpha_noise=True so alternative conflicts
                    # like "OTP: B9A7K2 or AB014275" still detect the conflicting second token!
                    candidates.append(
                        Candidate(
                            code=compact_l.upper(),
                            raw_code=doc.source_text[s_src:e_src],
                            start_cp=i,
                            end_cp=cand_end,
                            src_start=s_src,
                            src_end=e_src,
                            is_grouped=is_grouped,
                            is_alphanumeric=True,
                            brand_prefix=None,
                            alpha_randomness=0 if is_noise else rand_score,
                            is_alpha_noise=is_noise,
                        )
                    )
                    i = cand_end
                    continue
            i = max(i + 1, cand_end)
            continue

        i += 1

    return candidates
