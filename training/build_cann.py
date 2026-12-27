#!/usr/bin/env python3
"""Build the frozen Unicode 15.1 CANN binary section for model.otpx (pure Python 3.9+ stdlib)."""

from __future__ import annotations

import json, sys, unicodedata
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
CANN_TABLES_PATH = ROOT / "data" / "cann_tables.json"
sys.path.insert(0, str(ROOT / "runtimes" / "python"))

from otpxtract.model import (
    CC_ASCII_LETTER, CC_CLAUSE_HARD, CC_CLOSE_BRACKET, CC_COLON, CC_CURRENCY,
    CC_DIGIT, CC_LETTER_CONT, CC_NEWLINE, CC_OPEN_BRACKET, CC_OTHER, CC_OTHER_LETTER, CC_SPACE,
)

# Frozen Unicode 15.1 Nd decimal digit block starts (all 68 blocks, 10 contiguous digits each).
UNICODE_15_1_ND_BLOCKS: Tuple[int, ...] = (
    0x0030, 0xFF10, 0x0660, 0x06F0, 0x07C0, 0x0966, 0x09E6, 0x0A66, 0x0AE6, 0x0B66, 0x0BE6, 0x0C66,
    0x0CE6, 0x0D66, 0x0DE6, 0x0E50, 0x0ED0, 0x0F20, 0x1040, 0x1090, 0x17E0, 0x1810, 0x1946, 0x19D0,
    0x1A80, 0x1A90, 0x1B50, 0x1BB0, 0x1C40, 0x1C50, 0xA620, 0xA8D0, 0xA900, 0xA9D0, 0xA9F0, 0xAA50,
    0xABF0, 0x104A0, 0x10D30, 0x11066, 0x110F0, 0x11136, 0x111D0, 0x112F0, 0x11450, 0x114D0, 0x11650,
    0x116C0, 0x11730, 0x118E0, 0x11950, 0x11C50, 0x11D50, 0x11DA0, 0x11F50, 0x16A60, 0x16AC0, 0x16B50,
    0x1D7CE, 0x1D7D8, 0x1D7E2, 0x1D7EC, 0x1D7F6, 0x1E140, 0x1E2F0, 0x1E4F0, 0x1E950, 0x1FBF0,
)

# Drop ranges (1 -> 0): invisibles, bidi, combining diacritics, Arabic tashkeel/tatweel, Hebrew niqqud.
DROP_RANGES: Tuple[Tuple[int, int], ...] = (
    (0x00AD, 0x00AD), (0x0300, 0x036F), (0x0591, 0x05BD), (0x05BF, 0x05BF), (0x05C1, 0x05C2),
    (0x05C4, 0x05C5), (0x05C7, 0x05C7), (0x061C, 0x061C), (0x0640, 0x0640), (0x064B, 0x065F),
    (0x0670, 0x0670), (0x06D6, 0x06ED), (0x1AB0, 0x1AFF), (0x1DC0, 0x1DFF), (0x200B, 0x200F),
    (0x202A, 0x202E), (0x2060, 0x2060), (0x2066, 0x2069), (0x20D0, 0x20FF), (0xFEFF, 0xFEFF),
)

_EXPLICIT_FOLDS = {
    0x0130: 105, 0x0131: 105, 0x0110: 100, 0x0111: 100, 0x0141: 108, 0x0142: 108, 0x00D8: 111, 0x00F8: 111,
    0x03C2: 0x03C3, 0x0622: 0x0627, 0x0623: 0x0627, 0x0625: 0x0627, 0x0671: 0x0627, 0x0649: 0x064A,
    0x0629: 0x0647, 0x06A9: 0x0643, 0x06CC: 0x064A, 0x2018: 39, 0x2019: 39, 0x201C: 34, 0x201D: 34,
}


