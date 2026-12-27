"""Binary .otpx model loader, CANN lookup, codepoint DFA Aho-Corasick, and integer GBDT evaluator."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import deque
from dataclasses import dataclass
from functools import cached_property, lru_cache
import struct, zlib
from typing import Callable, Dict, List, Optional, Tuple

MAGIC, FORMAT_MAJOR, FEATURE_SET_V1, FEATURE_COUNT, FLAG_DEFAULT_ALPHANUMERIC = b"OTPX", 1, 1, 48, 1
(CC_OTHER, CC_SPACE, CC_NEWLINE, CC_DIGIT, CC_ASCII_LETTER, CC_OTHER_LETTER, CC_LETTER_CONT,
 CC_CURRENCY, CC_CLAUSE_HARD, CC_COLON, CC_OPEN_BRACKET, CC_CLOSE_BRACKET, CC_PUNCT_JOIN) = range(13)
(CAT_STRONG_LABEL, CAT_SHORT_LABEL, CAT_WEAK_LABEL, CAT_AUTH_PURPOSE, CAT_INPUT_ACTION, CAT_EXPIRY,
 CAT_SECRECY, CAT_REF_BEFORE, CAT_REF_AFTER, CAT_OTHER_PURPOSE, CAT_DESTINATION, CAT_PASSIVE_STATUS,
 CAT_DISTRACTION, CAT_UNIT_TIME, CAT_COPULA, CAT_ALTERNATIVE, CAT_LIST_INTRO, CAT_CHANGE_CONTACT,
 CAT_APPROVAL) = range(19)
CATEGORY_COUNT = 19
CATEGORY_NAMES: Tuple[str, ...] = (
    "strongLabel", "shortLabel", "weakLabel", "authPurpose", "inputAction", "expiry", "secrecy",
    "refBefore", "refAfter", "otherPurpose", "destination", "passiveStatus", "distraction", "unitTime",
    "copula", "alternative", "listIntro", "changeContact", "approval",
)
_SPACE_CPS = frozenset((9, 32, 0xA0, 0x1680, 0x202F, 0x205F, 0x3000, *range(0x2000, 0x200B)))


def _read_uleb(buf: bytes, off: int) -> Tuple[int, int]:
    v = shift = 0; n = len(buf)
    while True:
        if off >= n or shift > 21: raise ValueError("Invalid CANN integer")
        b = buf[off]; off += 1; v |= (b & 0x7F) << shift
        if not (b & 0x80): return v, off
        shift += 7


def _read_sleb(buf: bytes, off: int) -> Tuple[int, int]:
    u, off = _read_uleb(buf, off)
    return (u >> 1) ^ -(u & 1), off


def decompress_lzss(data: bytes) -> bytes:
    if len(data) < 4: raise ValueError("LZSS stream truncated")
    (out_len,) = struct.unpack_from("<I", data, 0)
    if out_len > 9 * (len(data) - 4): raise ValueError("Invalid LZSS length")
    out, inp, n, op = bytearray(out_len), 4, len(data), 0
    while op < out_len:
        if inp >= n: raise ValueError("LZSS flags truncated")
        flags = data[inp]; inp += 1
        for bit in range(8):
            if op >= out_len: break
            if not (flags & (1 << bit)):
                if inp >= n: raise ValueError("LZSS literal truncated")
                out[op] = data[inp]; inp += 1; op += 1
            else:
                if inp + 2 > n: raise ValueError("LZSS match truncated")
                tok = data[inp] | (data[inp + 1] << 8); inp += 2
                dist, mlen = (tok >> 4) + 1, (tok & 0x0F) + 3
                if dist > op or op + mlen > out_len: raise ValueError("Invalid LZSS match")
                src = op - dist
                for k in range(mlen): out[op + k] = out[src + k]
                op += mlen
    return bytes(out)


@dataclass(frozen=True)
class CannTables:
    class_starts: Tuple[int, ...]; class_ends: Tuple[int, ...]; class_vals: Tuple[int, ...]; class_widths: Tuple[int, ...]
    drop_starts: Tuple[int, ...]; drop_ends: Tuple[int, ...]; nd_zeros: Tuple[int, ...]; nd_scripts: Tuple[int, ...]
    fold_run_starts: Tuple[int, ...]; fold_run_ends: Tuple[int, ...]; fold_run_strides: Tuple[int, ...]; fold_run_deltas: Tuple[int, ...]
    fold_single_srcs: Tuple[int, ...]; fold_single_dsts: Tuple[int, ...]

    @cached_property
    def ascii_columns(self) -> Optional[Tuple[bytes, bytes, bytes]]:
        entries = [self._lookup_cp(cp) for cp in range(128)]
        if any(cc < 0 or w != 1 or (cc == CC_SPACE and cp not in (9, 32)) or (cc == CC_NEWLINE and cp not in (10, 13))
               for cp, (_, cc, _, w) in enumerate(entries)):
            return None
        folded, classes, scripts, _ = zip(*entries); pad = bytes(128)
        return bytes(folded) + pad, bytes(classes) + pad, bytes(scripts) + pad

    @cached_property
    def char_cache(self) -> Dict[str, Tuple[int, int, int, int]]:
        return {chr(cp): self._lookup_cp(cp) for cp in range(128)}

    def _lookup_cp(self, cp: int) -> Tuple[int, int, int, int]:
        if cp == 13: return 10, CC_NEWLINE, 0, 1
        if self.is_drop(cp): return cp, -1, 0, 0
        if cp == 10: return 10, CC_NEWLINE, 0, 1
        if cp in _SPACE_CPS: return 32, CC_SPACE, 0, 1
        digit, script = self.nd_digit(cp)
        if digit >= 0: return 48 + digit, CC_DIGIT, script, 1
        folded = self.fold_cp(cp); cc, w = self.classify(folded)
        return (32, CC_SPACE, 0, 1) if cc == CC_SPACE else (folded, cc, 0, w)

    @cached_property
    def entry(self) -> Callable[[int], Tuple[int, int, int, int]]:
        return lru_cache(maxsize=2048)(self._lookup_cp)

    def fill_chars(self, text: str) -> None:
        cache = self.char_cache
        if len(cache) > 4096:
            cache.clear()
            for cp in range(128): cache[chr(cp)] = self._lookup_cp(cp)
        for ch in set(text):
            if ch not in cache: cache[ch] = self._lookup_cp(ord(ch))

    def is_drop(self, cp: int) -> bool:
        i = bisect_right(self.drop_starts, cp) - 1; return i >= 0 and cp <= self.drop_ends[i]

    def nd_digit(self, cp: int) -> Tuple[int, int]:
        if cp < 0x0660: return (cp - 48, 1) if 48 <= cp <= 57 else (-1, 0)
        if 0xFF10 <= cp <= 0xFF19: return cp - 0xFF10, 2
        i = bisect_right(self.nd_zeros, cp) - 1
        return (cp - self.nd_zeros[i], self.nd_scripts[i]) if i >= 0 and cp < self.nd_zeros[i] + 10 else (-1, 0)

    def fold_cp(self, cp: int) -> int:
        i = bisect_left(self.fold_single_srcs, cp)
        if i < len(self.fold_single_srcs) and self.fold_single_srcs[i] == cp: return self.fold_single_dsts[i]
        if cp < 128: return cp + 32 if 65 <= cp <= 90 else cp
        i = bisect_right(self.fold_run_starts, cp) - 1
        if i >= 0 and cp <= self.fold_run_ends[i] and (cp - self.fold_run_starts[i]) % self.fold_run_strides[i] == 0:
            return cp + self.fold_run_deltas[i]
        return cp

    def classify(self, cp: int) -> Tuple[int, int]:
        i = bisect_right(self.class_starts, cp) - 1
        return (self.class_vals[i], self.class_widths[i]) if i >= 0 and cp <= self.class_ends[i] else (CC_OTHER, 1)


@dataclass(frozen=True)
class ACAutomaton:
    num_states: int; root_get: Callable[[int, int], int]; root_ascii: Tuple[int, ...]
    merged_get: Tuple[Callable[[int], Optional[int]], ...]; goto_get: Tuple[Callable[[int], Optional[int]], ...]
    outputs: Tuple[Tuple[Tuple[int, int, bool], ...], ...]; unit_time_outs: Tuple[Optional[Tuple[int, bool]], ...]


@dataclass(frozen=True)
class TreeHead:
    head_id: int; tree_count: int; base_logit_q10: int; max_abs_sum: int
    blocks: Tuple[Tuple[tuple, int, int], ...]

    @cached_property
    def _evaluate(self) -> Callable[[bytes, Optional[int]], int]:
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
                    if total + lower >= cutoff: return total + lower
                    if total + upper < cutoff: return total + upper
            return total
        return evaluate

    def score_q10(self, features: List[int]) -> int: return self._evaluate(bytes(features), None)
    def meets_threshold(self, features: List[int], cutoff: int) -> bool: return self._evaluate(bytes(features), cutoff) >= cutoff


@dataclass(frozen=True)
class DecisionThresholds:
    accept_logit_q10: int; accept_logit_alpha_q10: int; conflict_logit_q10: int
    floor_logit_q10: int; min_margin_q10: int; max_candidates: int


@dataclass(frozen=True)
class OtpModel:
    format_major: int; format_minor: int; feature_set: int; flags: int; model_version: int; unicode_version: int
    same_clause_max_width: int; cross_clause_max_width: int; feature_count: int
    cann: CannTables; automaton: ACAutomaton; code_head: TreeHead; thresholds: DecisionThresholds
    meta_json: Optional[str] = None
    @property
    def default_alphanumeric(self) -> bool: return bool(self.flags & FLAG_DEFAULT_ALPHANUMERIC)


def _parse_cann(payload: bytes) -> CannTables:
    off, plen = 0, len(payload)
    def read_ranges(with_byte: bool = False):
        nonlocal off
        cnt, off = _read_uleb(payload, off); starts, ends, extra, prev = [], [], [], 0
        for i in range(cnt):
            ds, off = _read_uleb(payload, off); dl, off = _read_uleb(payload, off); s, e = prev + ds, prev + ds + dl
            if with_byte:
                if off >= plen: raise ValueError("CANN class truncated")
                extra.append(payload[off]); off += 1
            if s > e or e > 0x10FFFF or (i > 0 and s <= prev): raise ValueError("CANN invalid range")
            prev = e; starts.append(s); ends.append(e)
        return starts, ends, extra

    cs, ce, cws = read_ranges(True); ds, de, _ = read_ranges(False)
    nd_count, off = _read_uleb(payload, off); nd_z, nd_s, prev = [], [], 0
    for i in range(nd_count):
        dz, off = _read_uleb(payload, off)
        if off >= plen or not payload[off]: raise ValueError("Invalid CANN digit script")
        sid = payload[off]; off += 1; z = prev + dz
        if (i > 0 and z <= prev) or z + 9 > 0x10FFFF: raise ValueError("CANN invalid nd block")
        prev = z; nd_z.append(z); nd_s.append(sid)

    fr_count, off = _read_uleb(payload, off); fr_s, fr_e, fr_st, fr_d, prev = [], [], [], [], 0
    for i in range(fr_count):
        d0, off = _read_uleb(payload, off); dl, off = _read_uleb(payload, off)
        if off >= plen: raise ValueError("CANN fold run truncated")
        stride = payload[off]; off += 1; delta, off = _read_sleb(payload, off); s, e = prev + d0, prev + d0 + dl
        if s > e or not stride or e > 0x10FFFF or s + delta < 0 or e + delta > 0x10FFFF or (i > 0 and s <= prev): raise ValueError("CANN invalid fold run")
        prev = s; fr_s.append(s); fr_e.append(e); fr_st.append(stride); fr_d.append(delta)

    fs_count, off = _read_uleb(payload, off); fs_s, fs_d, prev = [], [], 0
    for i in range(fs_count):
        d0, off = _read_uleb(payload, off); dd, off = _read_sleb(payload, off); src, dst = prev + d0, prev + d0 + dd
        if (i > 0 and src <= prev) or src > 0x10FFFF or dst < 0 or dst > 0x10FFFF or (src < 128 and dst >= 128): raise ValueError("CANN invalid fold single")
        prev = src; fs_s.append(src); fs_d.append(dst)

    return CannTables(tuple(cs), tuple(ce), tuple(cw >> 2 for cw in cws), tuple(cw & 3 for cw in cws),
                      tuple(ds), tuple(de), tuple(nd_z), tuple(nd_s), tuple(fr_s), tuple(fr_e), tuple(fr_st), tuple(fr_d), tuple(fs_s), tuple(fs_d))


def _build_ac_from_lexi(payload: bytes) -> ACAutomaton:
    if len(payload) < 6: raise ValueError("LEXI truncated")
    cat_count, entry_count = struct.unpack_from("<HI", payload, 0)
    if cat_count > 32: raise ValueError("LEXI category count exceeds 32")
    off, prev_b, raw_terms = 6, b"", []
    for _ in range(entry_count):
        if off + 3 > len(payload): raise ValueError("LEXI truncated")
        plen, slen, meta = payload[off], payload[off + 1], payload[off + 2]; off += 3; boundary = bool(meta & 0x80)
        if not (meta & 0x40):
            if (meta & 0x3F) >= cat_count: raise ValueError("Invalid LEXI category")
            cat_mask = 1 << (meta & 0x3F)
        else:
            if off + 3 > len(payload): raise ValueError("LEXI mask truncated")
            cat_mask = payload[off] | (payload[off + 1] << 8) | (payload[off + 2] << 16); off += 3
        if plen > len(prev_b) or plen + slen > 255 or off + slen > len(payload): raise ValueError("LEXI bounds")
        term = prev_b[:plen] + payload[off : off + slen]; off += slen
        if term <= prev_b: raise ValueError("LEXI order")
        prev_b = term; cps = tuple(map(ord, term.decode("utf-8"))); exp, m = [], cat_mask
        while m: exp.append(((m & -m).bit_length() - 1, len(cps), boundary)); m &= m - 1
        raw_terms.append((cps, tuple(exp)))

    raw_terms.sort(key=lambda item: item[0])
    cp_terms, term_outs = [t for t, _ in raw_terms], [o for _, o in raw_terms]
    queue, goto, fail, outputs, root = deque([(0, len(cp_terms), 0)]), [], [0], [], {}
    def step_cp(s: int, cp: int) -> int:
        while s:
            nxt = goto[s].get(cp)
            if nxt is not None: return nxt
            s = fail[s]
        return root.get(cp, 0)

    while queue:
        first, stop, depth = queue.popleft(); st = len(outputs); suf = fail[st]
        inh = outputs[suf] if st else ()
        if first < stop and len(cp_terms[first]) == depth: inh += term_outs[first]; first += 1
        outputs.append(inh); edges: Dict[int, int] = {}; goto.append(edges)
        while first < stop:
            cp, end = cp_terms[first][depth], first + 1
            while end < stop and cp_terms[end][depth] == cp: end += 1
            child = len(fail); edges[cp] = child
            if not st: root[cp] = child
            fail.append(step_cp(suf, cp) if st else 0); queue.append((first, end, depth + 1)); first = end

    empty_dict: Dict[int, int] = {}; merged: List[Dict[int, int]] = [root]
    for s in range(1, len(outputs)):
        f, own = fail[s], goto[s]
        if not own: merged.append(merged[f] if f else empty_dict)
        elif not f or merged[f] is empty_dict: merged.append(own)
        else: d = merged[f].copy(); d.update(own); merged.append(d)
    ut_outs = tuple(next(((ln, wb) for cid, ln, wb in o if cid == CAT_UNIT_TIME), None) for o in outputs)
    root_ascii = tuple(root.get(cp, 0) for cp in range(128))
    return ACAutomaton(len(outputs), root.get, root_ascii, tuple(d.get for d in merged), tuple(d.get for d in goto), tuple(outputs), ut_outs)


def _parse_tree_section(payload: bytes, feature_count: int) -> TreeHead:
    if len(payload) < 2: raise ValueError("TREE truncated")
    (head_count,) = struct.unpack_from("<H", payload, 0); off = 2; code_head: Optional[TreeHead] = None
    for _ in range(head_count):
        if off + 12 > len(payload): raise ValueError("TREE head truncated")
        head_id, tree_count, base_logit, max_abs = struct.unpack_from("<HHiI", payload, off); off += 12
        if max_abs >= (1 << 31): raise ValueError("TREE max_abs_sum overflow")
        roots, bounds = [], []
        for _ in range(tree_count):
            if off >= len(payload): raise ValueError("TREE nodeCount truncated")
            count = payload[off]; off += 1
            if not count or off + count * 3 > len(payload): raise ValueError("TREE nodes truncated")
            nodes: list = [None] * count; leaves = []
            for i in reversed(range(count)):
                pos = off + 3 * i; feat = payload[pos]
                if feat == 0xFF:
                    val = struct.unpack_from("<h", payload, pos + 1)[0]; nodes[i] = (None, val, None, None); leaves.append(val)
                else:
                    right = payload[pos + 2]
                    if feat >= feature_count or not i < right < count: raise ValueError("Invalid TREE split")
                    nodes[i] = (feat, payload[pos + 1], nodes[i + 1], nodes[right])
            roots.append(nodes[0]); bounds.append((min(leaves), max(leaves))); off += count * 3
        if head_id == 0:
            blocks, lo, hi = [], 0, 0
            for start in reversed(range(0, tree_count, 4)):
                blocks.append((tuple(roots[start : start + 4]), lo, hi))
                for l0, h0 in bounds[start : start + 4]: lo += l0; hi += h0
            code_head = TreeHead(head_id, tree_count, base_logit, max_abs, tuple(reversed(blocks)))
    if code_head is None: raise ValueError("TREE missing head_id=0")
    return code_head


def load_model(data: bytes) -> OtpModel:
    if len(data) < 32 or data[:4] != MAGIC: raise ValueError("Invalid or short OTPX model")
    fmt_maj, fmt_min, feat_set, flags, model_ver, uni_ver, expected_crc, sec_count, _ = struct.unpack_from("<HHHHIIIII", data, 4)
    if fmt_maj != FORMAT_MAJOR or feat_set != FEATURE_SET_V1: raise ValueError("Unsupported model header")
    if (zlib.crc32(data[32:]) & 0xFFFFFFFF) != expected_crc: raise ValueError("CRC32 mismatch")
    dir_end = 32 + sec_count * 12
    if dir_end > len(data): raise ValueError("Section table truncated")
    known = (b"CANN", b"LEXI", b"FEAT", b"TREE", b"DECI"); sections: Dict[bytes, bytes] = {}
    for i in range(sec_count):
        s_off = 32 + i * 12; tag = data[s_off : s_off + 4]; off, length = struct.unpack_from("<II", data, s_off + 4)
        if off < dir_end or off + length > len(data): raise ValueError(f"Section {tag!r} out of bounds")
        if tag not in known and 65 <= tag[0] <= 90: raise ValueError(f"Unknown critical section {tag!r}")
        sections[tag] = data[off : off + length]
    for req in known:
        if req not in sections: raise ValueError(f"Missing critical section {req!r}")
    feat_p = sections[b"FEAT"]
    if len(feat_p) < 8 + 2 * FEATURE_COUNT: raise ValueError("FEAT truncated")
    feat_count, same_w, cross_w, _ = struct.unpack_from("<HHHH", feat_p, 0)
    if feat_count != FEATURE_COUNT or struct.unpack_from(f"<{feat_count}H", feat_p, 8) != tuple(range(feat_count)): raise ValueError("Unexpected FEAT schema")
    deci_p = sections[b"DECI"]
    if len(deci_p) < 24: raise ValueError("DECI truncated")
    acc, acc_a, conf, flr, min_m, max_c, _ = struct.unpack_from("<iiiiiHH", deci_p, 0)
    return OtpModel(fmt_maj, fmt_min, feat_set, flags, model_ver, uni_ver, same_w, cross_w, feat_count,
                    _parse_cann(sections[b"CANN"]), _build_ac_from_lexi(sections[b"LEXI"]),
                    _parse_tree_section(sections[b"TREE"], feat_count), DecisionThresholds(acc, acc_a, conf, flr, min_m, max_c),
                    sections[b"meta"].decode("utf-8") if b"meta" in sections else None)
