#!/usr/bin/env python3
"""Build the frozen Unicode 15.1 CANN binary section for model.otpx.

Produces stateless 1 -> 0/1 canonicalization tables (zero runtime dependency on
platform Unicode versions). Pure Python 3.9+ stdlib.
"""

from __future__ import annotations

import json
import struct
import unicodedata
from typing import Dict, List, Tuple

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CANN_TABLES_PATH = ROOT / "data" / "cann_tables.json"
sys.path.insert(0, str(ROOT / "runtimes" / "python"))

from otpxtract.model import (
    CC_ASCII_LETTER,
    CC_CLAUSE_HARD,
    CC_CLOSE_BRACKET,
    CC_COLON,
    CC_CURRENCY,
    CC_DIGIT,
    CC_LETTER_CONT,
    CC_NEWLINE,
    CC_OPEN_BRACKET,
    CC_OTHER,
    CC_OTHER_LETTER,
    CC_SPACE,
)

# Frozen Unicode 15.1 Nd decimal digit block starts (all 68 blocks, sorted)
# Every block is guaranteed by Unicode stability policy to be 10 contiguous digits 0..9.
UNICODE_15_1_ND_BLOCKS: Tuple[int, ...] = (
    0x0030,  # ASCII (script 1)
    0xFF10,  # Fullwidth (script 2)
    0x0660,  # Arabic-Indic
    0x06F0,  # Extended Arabic-Indic / Persian
    0x07C0,  # NKo
    0x0966,  # Devanagari
    0x09E6,  # Bengali
    0x0A66,  # Gurmukhi
    0x0AE6,  # Gujarati
    0x0B66,  # Oriya
    0x0BE6,  # Tamil
    0x0C66,  # Telugu
    0x0CE6,  # Kannada
    0x0D66,  # Malayalam
    0x0DE6,  # Sinhala Lith
    0x0E50,  # Thai
    0x0ED0,  # Lao
    0x0F20,  # Tibetan
    0x1040,  # Myanmar
    0x1090,  # Myanmar Shan
    0x17E0,  # Khmer
    0x1810,  # Mongolian
    0x1946,  # Limbu
    0x19D0,  # New Tai Lue
    0x1A80,  # Tai Tham Hora
    0x1A90,  # Tai Tham Tham
    0x1B50,  # Balinese
    0x1BB0,  # Sundanese
    0x1C40,  # Lepcha
    0x1C50,  # Ol Chiki
    0xA620,  # Vai
    0xA8D0,  # Saurashtra
    0xA900,  # Kayah Li
    0xA9D0,  # Javanese
    0xA9F0,  # Myanmar Tai Laing
    0xAA50,  # Cham
    0xABF0,  # Meetei Mayek
    0x104A0, # Osmanya
    0x10D30, # Hanifi Rohingya
    0x11066, # Brahmi
    0x110F0, # Sora Sompeng
    0x11136, # Chakma
    0x111D0, # Sharada
    0x112F0, # Khudawadi
    0x11450, # Newa
    0x114D0, # Tirhuta
    0x11650, # Modi
    0x116C0, # Takri
    0x11730, # Ahom
    0x118E0, # Warang Citi
    0x11950, # Dives Akuru
    0x11C50, # Bhaiksuki
    0x11D50, # Masaram Gondi
    0x11DA0, # Gunjala Gondi
    0x11F50, # Kawi (Unicode 15.0)
    0x16A60, # Mro
    0x16AC0, # Tangsa (Unicode 14.0)
    0x16B50, # Pahawh Hmong
    0x1D7CE, # Mathematical Bold
    0x1D7D8, # Mathematical Double-Struck
    0x1D7E2, # Mathematical Sans-Serif
    0x1D7EC, # Mathematical Sans-Serif Bold
    0x1D7F6, # Mathematical Monospace
    0x1E140, # Nyiakeng Puachue Hmong
    0x1E2F0, # Wancho
    0x1E4F0, # Nag Mundari (Unicode 15.0)
    0x1E950, # Adlam
    0x1FBF0, # Segmented Digits
)