def _compute_single_folds() -> Tuple[List[Tuple[int, int, int, int]], List[Tuple[int, int]]]:
    mapping: Dict[int, int] = {cp: cp + 32 for cp in range(65, 91)}
    mapping[0xFF0C] = 0x3001
    for cp in range(0xFF01, 0xFF5F):
        if cp != 0xFF0C and not (0xFF10 <= cp <= 0xFF19):
            a = cp - 0xFEE0
            mapping[cp] = a + 32 if 65 <= a <= 90 else a
    for cp in (0x2010, 0x2011, 0x2012, 0x2013, 0x2014, 0x2015, 0x2212):
        mapping[cp] = 0x2D
    for lo, hi in ((0x00C0, 0x017F), (0x0370, 0x03FF), (0x0400, 0x04FF), (0x1EA0, 0x1EFF)):
        for cp in range(lo, hi + 1):
            ch = chr(cp)
            low = ch.lower()
            if len(low) != 1:
                low = ch
            base = [c for c in unicodedata.normalize("NFD", low) if not (0x0300 <= ord(c) <= 0x036F)]
            if len(base) == 1 and ord(base[0]) != cp:
                mapping[cp] = ord(base[0])
    mapping.update(_EXPLICIT_FOLDS)

    runs: List[Tuple[int, int, int, int]] = []
    used: set[int] = set()
    keys = sorted(mapping)
    for stride in (1, 2):
        for s in keys:
            if s in used:
                continue
            delta, cur, cnt = mapping[s] - s, s, 1
            while (cur + stride) in mapping and (cur + stride) not in used and mapping[cur + stride] - (cur + stride) == delta:
                cur += stride; cnt += 1
            if cnt >= 4:
                runs.append((s, cur, stride, delta))
                used.update(range(s, cur + 1, stride))
    runs.sort(key=lambda r: r[0])
    clean_runs: List[Tuple[int, int, int, int]] = []
    last_end = -1
    for r in runs:
        if r[0] > last_end:
            clean_runs.append(r); last_end = r[1]
        else:
            used.difference_update(range(r[0], r[1] + 1, r[2]))
    return clean_runs, [(cp, mapping[cp]) for cp in keys if cp not in used]


def _classify_folded_cp(cp: int) -> Tuple[int, int]:
    if cp in (0x20, 0x09): return (CC_SPACE, 1)
    if cp in (0x0A, 0x0D): return (CC_NEWLINE, 1)
    if 48 <= cp <= 57: return (CC_DIGIT, 1)
    if 97 <= cp <= 122 or 65 <= cp <= 90: return (CC_ASCII_LETTER, 1)
    if cp in (0x3A, 0xFF1A): return (CC_COLON, 1 if cp < 128 else 2)
    if cp in (0x2C, 0x3B, 0x21, 0x3F, 0x3001, 0x3002, 0xFF0C, 0xFF1B, 0xFF01, 0xFF1F, 0x0964, 0x060C, 0x061B, 0x061F):
        return (CC_CLAUSE_HARD, 1 if cp < 0x3000 else 2)
    if cp in (0x28, 0x5B, 0x3010, 0x300C, 0x300E, 0x3014, 0x3016, 0xFF08, 0xFF3B):
        return (CC_OPEN_BRACKET, 1 if cp < 0x3000 else 2)
    if cp in (0x29, 0x5D, 0x3011, 0x300D, 0x300F, 0x3015, 0x3017, 0xFF09, 0xFF3D):
        return (CC_CLOSE_BRACKET, 1 if cp < 0x3000 else 2)
    if cp in (0x24, 0xA3, 0xA5, 0x20AC, 0x20B9, 0x20A9, 0x20BD, 0x0E3F): return (CC_CURRENCY, 1)
    ch = chr(cp); cat = unicodedata.category(ch)
    if cat == "Zs": return (CC_SPACE, 1)
    if cat == "Sc": return (CC_CURRENCY, 1)
    if cat in ("Mn", "Mc"): return (CC_LETTER_CONT, 0)
    w = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return (CC_OTHER_LETTER if cat.startswith("L") else CC_OTHER, w)


