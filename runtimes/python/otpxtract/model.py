"""Binary .otpx model loader, CANN table lookup, CSR Aho-Corasick builder, and integer GBDT evaluator.

Zero third-party dependencies. Pure integer/byte operations matching spec/FORMAT.md v1.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import struct
import zlib
from typing import List, Optional, Tuple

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
        if off >= n:
            raise ValueError("ULEB128 truncated")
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
                out[op] = data[inp]
                inp += 1
                op += 1
            else:
                tok = data[inp] | (data[inp + 1] << 8)
                inp += 2
                dist = (tok >> 4) + 1
                mlen = (tok & 0x0F) + 3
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
    # Precomputed ASCII 0..127 fast tables
    ascii_class: Tuple[int, ...]
    ascii_width: Tuple[int, ...]
    ascii_fold: Tuple[int, ...]
    ascii_drop: Tuple[bool, ...]
    # Fast per-ASCII tuple: (kind, folded_cp, char_class, width, is_upper)
    # kind: 0=normal, 1=drop, 2=space, 3=newline, 4=cr, 5=digit
    ascii_lut: Tuple[Tuple[int, int, int, int, bool], ...]

    def is_drop(self, cp: int) -> bool:
        if cp < 128:
            return self.ascii_drop[cp]
        starts = self.drop_starts
        lo, hi = 0, len(starts) - 1
        while lo <= hi:
            mid = (lo + hi) >> 1
            if cp < starts[mid]:
                hi = mid - 1
            elif cp > self.drop_ends[mid]:
                lo = mid + 1
            else:
                return True
        return False

    def nd_digit(self, cp: int) -> Tuple[int, int]:
        """Return (digit 0..9, script_id 1..68) or (-1, 0)."""
        if 48 <= cp <= 57:
            return (cp - 48, 1)
        if cp < 0x0660:
            return (-1, 0)
        if 0xFF10 <= cp <= 0xFF19:
            return (cp - 0xFF10, 2)
        zeros = self.nd_zeros
        lo, hi = 0, len(zeros) - 1
        while lo <= hi:
            mid = (lo + hi) >> 1
            z = zeros[mid]
            if cp < z:
                hi = mid - 1
            elif cp > z + 9:
                lo = mid + 1
            else:
                return (cp - z, self.nd_scripts[mid])
        return (-1, 0)

    def fold_cp(self, cp: int) -> int:
        if cp < 128:
            return self.ascii_fold[cp]
        # Single map first (exact overrides take priority)
        srcs = self.fold_single_srcs
        lo, hi = 0, len(srcs) - 1
        while lo <= hi:
            mid = (lo + hi) >> 1
            s = srcs[mid]
            if cp < s:
                hi = mid - 1
            elif cp > s:
                lo = mid + 1
            else:
                return self.fold_single_dsts[mid]
        # Strided linear runs
        rstarts = self.fold_run_starts
        lo, hi = 0, len(rstarts) - 1
        while lo <= hi:
            mid = (lo + hi) >> 1
            if cp < rstarts[mid]:
                hi = mid - 1
            elif cp > self.fold_run_ends[mid]:
                lo = mid + 1
            else:
                stride = self.fold_run_strides[mid]
                if (cp - rstarts[mid]) % stride == 0:
                    return cp + self.fold_run_deltas[mid]
                return cp
        return cp

    def classify(self, cp: int) -> Tuple[int, int]:
        """Return (char_class, width) for an already-folded codepoint."""
        if cp < 128:
            return (self.ascii_class[cp], self.ascii_width[cp])
        starts = self.class_starts
        lo, hi = 0, len(starts) - 1
        while lo <= hi:
            mid = (lo + hi) >> 1
            if cp < starts[mid]:
                hi = mid - 1
            elif cp > self.class_ends[mid]:
                lo = mid + 1
            else:
                return (self.class_vals[mid], self.class_widths[mid])
        return (CC_OTHER, 1)


@dataclass(frozen=True)
class ACAutomaton:
    """CSR Aho-Corasick with root[256] dense table and depth-1 high-fanout dense tables."""
    num_states: int
    root_next: Tuple[int, ...]             # 256 entries
    dense_map: Tuple[int, ...]             # state -> dense table index or -1
    dense_tables: Tuple[Tuple[int, ...], ...]  # each 64 entries for b in 0x80..0xBF or 256
    dense_base: Tuple[int, ...]            # starting byte for each dense table (0 or 0x80)
    dense_len: Tuple[int, ...]             # 64 or 256
    edge_start: Tuple[int, ...]            # len = num_states + 1
    edge_byte: Tuple[int, ...]
    edge_next: Tuple[int, ...]
    fail: Tuple[int, ...]
    out_start: Tuple[int, ...]             # len = num_states + 1
    out_cat_mask: Tuple[int, ...]
    out_cp_len: Tuple[int, ...]
    out_flags: Tuple[int, ...]

    def step(self, state: int, b: int) -> int:
        while True:
            if state == 0:
                return self.root_next[b]
            d_idx = self.dense_map[state]
            if d_idx >= 0:
                base = self.dense_base[d_idx]
                rel = b - base
                if 0 <= rel < self.dense_len[d_idx]:
                    nxt = self.dense_tables[d_idx][rel]
                    if nxt != 0:
                        return nxt
                # Also check CSR fallback if byte outside dense range (rare)
                if rel < 0 or rel >= self.dense_len[d_idx]:
                    lo = self.edge_start[state]
                    hi = self.edge_start[state + 1]
                    eb = self.edge_byte
                    for k in range(lo, hi):
                        if eb[k] == b:
                            return self.edge_next[k]
                state = self.fail[state]
                continue
            lo = self.edge_start[state]
            hi = self.edge_start[state + 1]
            eb = self.edge_byte
            if hi - lo <= 8:
                found = -1
                for k in range(lo, hi):
                    if eb[k] == b:
                        found = self.edge_next[k]
                        break
                if found >= 0:
                    return found
            else:
                l_i, r_i = lo, hi - 1
                found = -1
                while l_i <= r_i:
                    mid = (l_i + r_i) >> 1
                    mb = eb[mid]
                    if mb == b:
                        found = self.edge_next[mid]
                        break
                    if mb < b:
                        l_i = mid + 1
                    else:
                        r_i = mid - 1
                if found >= 0:
                    return found
            state = self.fail[state]


@dataclass(frozen=True)
class TreeHead:
    head_id: int
    tree_count: int
    base_logit_q10: int
    max_abs_sum: int
    tree_offsets: Tuple[int, ...]   # len = tree_count
    feat_idx: Tuple[int, ...]       # 0xFF => leaf
    threshold: Tuple[int, ...]      # u8 for internal
    right_or_leaf: Tuple[int, ...]  # u16 right offset for internal, i16 leaf value for leaf

    def score_q10(self, features: List[int]) -> int:
        total = self.base_logit_q10
        f_idx = self.feat_idx
        thr = self.threshold
        rol = self.right_or_leaf
        for root in self.tree_offsets:
            node = root
            while True:
                fi = f_idx[node]
                if fi == 0xFF:
                    total += rol[node]
                    break
                if features[fi] <= thr[node]:
                    node += 1
                else:
                    node = root + rol[node]
        return total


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
        stride = payload[off]
        off += 1
        delta, off = _read_sleb(payload, off)
        s = prev + ds
        e = s + dl
        if s > e or stride == 0:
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
        if (i > 0 and src <= prev) or dst < 0 or dst > 0x10FFFF:
            raise ValueError("CANN invalid fold single")
        prev = src
        fs_srcs.append(src)
        fs_dsts.append(dst)

    # Precompute ASCII 0..127 fast tables
    ascii_drop = [False] * 128
    for s, e in zip(d_starts, d_ends):
        if s >= 128:
            break
        for cp in range(s, min(e, 127) + 1):
            ascii_drop[cp] = True
    ascii_fold = [cp + 32 if 65 <= cp <= 90 else cp for cp in range(128)]
    for s, d in zip(fs_srcs, fs_dsts):
        if s < 128:
            ascii_fold[s] = d
    ascii_class = [CC_OTHER] * 128
    ascii_width = [1] * 128
    for s, e, cc, w in zip(c_starts, c_ends, c_vals, c_widths):
        if s >= 128:
            break
        for cp in range(s, min(e, 127) + 1):
            ascii_class[cp] = cc
            ascii_width[cp] = w

    ascii_lut: List[Tuple[int, int, int, int, bool]] = []
    for cp in range(128):
        if cp == 0x0D:
            ascii_lut.append((4, 0x0A, CC_NEWLINE, 1, False))
        elif ascii_drop[cp]:
            ascii_lut.append((1, cp, CC_OTHER, 0, False))
        elif cp == 0x20 or cp == 0x09:
            ascii_lut.append((2, 0x20, CC_SPACE, 1, False))
        elif cp == 0x0A:
            ascii_lut.append((3, 0x0A, CC_NEWLINE, 1, False))
        elif 48 <= cp <= 57:
            ascii_lut.append((5, cp, CC_DIGIT, 1, False))
        else:
            f = ascii_fold[cp]
            cc = ascii_class[f]
            w = ascii_width[f]
            kind = 2 if cc == CC_SPACE else 0
            ascii_lut.append((kind, f, cc, w, 65 <= cp <= 90))

    return CannTables(
        tuple(c_starts), tuple(c_ends), tuple(c_vals), tuple(c_widths),
        tuple(d_starts), tuple(d_ends),
        tuple(nd_zeros), tuple(nd_scripts),
        tuple(fr_starts), tuple(fr_ends), tuple(fr_strides), tuple(fr_deltas),
        tuple(fs_srcs), tuple(fs_dsts),
        tuple(ascii_class), tuple(ascii_width), tuple(ascii_fold), tuple(ascii_drop),
        tuple(ascii_lut),
    )


def _build_ac_from_lexi(payload: bytes) -> ACAutomaton:
    off = 0
    if len(payload) < 6:
        raise ValueError("LEXI truncated")
    cat_count, entry_count = struct.unpack_from("<HI", payload, off)
    off += 6
    if cat_count > 32:
        raise ValueError("LEXI category count exceeds 32")

    # Build LCRS trie in O(total bytes) taking advantage of sorted UTF-8 entries
    first_child: List[int] = [-1]
    last_child: List[int] = [-1]
    next_sib: List[int] = [-1]
    node_byte: List[int] = [0]
    node_outs: List[List[Tuple[int, int, int]]] = [[]]

    prev_bytes = b""
    for _ in range(entry_count):
        if off + 3 > len(payload):
            raise ValueError("LEXI entry header truncated")
        plen = payload[off]
        slen = payload[off + 1]
        meta = payload[off + 2]
        off += 3
        flags = 1 if (meta & 0x80) else 0
        if (meta & 0x40) == 0:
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
        if term <= prev_bytes and prev_bytes:
            raise ValueError("LEXI entries not strictly sorted")
        prev_bytes = term
        cp_len = 0
        for b in term:
            if (b & 0xC0) != 0x80:
                cp_len += 1

        state = 0
        for b in term:
            lc = last_child[state]
            if lc >= 0 and node_byte[lc] == b:
                state = lc
            else:
                nxt = len(first_child)
                first_child.append(-1)
                last_child.append(-1)
                next_sib.append(-1)
                node_byte.append(b)
                node_outs.append([])
                if lc >= 0:
                    next_sib[lc] = nxt
                else:
                    first_child[state] = nxt
                last_child[state] = nxt
                state = nxt
        node_outs[state].append((cat_mask, cp_len, flags))

    num_states = len(first_child)

    # Convert LCRS to CSR + build root[256] + depth-1 high-fanout dense tables
    edge_start = [0] * (num_states + 1)
    edge_byte_list: List[int] = []
    edge_next_list: List[int] = []
    for s in range(num_states):
        edge_start[s] = len(edge_byte_list)
        c = first_child[s]
        while c >= 0:
            edge_byte_list.append(node_byte[c])
            edge_next_list.append(c)
            c = next_sib[c]
    edge_start[num_states] = len(edge_byte_list)

    root_next = [0] * 256
    for k in range(edge_start[0], edge_start[1]):
        root_next[edge_byte_list[k]] = edge_next_list[k]

    dense_map = [-1] * num_states
    dense_tables: List[Tuple[int, ...]] = []
    dense_base: List[int] = []
    dense_len: List[int] = []

    # Depth-1 high-fanout dense tables (e.g. UTF-8 CJK lead bytes 0xE4..0xE9 -> 0x80..0xBF)
    for k in range(edge_start[0], edge_start[1]):
        child = edge_next_list[k]
        lo = edge_start[child]
        hi = edge_start[child + 1]
        deg = hi - lo
        if deg >= 16:
            min_b = edge_byte_list[lo]
            max_b = edge_byte_list[hi - 1]
            if min_b >= 0x80 and max_b <= 0xBF:
                tbl = [0] * 64
                for j in range(lo, hi):
                    tbl[edge_byte_list[j] - 0x80] = edge_next_list[j]
                dense_map[child] = len(dense_tables)
                dense_tables.append(tuple(tbl))
                dense_base.append(0x80)
                dense_len.append(64)
            else:
                tbl = [0] * 256
                for j in range(lo, hi):
                    tbl[edge_byte_list[j]] = edge_next_list[j]
                dense_map[child] = len(dense_tables)
                dense_tables.append(tuple(tbl))
                dense_base.append(0)
                dense_len.append(256)

    # BFS failure links + dictionary suffix output merging
    fail = [0] * num_states
    q: deque[int] = deque()
    for k in range(edge_start[0], edge_start[1]):
        v = edge_next_list[k]
        fail[v] = 0
        q.append(v)

    def _find_edge(st: int, b: int) -> int:
        if st == 0:
            return root_next[b]
        lo = edge_start[st]
        hi = edge_start[st + 1]
        l_i, r_i = lo, hi - 1
        while l_i <= r_i:
            mid = (l_i + r_i) >> 1
            mb = edge_byte_list[mid]
            if mb == b:
                return edge_next_list[mid]
            if mb < b:
                l_i = mid + 1
            else:
                r_i = mid - 1
        return 0

    while q:
        u = q.popleft()
        for k in range(edge_start[u], edge_start[u + 1]):
            b = edge_byte_list[k]
            v = edge_next_list[k]
            f = fail[u]
            while f != 0 and _find_edge(f, b) == 0:
                f = fail[f]
            fv = _find_edge(f, b)
            fail[v] = fv
            if node_outs[fv]:
                # Merge suffix outputs deterministically
                existing = set(node_outs[v])
                for item in node_outs[fv]:
                    if item not in existing:
                        node_outs[v].append(item)
                        existing.add(item)
            q.append(v)

    # Flatten outputs
    out_start = [0] * (num_states + 1)
    out_cat_mask: List[int] = []
    out_cp_len: List[int] = []
    out_flags: List[int] = []
    for s in range(num_states):
        out_start[s] = len(out_cat_mask)
        # Sort outputs by (cp_len, flags, cat_mask) for strict determinism
        for cm, cl, fl in sorted(node_outs[s], key=lambda x: (x[1], x[2], x[0])):
            out_cat_mask.append(cm)
            out_cp_len.append(cl)
            out_flags.append(fl)
    out_start[num_states] = len(out_cat_mask)

    return ACAutomaton(
        num_states=num_states,
        root_next=tuple(root_next),
        dense_map=tuple(dense_map),
        dense_tables=tuple(dense_tables),
        dense_base=tuple(dense_base),
        dense_len=tuple(dense_len),
        edge_start=tuple(edge_start),
        edge_byte=tuple(edge_byte_list),
        edge_next=tuple(edge_next_list),
        fail=tuple(fail),
        out_start=tuple(out_start),
        out_cat_mask=tuple(out_cat_mask),
        out_cp_len=tuple(out_cp_len),
        out_flags=tuple(out_flags),
    )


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
        tree_offsets: List[int] = []
        feat_idx: List[int] = []
        threshold: List[int] = []
        right_or_leaf: List[int] = []
        for _ in range(tree_count):
            if off + 1 > len(payload):
                raise ValueError("TREE nodeCount truncated")
            node_count = payload[off]
            off += 1
            if node_count == 0 or off + node_count * 3 > len(payload):
                raise ValueError("TREE nodes truncated")
            base_idx = len(feat_idx)
            tree_offsets.append(base_idx)
            for local_i in range(node_count):
                fi = payload[off]
                if fi == 0xFF:
                    (leaf_val,) = struct.unpack_from("<h", payload, off + 1)
                    feat_idx.append(0xFF)
                    threshold.append(0)
                    right_or_leaf.append(leaf_val)
                else:
                    thr = payload[off + 1]
                    right_off = payload[off + 2]
                    if fi >= feature_count:
                        raise ValueError(f"TREE featIdx {fi} >= {feature_count}")
                    if local_i + 1 >= node_count or right_off <= local_i or right_off >= node_count:
                        raise ValueError("TREE invalid child offset")
                    feat_idx.append(fi)
                    threshold.append(thr)
                    right_or_leaf.append(right_off)
                off += 3
        if head_id == 0:
            code_head = TreeHead(
                head_id=head_id,
                tree_count=tree_count,
                base_logit_q10=base_logit,
                max_abs_sum=max_abs,
                tree_offsets=tuple(tree_offsets),
                feat_idx=tuple(feat_idx),
                threshold=tuple(threshold),
                right_or_leaf=tuple(right_or_leaf),
            )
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
    if len(feat_payload) < 8:
        raise ValueError("FEAT truncated")
    feat_count, same_w, cross_w, _ = struct.unpack_from("<HHHH", feat_payload, 0)
    if feat_count != FEATURE_COUNT:
        raise ValueError(f"Unexpected featureCount {feat_count}")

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