# Drop ranges (1 -> 0): invisible format/bidi, Latin/Greek/Cyrillic combining diacritics,
# Arabic tashkeel/tatweel, Hebrew niqqud (excluding punctuation 05BE, 05C0, 05C3, 05C6).
DROP_RANGES: Tuple[Tuple[int, int], ...] = (
    (0x00AD, 0x00AD),  # SHY
    (0x0300, 0x036F),  # Combining Diacritical Marks
    (0x0591, 0x05BD),  # Hebrew accents + niqqud part 1
    (0x05BF, 0x05BF),  # Hebrew rafe
    (0x05C1, 0x05C2),  # Hebrew shin/sin dot
    (0x05C4, 0x05C5),  # Hebrew upper/lower dot
    (0x05C7, 0x05C7),  # Hebrew qamats qatan
    (0x061C, 0x061C),  # Arabic Letter Mark
    (0x0640, 0x0640),  # Arabic Tatweel
    (0x064B, 0x065F),  # Arabic Tashkeel
    (0x0670, 0x0670),  # Arabic Superscript Alef
    (0x06D6, 0x06ED),  # Arabic Quranic annotations
    (0x1AB0, 0x1AFF),  # Combining Diacritical Marks Extended
    (0x1DC0, 0x1DFF),  # Combining Diacritical Marks Supplement
    (0x200B, 0x200F),  # ZWSP, ZWNJ, ZWJ, LRM, RLM
    (0x202A, 0x202E),  # Bidi embedding/override
    (0x2060, 0x2060),  # Word Joiner
    (0x2066, 0x2069),  # Bidi isolates
    (0x20D0, 0x20FF),  # Combining Diacritical Marks for Symbols
    (0xFEFF, 0xFEFF),  # BOM
)


def _pack_u24(v: int) -> bytes:
    return bytes((v & 0xFF, (v >> 8) & 0xFF, (v >> 16) & 0xFF))


def _is_dropped(cp: int) -> bool:
    for s, e in DROP_RANGES:
        if s <= cp <= e:
            return True
    return False