def _build_class_ranges() -> List[Tuple[int, int, int, int]]:
    blocks = (
        (0x0000, 0x017F), (0x0370, 0x04FF), (0x0590, 0x06FF), (0x0900, 0x0D7F), (0x0E00, 0x0EFF),
        (0x1EA0, 0x1EFF), (0x2000, 0x20CF), (0x3000, 0x30FF), (0x3400, 0x9FFF), (0xAC00, 0xD7A3), (0xFF00, 0xFF60),
    )
    ranges: List[Tuple[int, int, int, int]] = []
    for lo, hi in blocks:
        cur_s = cur_e = -1; cur_cc, cur_w = CC_OTHER, 1
        for cp in range(lo, hi + 1):
            cc, w = _classify_folded_cp(cp)
            if cc == CC_OTHER and w == 1:
                if cur_s >= 0: ranges.append((cur_s, cur_e, cur_cc, cur_w)); cur_s = -1
            elif cur_s >= 0 and cc == cur_cc and w == cur_w and cp == cur_e + 1:
                cur_e = cp
            else:
                if cur_s >= 0: ranges.append((cur_s, cur_e, cur_cc, cur_w))
                cur_s = cur_e = cp; cur_cc, cur_w = cc, w
        if cur_s >= 0: ranges.append((cur_s, cur_e, cur_cc, cur_w))
    ranges.append((0x20000, 0x2FA1F, CC_OTHER_LETTER, 2))
    return ranges


def _put_uleb(buf: bytearray, v: int) -> None:
    while True:
        b = v & 0x7F; v >>= 7
        buf.append(b | 0x80 if v else b)
        if not v: break


def _put_sleb(buf: bytearray, v: int) -> None:
    _put_uleb(buf, (v << 1) if v >= 0 else ((-v << 1) - 1))


def compute_cann_tables_from_stdlib() -> Dict[str, object]:
    nd, sid = [], 3
    for z in UNICODE_15_1_ND_BLOCKS:
        if z == 0x0030: nd.append((z, 1))
        elif z == 0xFF10: nd.append((z, 2))
        else: nd.append((z, sid)); sid += 1
    nd.sort(key=lambda x: x[0])
    runs, singles = _compute_single_folds()
    return {
        "unicode_version": unicodedata.unidata_version,
        "class_ranges": [list(r) for r in _build_class_ranges()],
        "drop_ranges": [list(r) for r in sorted(DROP_RANGES)],
        "nd_items": [list(x) for x in nd],
        "fold_runs": [list(r) for r in runs],
        "fold_singles": [list(x) for x in singles],
    }


def build_cann_payload(use_frozen: bool = True) -> bytes:
    t = json.loads(CANN_TABLES_PATH.read_text("utf-8")) if (use_frozen and CANN_TABLES_PATH.exists()) else compute_cann_tables_from_stdlib()
    buf = bytearray()
    for key, mode in (("class_ranges", 0), ("drop_ranges", 1), ("nd_items", 2), ("fold_runs", 3), ("fold_singles", 4)):
        items = t[key]; _put_uleb(buf, len(items)); prev = 0
        for row in items:
            if mode == 0:
                s, e, cc, w = row; _put_uleb(buf, s - prev); _put_uleb(buf, e - s); buf.append((cc << 2) | w); prev = e
            elif mode == 1:
                s, e = row; _put_uleb(buf, s - prev); _put_uleb(buf, e - s); prev = e
            elif mode == 2:
                z, sid = row; _put_uleb(buf, z - prev); buf.append(sid); prev = z
            elif mode == 3:
                s, e, st, d = row; _put_uleb(buf, s - prev); _put_uleb(buf, e - s); buf.append(st); _put_sleb(buf, d); prev = s
            else:
                src, dst = row; _put_uleb(buf, src - prev); _put_sleb(buf, dst - src); prev = src
    return bytes(buf)


if __name__ == "__main__":
    import gzip
    if "--freeze" in sys.argv:
        tbl = compute_cann_tables_from_stdlib()
        CANN_TABLES_PATH.write_text(json.dumps(tbl, separators=(",", ":")), encoding="utf-8")
        print(f"Wrote frozen CANN tables ({tbl['unicode_version']}) to {CANN_TABLES_PATH}")
    p = build_cann_payload()
    print(f"CANN payload: {len(p)} bytes raw, {len(gzip.compress(p))} bytes gzip")
