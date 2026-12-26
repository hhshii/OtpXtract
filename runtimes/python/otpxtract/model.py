"""Binary .otpx model loader, CANN table lookup, CSR Aho-Corasick builder, and integer GBDT evaluator.

Zero third-party dependencies. Pure integer/byte operations matching spec/FORMAT.md v1.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import deque
from dataclasses import dataclass
from functools import cached_property, lru_cache
import struct
import zlib
from typing import Callable, List, Optional, Tuple

MAGIC = b"OTPX"
FORMAT_MAJOR = 1
FEATURE_SET_V1 = 1
FEATURE_COUNT = 48

# Header flags
FLAG_DEFAULT_ALPHANUMERIC = 1 << 0

# Character classes (must match across all runtimes)
CC_OTHER = 0
CC_SPACE = 1
CC_NEWLINE = 2
CC_DIGIT = 3
CC_ASCII_LETTER = 4
CC_OTHER_LETTER = 5
CC_LETTER_CONT = 6
CC_CURRENCY = 7
CC_CLAUSE_HARD = 8
CC_COLON = 9
CC_OPEN_BRACKET = 10
CC_CLOSE_BRACKET = 11
CC_PUNCT_JOIN = 12

# Lexicon category indices (0..18)
CAT_STRONG_LABEL = 0
CAT_SHORT_LABEL = 1
CAT_WEAK_LABEL = 2
CAT_AUTH_PURPOSE = 3
CAT_INPUT_ACTION = 4
CAT_EXPIRY = 5
CAT_SECRECY = 6
CAT_REF_BEFORE = 7
CAT_REF_AFTER = 8
CAT_OTHER_PURPOSE = 9
CAT_DESTINATION = 10
CAT_PASSIVE_STATUS = 11
CAT_DISTRACTION = 12
CAT_UNIT_TIME = 13
CAT_COPULA = 14
CAT_ALTERNATIVE = 15
CAT_LIST_INTRO = 16
CAT_CHANGE_CONTACT = 17
CAT_APPROVAL = 18
CATEGORY_COUNT = 19

CATEGORY_NAMES: Tuple[str, ...] = (
    "strongLabel",
    "shortLabel",
    "weakLabel",
    "authPurpose",
    "inputAction",
    "expiry",
    "secrecy",
    "refBefore",
    "refAfter",
    "otherPurpose",
    "destination",
    "passiveStatus",
    "distraction",
    "unitTime",
    "copula",
    "alternative",
    "listIntro",
    "changeContact",
    "approval",
)


def _read_u24(buf: bytes, off: int) -> int:
    return buf[off] | (buf[off + 1] << 8) | (buf[off + 2] << 16)


def _read_uleb(buf: bytes, off: int) -> Tuple[int, int]:
    v = 0
    shift = 0
    n = len(buf)
    while True:
        if off >= n or shift > 21:
            raise ValueError("Invalid CANN integer")
        b = buf[off]
        off += 1
        v |= (b & 0x7F) << shift
        if (b & 0x80) == 0:
            return v, off
        shift += 7


def _read_sleb(buf: bytes, off: int) -> Tuple[int, int]:
    u, off = _read_uleb(buf, off)
    return (u >> 1) ^ -(u & 1), off


def decompress_lzss(data: bytes) -> bytes:
    """Decompress deterministic LZSS stream (4096-byte window, 3..18-byte matches)."""
    if len(data) < 4:
        raise ValueError("LZSS stream truncated")
    (out_len,) = struct.unpack_from("<I", data, 0)
    if out_len > 9 * (len(data) - 4):
        raise ValueError("Invalid LZSS length")
    out = bytearray(out_len)
    inp = 4
    n = len(data)
    op = 0
    while op < out_len:
        if inp >= n:
            raise ValueError("LZSS flags truncated")
        flags = data[inp]
        inp += 1
        for bit in range(8):
            if op >= out_len:
                break
            if (flags & (1 << bit)) == 0:
                if inp >= n:
                    raise ValueError("LZSS literal truncated")
                out[op] = data[inp]
                inp += 1
                op += 1
            else:
                if inp + 2 > n:
                    raise ValueError("LZSS match truncated")
                tok = data[inp] | (data[inp + 1] << 8)
                inp += 2
                dist = (tok >> 4) + 1
                mlen = (tok & 0x0F) + 3
                if dist > op or op + mlen > out_len:
                    raise ValueError("Invalid LZSS match")
                src = op - dist
                for k in range(mlen):
                    out[op + k] = out[src + k]
                op += mlen
    return bytes(out)


@dataclass(frozen=True)
class CannTables:
    # Sorted non-overlapping ranges: (start, end, char_class, width)
    class_starts: Tuple[int, ...]
    class_ends: Tuple[int, ...]
    class_vals: Tuple[int, ...]
    class_widths: Tuple[int, ...]
    # Drop ranges: (start, end)
    drop_starts: Tuple[int, ...]
    drop_ends: Tuple[int, ...]
    # Nd digit blocks: (zero_cp, script_id)
    nd_zeros: Tuple[int, ...]
    nd_scripts: Tuple[int, ...]
    # Linear fold runs: (start, end, stride, delta)
    fold_run_starts: Tuple[int, ...]
    fold_run_ends: Tuple[int, ...]
    fold_run_strides: Tuple[int, ...]
    fold_run_deltas: Tuple[int, ...]
    # Single codepoint folds: (src, dst)
    fold_single_srcs: Tuple[int, ...]
    fold_single_dsts: Tuple[int, ...]

    @cached_property
    def ascii_columns(self) -> Optional[Tuple[bytes, bytes, bytes]]:
        # bytes.translate runs the common one-to-one mapping in native code.
        # Custom tables with drops or unusual widths use the scalar path.
        entries = list(map(self.entry, range(128)))
        if any(cc < 0 or width != 1 or (cc == CC_SPACE and cp not in (9, 32))
               or (cc == CC_NEWLINE and cp not in (10, 13))
               for cp, (_, cc, _, width) in enumerate(entries)):
            return None
        folded, classes, scripts, _ = zip(*entries)
        padding = bytes(128)
        return bytes(folded) + padding, bytes(classes) + padding, bytes(scripts) + padding

    @cached_property
    def entry(self) -> Callable[[int], Tuple[int, int, int, int]]:
        """Return folded codepoint, class, digit script and width."""
        @lru_cache(maxsize=2048)
        def lookup(cp: int) -> Tuple[int, int, int, int]:
            if cp == 13:
                return 10, CC_NEWLINE, 0, 1
            if self.is_drop(cp):
                return cp, -1, 0, 0
            if cp == 10:
                return 10, CC_NEWLINE, 0, 1
            if cp in (9, 32, 0xA0, 0x1680, 0x202F, 0x205F, 0x3000) or 0x2000 <= cp <= 0x200A:
                return 32, CC_SPACE, 0, 1
            digit, script = self.nd_digit(cp)
            if digit >= 0:
                return 48 + digit, CC_DIGIT, script, 1
            folded = self.fold_cp(cp)
            cc, width = self.classify(folded)
            if cc == CC_SPACE:
                return 32, CC_SPACE, 0, 1
            return folded, cc, 0, width
        return lookup

    def is_drop(self, cp: int) -> bool:
        i = bisect_right(self.drop_starts, cp) - 1
        return i >= 0 and cp <= self.drop_ends[i]

    def nd_digit(self, cp: int) -> Tuple[int, int]:
        """Return (digit, script_id), or (-1, 0) for a non-digit."""
        if cp < 0x0660:
            return (cp - 48, 1) if 48 <= cp <= 57 else (-1, 0)
        if 0xFF10 <= cp <= 0xFF19:
            return cp - 0xFF10, 2
        i = bisect_right(self.nd_zeros, cp) - 1
        if i >= 0 and cp < self.nd_zeros[i] + 10:
            return cp - self.nd_zeros[i], self.nd_scripts[i]
        return (-1, 0)

    def fold_cp(self, cp: int) -> int:
        i = bisect_left(self.fold_single_srcs, cp)
        if i < len(self.fold_single_srcs) and self.fold_single_srcs[i] == cp:
            return self.fold_single_dsts[i]
        if cp < 128:
            return cp + 32 if 65 <= cp <= 90 else cp
        i = bisect_right(self.fold_run_starts, cp) - 1
        if i >= 0 and cp <= self.fold_run_ends[i] and (cp - self.fold_run_starts[i]) % self.fold_run_strides[i] == 0:
            return cp + self.fold_run_deltas[i]
        return cp

    def classify(self, cp: int) -> Tuple[int, int]:
        i = bisect_right(self.class_starts, cp) - 1
        if i >= 0 and cp <= self.class_ends[i]:
            return self.class_vals[i], self.class_widths[i]
        return CC_OTHER, 1


@dataclass(frozen=True)
class ACAutomaton:
    num_states: int
    root_next: Tuple[int, ...]
    advance: Callable[[int, int], int]
    outputs: Tuple[Tuple[Tuple[int, int, bool], ...], ...]  # mask, scalar length, boundary


@dataclass(frozen=True)
class TreeHead:
    head_id: int
    tree_count: int
    base_logit_q10: int
    max_abs_sum: int
    blocks: Tuple[Tuple[tuple, int, int], ...]

    @cached_property
    def _evaluate(self) -> Callable[[bytes, Optional[int]], int]:
        # Messages with different codes often have identical integer features.
        # The per-head cache holds feature bytes and scores, never text or codes.
        blocks, base = self.blocks, self.base_logit_q10

        @lru_cache(maxsize=512)
        def evaluate(features: bytes, cutoff: Optional[int]) -> int:
            total = base
            for trees, lower, upper in blocks:
                for feature, value, left, right in trees:
                    while feature is not None:
                        feature, value, left, right = left if features[feature] <= value else right
                    total += value
                if cutoff is not None:
                    if total + lower >= cutoff:
                        return total + lower
                    if total + upper < cutoff:
                        return total + upper
            return total

        return evaluate

    def score_q10(self, features: List[int]) -> int:
        return self._evaluate(bytes(features), None)

    def meets_threshold(self, features: List[int], cutoff: int) -> bool:
        return self._evaluate(bytes(features), cutoff) >= cutoff


@dataclass(frozen=True)
class DecisionThresholds:
    accept_logit_q10: int
    accept_logit_alpha_q10: int
    conflict_logit_q10: int
    floor_logit_q10: int
    min_margin_q10: int
    max_candidates: int


@dataclass(frozen=True)
class OtpModel:
    format_major: int
    format_minor: int
    feature_set: int
    flags: int
    model_version: int
    unicode_version: int
    same_clause_max_width: int
    cross_clause_max_width: int
    feature_count: int
    cann: CannTables
    automaton: ACAutomaton
    code_head: TreeHead
    thresholds: DecisionThresholds
    meta_json: Optional[str] = None

    @property
    def default_alphanumeric(self) -> bool:
        return bool(self.flags & FLAG_DEFAULT_ALPHANUMERIC)


def _parse_cann(payload: bytes) -> CannTables:
    off = 0
    range_count, off = _read_uleb(payload, off)
    c_starts: List[int] = []
    c_ends: List[int] = []
    c_vals: List[int] = []
    c_widths: List[int] = []
    prev = 0
    for i in range(range_count):
        ds, off = _read_uleb(payload, off)
        dl, off = _read_uleb(payload, off)
        if off >= len(payload):
            raise ValueError("CANN class truncated")
        cw = payload[off]
        off += 1
        s = prev + ds
        e = s + dl
        cc = cw >> 2
        w = cw & 3
        if s > e or e > 0x10FFFF or (i > 0 and s <= prev):
            raise ValueError(f"CANN invalid class range {s:#x}..{e:#x}")
        prev = e
        c_starts.append(s)
        c_ends.append(e)
        c_vals.append(cc)
        c_widths.append(w)

    drop_count, off = _read_uleb(payload, off)
    d_starts: List[int] = []
    d_ends: List[int] = []
    prev = 0
    for i in range(drop_count):
        ds, off = _read_uleb(payload, off)
        dl, off = _read_uleb(payload, off)
        s = prev + ds
        e = s + dl
        if s > e or e > 0x10FFFF or (i > 0 and s <= prev):
            raise ValueError("CANN invalid drop range")
        prev = e
        d_starts.append(s)
        d_ends.append(e)

    nd_count, off = _read_uleb(payload, off)
    nd_zeros: List[int] = []
    nd_scripts: List[int] = []
    prev = 0
    for i in range(nd_count):
        dz, off = _read_uleb(payload, off)
        if off >= len(payload) or not payload[off]:
            raise ValueError("Invalid CANN digit script")
        sid = payload[off]
        off += 1
        z = prev + dz
        if (i > 0 and z <= prev) or z + 9 > 0x10FFFF:
            raise ValueError("CANN invalid nd block")
        prev = z
        nd_zeros.append(z)
        nd_scripts.append(sid)

    fold_run_count, off = _read_uleb(payload, off)
    fr_starts: List[int] = []
    fr_ends: List[int] = []
    fr_strides: List[int] = []
    fr_deltas: List[int] = []
    prev = 0
    for _ in range(fold_run_count):
        ds, off = _read_uleb(payload, off)
        dl, off = _read_uleb(payload, off)
        if off >= len(payload):
            raise ValueError("CANN fold run truncated")
        stride = payload[off]
        off += 1
        delta, off = _read_sleb(payload, off)
        s = prev + ds
        e = s + dl
        if (s > e or stride == 0 or e > 0x10FFFF or s + delta < 0 or e + delta > 0x10FFFF
                or (fr_starts and s <= prev)):
            raise ValueError("CANN invalid fold run")
        prev = s
        fr_starts.append(s)
        fr_ends.append(e)
        fr_strides.append(stride)
        fr_deltas.append(delta)

    fold_single_count, off = _read_uleb(payload, off)
    fs_srcs: List[int] = []
    fs_dsts: List[int] = []
    prev = 0
    for i in range(fold_single_count):
        ds, off = _read_uleb(payload, off)
        dd, off = _read_sleb(payload, off)
        src = prev + ds
        dst = src + dd
        if ((i > 0 and src <= prev) or src > 0x10FFFF or dst < 0 or dst > 0x10FFFF
                or (src < 128 and dst >= 128)):
            raise ValueError("CANN invalid fold single")
        prev = src
        fs_srcs.append(src)
        fs_dsts.append(dst)

    return CannTables(
        tuple(c_starts), tuple(c_ends), tuple(c_vals), tuple(c_widths),
        tuple(d_starts), tuple(d_ends),
        tuple(nd_zeros), tuple(nd_scripts),
        tuple(fr_starts), tuple(fr_ends), tuple(fr_strides), tuple(fr_deltas),
        tuple(fs_srcs), tuple(fs_dsts),
    )


def _build_ac_from_lexi(payload: bytes) -> ACAutomaton:
    off = 0
    if len(payload) < 6:
        raise ValueError("LEXI truncated")
    cat_count, entry_count = struct.unpack_from("<HI", payload, off)
    off += 6
    if cat_count > 32:
        raise ValueError("LEXI category count exceeds 32")

    terms: List[bytes] = []
    matches: List[Tuple[int, int, bool]] = []
    prev_bytes = b""
    for _ in range(entry_count):
        if off + 3 > len(payload):
            raise ValueError("LEXI entry header truncated")
        plen = payload[off]
        slen = payload[off + 1]
        meta = payload[off + 2]
        off += 3
        boundary = bool(meta & 0x80)
        if (meta & 0x40) == 0:
            if (meta & 0x3F) >= cat_count:
                raise ValueError("Invalid LEXI category")
            cat_mask = 1 << (meta & 0x3F)
        else:
            if off + 3 > len(payload):
                raise ValueError("LEXI multi-cat mask truncated")
            cat_mask = _read_u24(payload, off)
            off += 3
        if plen > len(prev_bytes) or plen + slen > 255 or off + slen > len(payload):
            raise ValueError("LEXI entry out of bounds")
        term = prev_bytes[:plen] + payload[off : off + slen]
        off += slen
        if term <= prev_bytes:
            raise ValueError("LEXI entries not strictly sorted")
        prev_bytes = term
        terms.append(term)
        matches.append((cat_mask, len(term.decode("utf-8")), boundary))

    # Sorted terms with the same prefix form a contiguous range. Number states
    # breadth-first so each transition's index is also its destination.
    queue = deque([(0, len(terms), 0)])
    labels = bytearray([0])
    starts = [1]
    fail = [0]
    root = [0] * 256
    dense: List[Optional[List[int]]] = [None] * 257
    outputs: List[Tuple[Tuple[int, int, bool], ...]] = []

    def step(state: int, byte: int) -> int:
        while state:
            lo, hi = starts[state], starts[state + 1]
            if hi - lo >= 16 and state < len(dense) and dense[state] is not None:
                if 0x80 <= byte <= 0xBF:
                    return dense[state][byte - 0x80]
                return root[byte]
            if hi - lo > 1:
                lo = bisect_left(labels, byte, lo, hi)
            if lo < hi and labels[lo] == byte:
                return lo
            state = fail[state]
        return root[byte]

    while queue:
        first, stop, depth = queue.popleft()
        state = len(outputs)
        suffix = fail[state]
        inherited = outputs[suffix] if state else ()
        if first < stop and len(terms[first]) == depth:
            inherited += (matches[first],)
            first += 1
        outputs.append(inherited)
        while first < stop:
            byte = terms[first][depth]
            end = first + 1
            while end < stop and terms[end][depth] == byte:
                end += 1
            if not state:
                root[byte] = len(labels)
            fail.append(step(suffix, byte) if state else 0)
            labels.append(byte)
            queue.append((first, end, depth + 1))
            first = end
        if depth == 1 and len(labels) - starts[state] >= 16 and 0x80 <= labels[starts[state]] <= labels[-1] <= 0xBF:
            table = [0] * 64
            for k in range(starts[state], len(labels)):
                table[labels[k] - 0x80] = k
            dense[state] = table
        starts.append(len(labels))

    # Bounded per-model memoization of automaton transitions. No message or
    # candidate string is retained. UTF-8 encoding is below the cache boundary.
    @lru_cache(maxsize=4096)
    def advance(state: int, cp: int) -> int:
        if cp < 128:
            return step(state, cp)
        for byte in chr(cp).encode("utf-8", "surrogatepass"):
            state = step(state, byte)
        return state

    return ACAutomaton(len(labels), tuple(root), advance, tuple(outputs))


def _parse_tree_section(payload: bytes, feature_count: int) -> TreeHead:
    off = 0
    if len(payload) < 2:
        raise ValueError("TREE truncated")
    (head_count,) = struct.unpack_from("<H", payload, off)
    off += 2
    code_head: Optional[TreeHead] = None
    for _ in range(head_count):
        if off + 12 > len(payload):
            raise ValueError("TREE head header truncated")
        head_id, tree_count, base_logit, max_abs = struct.unpack_from("<HHiI", payload, off)
        off += 12
        if max_abs >= (1 << 31):
            raise ValueError("TREE max_abs_sum exceeds i32 safety bound")
        roots = []
        bounds = []
        for _ in range(tree_count):
            if off >= len(payload):
                raise ValueError("TREE nodeCount truncated")
            count = payload[off]
            off += 1
            if not count or off + count * 3 > len(payload):
                raise ValueError("TREE nodes truncated")
            # Child offsets are forward-only. Linking in reverse order avoids
            # retaining both the original columns and the linked forest.
            nodes: list = [None] * count
            leaves = []
            for i in reversed(range(count)):
                pos = off + 3 * i
                feature = payload[pos]
                if feature == 0xFF:
                    value = struct.unpack_from("<h", payload, pos + 1)[0]
                    nodes[i] = (None, value, None, None)
                    leaves.append(value)
                else:
                    right = payload[pos + 2]
                    if feature >= feature_count or not i < right < count:
                        raise ValueError("Invalid TREE split")
                    nodes[i] = (feature, payload[pos + 1], nodes[i + 1], nodes[right])
            roots.append(nodes[0])
            bounds.append((min(leaves), max(leaves)))
            off += count * 3
        if head_id == 0:
            # Each block stores conservative bounds on the remaining logit.
            blocks = []
            lower = upper = 0
            for start in reversed(range(0, tree_count, 8)):
                blocks.append((tuple(roots[start:start + 8]), lower, upper))
                for lo, hi in bounds[start:start + 8]:
                    lower += lo
                    upper += hi
            code_head = TreeHead(head_id, tree_count, base_logit, max_abs, tuple(reversed(blocks)))
    if code_head is None:
        raise ValueError("TREE missing head_id=0 (CODE_SCORER)")
    return code_head


def load_model(data: bytes) -> OtpModel:
    if len(data) < 32:
        raise ValueError("Model too short")
    if data[:4] != MAGIC:
        raise ValueError("Invalid OTPX magic")
    fmt_maj, fmt_min, feat_set, flags, model_ver, uni_ver, expected_crc, sec_count, reserved = (
        struct.unpack_from("<HHHHIIIII", data, 4)
    )
    if fmt_maj != FORMAT_MAJOR:
        raise ValueError(f"Unsupported formatMajor {fmt_maj}")
    if feat_set != FEATURE_SET_V1:
        raise ValueError(f"Unsupported featureSet {feat_set}")
    actual_crc = zlib.crc32(data[32:]) & 0xFFFFFFFF
    if actual_crc != expected_crc:
        raise ValueError(f"CRC32 mismatch: expected {expected_crc:#x}, got {actual_crc:#x}")
    dir_end = 32 + sec_count * 12
    if dir_end > len(data):
        raise ValueError("Section table truncated")

    sections: dict[bytes, bytes] = {}
    for i in range(sec_count):
        s_off = 32 + i * 12
        fourcc = data[s_off : s_off + 4]
        off, length = struct.unpack_from("<II", data, s_off + 4)
        if off < dir_end or off + length > len(data):
            raise ValueError(f"Section {fourcc!r} out of bounds")
        if fourcc not in (b"CANN", b"LEXI", b"FEAT", b"TREE", b"DECI") and 65 <= fourcc[0] <= 90:
            raise ValueError(f"Unknown critical section {fourcc!r}")
        sections[fourcc] = data[off : off + length]

    for req in (b"CANN", b"LEXI", b"FEAT", b"TREE", b"DECI"):
        if req not in sections:
            raise ValueError(f"Missing critical section {req!r}")

    # FEAT
    feat_payload = sections[b"FEAT"]
    if len(feat_payload) < 8 + 2 * FEATURE_COUNT:
        raise ValueError("FEAT truncated")
    feat_count, same_w, cross_w, _ = struct.unpack_from("<HHHH", feat_payload, 0)
    if feat_count != FEATURE_COUNT:
        raise ValueError(f"Unexpected featureCount {feat_count}")

    if struct.unpack_from(f"<{feat_count}H", feat_payload, 8) != tuple(range(feat_count)):
        raise ValueError("Unexpected FEAT ordering")

    cann = _parse_cann(sections[b"CANN"])
    automaton = _build_ac_from_lexi(sections[b"LEXI"])
    code_head = _parse_tree_section(sections[b"TREE"], feat_count)

    # DECI
    deci_payload = sections[b"DECI"]
    if len(deci_payload) < 24:
        raise ValueError("DECI truncated")
    acc, acc_a, conf, flr, min_m, max_c, _ = struct.unpack_from("<iiiiiHH", deci_payload, 0)
    thresholds = DecisionThresholds(
        accept_logit_q10=acc,
        accept_logit_alpha_q10=acc_a,
        conflict_logit_q10=conf,
        floor_logit_q10=flr,
        min_margin_q10=min_m,
        max_candidates=max_c,
    )
    meta_json = sections[b"meta"].decode("utf-8") if b"meta" in sections else None
    return OtpModel(
        format_major=fmt_maj,
        format_minor=fmt_min,
        feature_set=feat_set,
        flags=flags,
        model_version=model_ver,
        unicode_version=uni_ver,
        same_clause_max_width=same_w,
        cross_clause_max_width=cross_w,
        feature_count=feat_count,
        cann=cann,
        automaton=automaton,
        code_head=code_head,
        thresholds=thresholds,
        meta_json=meta_json,
    )