def _compute_single_folds() -> Tuple[List[Tuple[int, int, int, int]], List[Tuple[int, int]]]:
    """Compute compact strided linear fold runs + individual 1->1 folds."""
    mapping: Dict[int, int] = {}

    # 1. ASCII A-Z -> a-z
    for cp in range(65, 91):
        mapping[cp] = cp + 32

    # 2. Fullwidth ASCII (excluding digits which Nd handles, and fullwidth comma FF0C -> 3001)
    mapping[0xFF0C] = 0x3001  # Fullwidth comma -> ideographic comma (clause break)
    for cp in range(0xFF01, 0xFF5F):
        if cp == 0xFF0C or (0xFF10 <= cp <= 0xFF19):
            continue
        ascii_cp = cp - 0xFEE0
        if 65 <= ascii_cp <= 90:
            ascii_cp += 32
        mapping[cp] = ascii_cp

    # 3. Dashes -> ASCII '-'
    for cp in (0x2010, 0x2011, 0x2012, 0x2013, 0x2014, 0x2015, 0x2212):
        mapping[cp] = 0x2D

    # 4. Precomposed Latin (00C0..017F, 1EA0..1EFF Vietnamese), Greek (0370..03FF), Cyrillic (0400..04FF)
    # Stateless 1->1 lowercase + strip Latin/Greek/Cyrillic combining diacritics
    for rng in ((0x00C0, 0x017F), (0x0370, 0x03FF), (0x0400, 0x04FF), (0x1EA0, 0x1EFF)):
        for cp in range(rng[0], rng[1] + 1):
            ch = chr(cp)
            low = ch.lower()
            if len(low) != 1:
                low = ch
            # Decompose NFD and strip combining marks in 0300..036F
            decomp = unicodedata.normalize("NFD", low)
            base_chars = [c for c in decomp if not (0x0300 <= ord(c) <= 0x036F)]
            if len(base_chars) == 1:
                dst = ord(base_chars[0])
                if dst != cp:
                    mapping[cp] = dst

    # 5. Explicit special 1 -> 1 folds (Turkish, Polish, Vietnamese, Nordic, Greek final sigma, Arabic/Persian)
    explicit = {
        0x0130: ord("i"),  # İ -> i
        0x0131: ord("i"),  # ı -> i
        0x0110: ord("d"),  # Đ -> d
        0x0111: ord("d"),  # đ -> d
        0x0141: ord("l"),  # Ł -> l
        0x0142: ord("l"),  # ł -> l
        0x00D8: ord("o"),  # Ø -> o
        0x00F8: ord("o"),  # ø -> o
        0x03C2: 0x03C3,    # Greek final sigma ς -> σ
        0x0622: 0x0627,    # آ -> ا
        0x0623: 0x0627,    # أ -> ا
        0x0625: 0x0627,    # إ -> ا
        0x0671: 0x0627,    # ٱ -> ا
        0x0649: 0x064A,    # ى -> ي
        0x0629: 0x0647,    # ة -> ه
        0x06A9: 0x0643,    # Persian ک -> ك
        0x06CC: 0x064A,    # Persian ی -> ي
        0x2018: ord("'"),  # ‘ -> '
        0x2019: ord("'"),  # ’ -> '
        0x201C: ord('"'),  # “ -> "
        0x201D: ord('"'),  # ” -> "
    }
    mapping.update(explicit)

    # Extract compact linear runs (stride 1 or 2, len >= 4) to shrink CANN size
    runs: List[Tuple[int, int, int, int]] = []
    used: set[int] = set()
    sorted_keys = sorted(mapping.keys())

    # Greedy linear run extraction (stride 1 first, then stride 2)
    for stride in (1, 2):
        i = 0
        while i < len(sorted_keys):
            s = sorted_keys[i]
            if s in used:
                i += 1
                continue
            delta = mapping[s] - s
            # Extend run with constant delta and stride
            cur = s
            count = 1
            while (cur + stride) in mapping and (cur + stride) not in used and (mapping[cur + stride] - (cur + stride)) == delta:
                # For stride=2, ensure odd elements inside aren't overwritten differently
                cur += stride
                count += 1
            if count >= 4:
                runs.append((s, cur, stride, delta))
                for cp in range(s, cur + 1, stride):
                    used.add(cp)
            i += 1

    runs.sort(key=lambda r: r[0])
    # Verify non-overlapping runs; any overlapping run falls back to singles
    clean_runs: List[Tuple[int, int, int, int]] = []
    last_end = -1
    for r in runs:
        if r[0] > last_end:
            clean_runs.append(r)
            last_end = r[1]
        else:
            for cp in range(r[0], r[1] + 1, r[2]):
                used.discard(cp)

    singles = [(cp, mapping[cp]) for cp in sorted_keys if cp not in used]
    return clean_runs, singles


def _classify_folded_cp(cp: int) -> Tuple[int, int]:
    """Return (charClass, width) for a canonicalized (already folded) codepoint."""
    if cp == 0x20 or cp == 0x09:
        return (CC_SPACE, 1)
    if cp == 0x0A or cp == 0x0D:
        return (CC_NEWLINE, 1)
    if 48 <= cp <= 57:
        return (CC_DIGIT, 1)
    if 97 <= cp <= 122 or 65 <= cp <= 90:
        return (CC_ASCII_LETTER, 1)
    if cp in (0x3A, 0xFF1A):
        return (CC_COLON, 1 if cp < 128 else 2)
    if cp in (0x2C, 0x3B, 0x21, 0x3F, 0x3001, 0x3002, 0xFF0C, 0xFF1B, 0xFF01, 0xFF1F, 0x0964, 0x060C, 0x061B, 0x061F):
        return (CC_CLAUSE_HARD, 1 if cp < 0x3000 else 2)
    if cp in (0x28, 0x5B, 0x3010, 0x300C, 0x300E, 0x3014, 0x3016, 0xFF08, 0xFF3B):
        return (CC_OPEN_BRACKET, 1 if cp < 0x3000 else 2)
    if cp in (0x29, 0x5D, 0x3011, 0x300D, 0x300F, 0x3015, 0x3017, 0xFF09, 0xFF3D):
        return (CC_CLOSE_BRACKET, 1 if cp < 0x3000 else 2)
    if cp in (0x24, 0xA3, 0xA5, 0x20AC, 0x20B9, 0x20A9, 0x20BD, 0x0E3F):  # $ £ ¥ € ₹ ₩ ₽ ฿
        return (CC_CURRENCY, 1)

    ch = chr(cp)
    cat = unicodedata.category(ch)
    if cat == "Zs":
        return (CC_SPACE, 1)
    if cat == "Sc":
        return (CC_CURRENCY, 1)
    if cat in ("Mn", "Mc"):
        # Preserved semantic combining marks (Thai, Devanagari, Bengali, Tamil, etc.)
        return (CC_LETTER_CONT, 0)
    if cat.startswith("L"):
        # Width 2 for CJK Han/Kana/Hangul, width 1 for alphabetic/abjad/abugida scripts
        eaw = unicodedata.east_asian_width(ch)
        w = 2 if eaw in ("W", "F") else 1
        return (CC_OTHER_LETTER, w)
    eaw = unicodedata.east_asian_width(ch)
    w = 2 if eaw in ("W", "F") else 1
    return (CC_OTHER, w)


def _build_class_ranges() -> List[Tuple[int, int, int, int]]:
    """Compact sorted ranges covering living scripts, punctuation, currency, and CJK widths."""
    # Restrict exact classification scan to active Unicode blocks to keep CANN compact (< 4 KB raw)
    active_blocks = (
        (0x0000, 0x017F),  # ASCII + Latin-1 + Latin Extended-A
        (0x0370, 0x04FF),  # Greek + Cyrillic
        (0x0590, 0x06FF),  # Hebrew + Arabic
        (0x0900, 0x0D7F),  # Indic (Devanagari, Bengali, Gurmukhi, Gujarati, Oriya, Tamil, Telugu, Kannada, Malayalam)
        (0x0E00, 0x0EFF),  # Thai + Lao
        (0x1EA0, 0x1EFF),  # Vietnamese Latin Extended Additional
        (0x2000, 0x20CF),  # General Punctuation + Currency Symbols
        (0x3000, 0x30FF),  # CJK Punctuation + Hiragana + Katakana
        (0x3400, 0x9FFF),  # CJK Unified Ideographs + Ext A
        (0xAC00, 0xD7A3),  # Hangul Syllables
        (0xFF00, 0xFF60),  # Fullwidth ASCII/Punctuation
    )
    ranges: List[Tuple[int, int, int, int]] = []
    for b_start, b_end in active_blocks:
        cur_s = -1
        cur_e = -1
        cur_cc = CC_OTHER
        cur_w = 1
        for cp in range(b_start, b_end + 1):
            cc, w = _classify_folded_cp(cp)
            if cc == CC_OTHER and w == 1:
                if cur_s >= 0:
                    ranges.append((cur_s, cur_e, cur_cc, cur_w))
                    cur_s = -1
                continue
            if cur_s >= 0 and cc == cur_cc and w == cur_w and cp == cur_e + 1:
                cur_e = cp
            else:
                if cur_s >= 0:
                    ranges.append((cur_s, cur_e, cur_cc, cur_w))
                cur_s = cp
                cur_e = cp
                cur_cc = cc
                cur_w = w
        if cur_s >= 0:
            ranges.append((cur_s, cur_e, cur_cc, cur_w))

    ranges.append((0x20000, 0x2FA1F, CC_OTHER_LETTER, 2))
    return ranges


def _put_uleb(buf: bytearray, v: int) -> None:
    assert v >= 0
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            buf.append(b | 0x80)
        else:
            buf.append(b)
            break


def _put_sleb(buf: bytearray, v: int) -> None:
    u = (v << 1) if v >= 0 else ((-v << 1) - 1)
    _put_uleb(buf, u)


def compute_cann_tables_from_stdlib() -> Dict[str, object]:
    class_ranges = _build_class_ranges()
    drop_ranges = sorted(DROP_RANGES, key=lambda r: r[0])

    # Sort Nd blocks by zero_cp while assigning script IDs (ASCII=1, Fullwidth=2, others=3..68)
    nd_items: List[Tuple[int, int]] = []
    next_sid = 3
    for z in UNICODE_15_1_ND_BLOCKS:
        if z == 0x0030:
            nd_items.append((z, 1))
        elif z == 0xFF10:
            nd_items.append((z, 2))
        else:
            nd_items.append((z, next_sid))
            next_sid += 1
    nd_items.sort(key=lambda x: x[0])

    fold_runs, fold_singles = _compute_single_folds()
    return {
        "unicode_version": unicodedata.unidata_version,
        "class_ranges": [list(r) for r in class_ranges],
        "drop_ranges": [list(r) for r in drop_ranges],
        "nd_items": [list(x) for x in nd_items],
        "fold_runs": [list(r) for r in fold_runs],
        "fold_singles": [list(x) for x in fold_singles],
    }


def build_cann_payload(use_frozen: bool = True) -> bytes:
    if use_frozen and CANN_TABLES_PATH.exists():
        tables = json.loads(CANN_TABLES_PATH.read_text(encoding="utf-8"))
        class_ranges = [tuple(r) for r in tables["class_ranges"]]
        drop_ranges = [tuple(r) for r in tables["drop_ranges"]]
        nd_items = [tuple(x) for x in tables["nd_items"]]
        fold_runs = [tuple(r) for r in tables["fold_runs"]]
        fold_singles = [tuple(x) for x in tables["fold_singles"]]
    else:
        tables = compute_cann_tables_from_stdlib()
        class_ranges = [tuple(r) for r in tables["class_ranges"]]
        drop_ranges = [tuple(r) for r in tables["drop_ranges"]]
        nd_items = [tuple(x) for x in tables["nd_items"]]
        fold_runs = [tuple(r) for r in tables["fold_runs"]]
        fold_singles = [tuple(x) for x in tables["fold_singles"]]

    buf = bytearray()
    _put_uleb(buf, len(class_ranges))
    prev = 0
    for s, e, cc, w in class_ranges:
        _put_uleb(buf, s - prev)
        _put_uleb(buf, e - s)
        buf.append((cc << 2) | w)
        prev = e

    _put_uleb(buf, len(drop_ranges))
    prev = 0
    for s, e in drop_ranges:
        _put_uleb(buf, s - prev)
        _put_uleb(buf, e - s)
        prev = e

    _put_uleb(buf, len(nd_items))
    prev = 0
    for z, sid in nd_items:
        _put_uleb(buf, z - prev)
        buf.append(sid)
        prev = z

    _put_uleb(buf, len(fold_runs))
    prev = 0
    for s, e, stride, delta in fold_runs:
        _put_uleb(buf, s - prev)
        _put_uleb(buf, e - s)
        buf.append(stride)
        _put_sleb(buf, delta)
        prev = s

    _put_uleb(buf, len(fold_singles))
    prev = 0
    for src, dst in fold_singles:
        _put_uleb(buf, src - prev)
        _put_sleb(buf, dst - src)
        prev = src

    return bytes(buf)


if __name__ == "__main__":
    import gzip
    if "--freeze" in sys.argv:
        tables = compute_cann_tables_from_stdlib()
        CANN_TABLES_PATH.write_text(json.dumps(tables, separators=(",", ":")), encoding="utf-8")
        print(f"Wrote frozen CANN tables ({tables['unicode_version']}) to {CANN_TABLES_PATH}")
    p = build_cann_payload()
    print(f"CANN payload: {len(p)} bytes raw, {len(gzip.compress(p))} bytes gzip")
