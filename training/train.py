#!/usr/bin/env python3
"""Deterministic pure-stdlib OtpXtract trainer, threshold calibrator, .otpx packer, and 4-runtime emitter.

Imports `runtimes/python/otpxtract` directly so training and all 4 runtimes share
bit-identical CANN, LEXI, candidate scanning, and 48-dim u8 feature extraction.
"""

from __future__ import annotations

import base64
from collections import defaultdict
from dataclasses import dataclass
import gzip
import hashlib
import json
import math
import random
import struct
import sys
import time
import zlib
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "runtimes" / "python"))
sys.path.insert(0, str(ROOT / "training"))

from build_cann import build_cann_payload
from otpxtract.canon import canonicalize, stream_html_to_text
from otpxtract.features import MONOTONIC_CONSTRAINTS, compute_vetoes_and_features
from otpxtract.model import (
    CATEGORY_COUNT,
    CATEGORY_NAMES,
    FEATURE_COUNT,
    FEATURE_SET_V1,
    FLAG_DEFAULT_ALPHANUMERIC,
    FORMAT_MAJOR,
    MAGIC,
    CannTables,
    _build_ac_from_lexi,
    _parse_cann,
    load_model,
)
from otpxtract.scanner import scan_candidates, scan_lexicon, scan_webotp

CATEGORY_TO_ID = {name: i for i, name in enumerate(CATEGORY_NAMES)}

SAME_CLAUSE_MAX_WIDTH = 80
CROSS_CLAUSE_MAX_WIDTH = 160


def compile_lexi_payload(lexicon_path: Path, cann: CannTables) -> Tuple[bytes, int, int]:
    """Canonicalize, deduplicate, merge catMask, sort globally by UTF-8 bytes, and prefix-compress."""
    raw_lex = json.loads(lexicon_path.read_text(encoding="utf-8"))
    merged: Dict[bytes, Tuple[int, int, int]] = {}  # utf8 -> (cat_mask, cp_len, flags)

    raw_count = 0
    for cat_name in CATEGORY_NAMES:
        cat_id = CATEGORY_TO_ID[cat_name]
        bit = 1 << cat_id
        for entry in raw_lex.get(cat_name, []):
            pat = str(entry["pattern"])
            wb = 1 if bool(entry.get("wordBoundary", False)) else 0
            raw_count += 1
            doc = canonicalize(pat, cann)
            if not doc.cps:
                continue
            canon_str = "".join(chr(c) for c in doc.cps)
            # Verify idempotence Canon(term) == term
            doc2 = canonicalize(canon_str, cann)
            assert doc2.cps == doc.cps, f"Non-idempotent canon for {pat!r} -> {canon_str!r}"
            term_bytes = canon_str.encode("utf-8")
            if len(term_bytes) > 255:
                raise ValueError(f"Lexicon term exceeds 255 UTF-8 bytes: {pat!r}")
            prev = merged.get(term_bytes)
            if prev is None:
                merged[term_bytes] = (bit, len(doc.cps), wb)
            else:
                # If any category requires wordBoundary on an ASCII short word, keep stricter wb
                # unless an unambiguous CJK/non-ASCII entry explicitly disables it
                p_mask, p_cplen, p_wb = prev
                merged[term_bytes] = (p_mask | bit, p_cplen, p_wb | wb)

    # Lint: check dangerous 1-char ASCII evidence words
    for tb, (cm, cl, fl) in list(merged.items()):
        if len(tb) == 1 and tb[0] < 128 and (cm & ((1 << 0) | (1 << 1) | (1 << 3))):
            # Never allow 1-char ASCII letter in strongLabel/shortLabel/authPurpose
            merged[tb] = (cm & ~((1 << 0) | (1 << 1) | (1 << 3)), cl, fl)
            if merged[tb][0] == 0:
                del merged[tb]

    sorted_terms = sorted(merged.keys())
    buf = bytearray()
    buf += struct.pack("<HI", CATEGORY_COUNT, len(sorted_terms))
    prev_b = b""
    for term in sorted_terms:
        cm, cp_len, fl = merged[term]
        plen = 0
        lim = min(len(prev_b), len(term), 255)
        while plen < lim and prev_b[plen] == term[plen]:
            plen += 1
        suffix = term[plen:]
        wb_bit = 0x80 if (fl & 1) else 0
        buf.append(plen)
        buf.append(len(suffix))
        if cm != 0 and (cm & (cm - 1)) == 0:
            cid = cm.bit_length() - 1
            assert cid < 64
            buf.append(wb_bit | cid)
        else:
            assert cm < (1 << 24), f"catMask exceeds 24 bits: {cm}"
            buf.append(wb_bit | 0x40)
            buf += struct.pack("<I", cm)[:3]
        buf += suffix
        prev_b = term
    return bytes(buf), raw_count, len(sorted_terms)


# ---- Synthetic Dataset Instantiation ----

_ARABIC_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
_THAI_DIGITS = str.maketrans("0123456789", "๐๑๒๓๔๕๖๗๘๙")
_FULLWIDTH_DIGITS = str.maketrans("0123456789", "０１２３４５６７８９")
_ALPHA_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _rand_digits(rng: random.Random, length: int) -> str:
    return "".join(str(rng.randint(0, 9)) for _ in range(length))


def _rand_alpha(rng: random.Random, length: int, hyphen: bool = False) -> str:
    while True:
        s = "".join(rng.choice(_ALPHA_CHARS) for _ in range(length))
        # Ensure high transition count (>=2) and both letters & digits
        n_d = sum(1 for c in s if "0" <= c <= "9")
        n_l = length - n_d
        trans = sum(1 for a, b in zip(s, s[1:]) if ("0" <= a <= "9") != ("0" <= b <= "9"))
        if n_d >= 2 and n_l >= 2 and trans >= 2:
            if hyphen and length in (6, 8):
                mid = length // 2
                return s[:mid] + "-" + s[mid:]
            return s


def _instantiate_template(tmpl: str, rng: random.Random, variant: int = 0) -> Tuple[str, Optional[str], bool]:
    """Return (text, expected_code, is_html)."""
    is_html = "<html" in tmpl or "<body" in tmpl
    expected: Optional[str] = None
    vals: Dict[str, str] = {}

    if "{code}" in tmpl:
        c = _rand_digits(rng, 6)
        expected = c
        if variant == 1:
            vals["code"] = c[:3] + "-" + c[3:]
        elif variant == 2:
            vals["code"] = c[:3] + " " + c[3:]
        elif variant == 3:
            vals["code"] = c.translate(_FULLWIDTH_DIGITS)
        elif variant == 4:
            vals["code"] = c[:2] + " " + c[2:4] + " " + c[4:]
        elif variant == 5 and any(ord(ch) > 0x0590 for ch in tmpl):
            vals["code"] = c.translate(_THAI_DIGITS if any(0x0E00 <= ord(ch) <= 0x0E7F for ch in tmpl) else _ARABIC_DIGITS)
        else:
            vals["code"] = c
    if "{code4}" in tmpl:
        c = _rand_digits(rng, 4)
        expected = c
        vals["code4"] = c
    if "{code8}" in tmpl:
        c = _rand_digits(rng, 8)
        expected = c
        vals["code8"] = (c[:4] + "-" + c[4:]) if variant == 1 else c
    if "{alpha6}" in tmpl:
        a = _rand_alpha(rng, 6, hyphen=False)
        expected = a
        vals["alpha6"] = a
    if "{alpha8}" in tmpl:
        a = _rand_alpha(rng, 8, hyphen=(variant == 1))
        expected = a.replace("-", "")
        vals["alpha8"] = a
    if "{alpha_hyphen}" in tmpl:
        a = _rand_alpha(rng, 6, hyphen=True)
        expected = a.replace("-", "")
        vals["alpha_hyphen"] = a

    vals["id"] = _rand_digits(rng, 6)
    vals["id2"] = _rand_digits(rng, 6)
    vals["parcel"] = _rand_digits(rng, 6)
    vals["amount"] = _rand_digits(rng, 4)
    vals["decimal"] = f"{rng.randint(10, 999)}.{rng.randint(0, 99):02d}"
    vals["phone"] = f"95{rng.randint(100, 999)}"
    vals["year"] = str(rng.randint(2024, 2028))
    vals["first"] = _rand_digits(rng, 6)
    vals["second"] = _rand_digits(rng, 6)
    vals["third"] = _rand_digits(rng, 6)
    vals["flight"] = f"{rng.choice(['CA','MU','AA','LH'])}{rng.randint(100,9999)}"
    vals["ord_alpha"] = f"{rng.choice(['ORD','SKU','TKT','REF'])}{rng.randint(1000,9999)}"
    vals["promo_alpha"] = f"{rng.choice(['SAVE','VIP','DEAL'])}{rng.randint(10,99)}"
    vals["postcode"] = f"SW1A {rng.randint(1,9)}AA"
    vals["ver_alpha"] = f"v202{rng.randint(4,8)}"
    vals["model_alpha"] = rng.choice(["M4Max", "RTX5090", "A18Pro", "iOS26"])

    # Avoid accidental collision between expected code and distractors
    if expected and vals["id"] == expected:
        vals["id"] = _rand_digits(rng, 6)
    if vals["first"] == vals["second"]:
        vals["second"] = _rand_digits(rng, 6)

    msg = tmpl
    for k, v in vals.items():
        msg = msg.replace("{" + k + "}", v)
    # Conflict templates (`{first}` & `{second}`) have expected = None
    if "{first}" in tmpl and "{second}" in tmpl:
        expected = None
    if "{alpha6}" in tmpl and "{alpha8}" in tmpl:
        expected = None
    return msg, expected, is_html


@dataclass
class SampleRow:
    features: List[int]
    label: int  # 1 = true OTP, 0 = non-OTP
    weight: float
    is_alpha: bool
    msg_id: int
    code: str
    vetoes: int


def _is_conflict_template(tmpl: str) -> bool:
    return ("{first}" in tmpl and "{second}" in tmpl) or ("{alpha6}" in tmpl and "{alpha8}" in tmpl)


def build_dataset(
    splits: List[str],
    templates_data: dict,
    ml_data: dict,
    cann: CannTables,
    automaton,
    rng: random.Random,
    variants_per_template: int = 3,
    neg_weight: float = 2.0,
    skip_conflict_candidates: bool = True,
) -> Tuple[List[SampleRow], List[Tuple[str, Optional[str], bool]]]:
    """Instantiate templates and extract exact runtime features."""
    raw_messages: List[Tuple[str, Optional[str], bool]] = []
    is_conflict_flags: List[bool] = []
    for sp in splits:
        if sp in templates_data:
            for group_tmpls in templates_data[sp].values():
                for tmpl in group_tmpls:
                    n_var = variants_per_template if any(k in tmpl for k in ("{code}", "{code8}", "{alpha")) else max(2, variants_per_template - 1)
                    is_conf = _is_conflict_template(tmpl)
                    for v in range(n_var):
                        raw_messages.append(_instantiate_template(tmpl, rng, variant=v))
                        is_conflict_flags.append(is_conf)
        elif sp in ml_data:
            for tmpl in ml_data[sp]:
                n_var = variants_per_template + 1
                is_conf = _is_conflict_template(tmpl)
                for v in range(n_var):
                    raw_messages.append(_instantiate_template(tmpl, rng, variant=v))
                    is_conflict_flags.append(is_conf)

    rows: List[SampleRow] = []
    for msg_id, ((msg, expected, is_html), is_conf) in enumerate(zip(raw_messages, is_conflict_flags)):
        if skip_conflict_candidates and is_conf:
            # Dual-OTP conflicts are resolved by Decide's conflictLogit/isAlternative,
            # NOT by training per-candidate scorer to penalize legitimate OTP syntax!
            continue
        if is_html:
            content = stream_html_to_text(msg)
            assert content is not None  # Training uses the complete template.
            doc = canonicalize(content[0], cann, content[1])
        else:
            doc = canonicalize(msg, cann)
        hits = scan_lexicon(doc, automaton)
        cands = scan_candidates(doc, hits, allow_alphanumeric=True)
        web = scan_webotp(doc, cands)
        if not cands:
            continue
        vetoes, feats_list = compute_vetoes_and_features(
            doc, cands, hits, web, SAME_CLAUSE_MAX_WIDTH, CROSS_CLAUSE_MAX_WIDTH
        )
        for cand, v, f in zip(cands, vetoes, feats_list):
            if v != 0:
                continue  # Hard-vetoed candidates are never scored by GBDT
            # Model v1 trained on two-group codes only when a third number
            # did not follow with the same separator. Keep that sampling rule
            # independent of the runtime's new handling of trailing durations.
            if cand.is_grouped and len(cand.code) in (6, 8) and not cand.is_alphanumeric:
                end = cand.end_cp
                middle = cand.start_cp + len(cand.code) // 2
                if (end - cand.start_cp == len(cand.code) + 1 and end + 1 < len(doc.cps)
                        and doc.cps[end] == doc.cps[middle] and doc.digit_scripts[end + 1]):
                    continue
            is_pos = 1 if (expected is not None and cand.code == expected) else 0
            w = 1.0 if is_pos else neg_weight
            if not is_pos and cand.is_alphanumeric:
                w *= 1.5  # Extra safety weight on alphanumeric negatives
            rows.append(
                SampleRow(
                    features=f,
                    label=is_pos,
                    weight=w,
                    is_alpha=cand.is_alphanumeric,
                    msg_id=msg_id,
                    code=cand.code,
                    vetoes=v,
                )
            )
    return rows, raw_messages


# ---- Pure-Stdlib Monotonic-Constrained GBDT ----

@dataclass
class TreeNode:
    is_leaf: bool
    feat_idx: int = 0xFF
    threshold: int = 0
    leaf_val: float = 0.0
    left: Optional["TreeNode"] = None
    right: Optional["TreeNode"] = None


def _sigmoid(x: float) -> float:
    if x >= 20.0:
        return 1.0
    if x <= -20.0:
        return 0.0
    return 1.0 / (1.0 + math.exp(-x))


def _fit_tree(
    groups: Dict[int, List[Tuple[int, set[int]]]],
    indices: List[int],
    grads: List[float],
    hess: List[float],
    depth: int,
    max_depth: int,
    reg_lambda: float,
    min_child_hess: float,
    lo_bound: float,
    hi_bound: float,
    learning_rate: float,
) -> TreeNode:
    sum_g = sum(grads[i] for i in indices)
    sum_h = sum(hess[i] for i in indices)
    raw_leaf = -sum_g / (sum_h + reg_lambda)
    leaf_val = learning_rate * max(lo_bound, min(hi_bound, raw_leaf))

    if depth >= max_depth or len(indices) < 4 or sum_h < 2.0 * min_child_hess:
        return TreeNode(is_leaf=True, leaf_val=leaf_val)

    parent_score = (sum_g * sum_g) / (sum_h + reg_lambda)
    best_gain = 1e-6
    best_feat = -1
    best_thr = 0
    best_l_val = 0.0
    best_r_val = 0.0

    active = set(indices)
    for fi, buckets in groups.items():
        mono = MONOTONIC_CONSTRAINTS[fi]
        lg = lh = 0.0
        left_size = 0
        for val, members in buckets:
            selected = active.intersection(members)
            if not selected:
                continue
            left_size += len(selected)
            if left_size == len(indices):
                break
            # Sum in the original training order for deterministic floating-point splits.
            bucket_g = bucket_h = 0.0
            for i in sorted(selected):
                bucket_g += grads[i]
                bucket_h += hess[i]
            lg += bucket_g
            lh += bucket_h
            rg = sum_g - lg
            rh = sum_h - lh
            if lh < min_child_hess or rh < min_child_hess:
                continue
            lv = max(lo_bound, min(hi_bound, -lg / (lh + reg_lambda)))
            rv = max(lo_bound, min(hi_bound, -rg / (rh + reg_lambda)))
            # Enforce monotonic constraint!
            if mono == +1 and lv > rv:
                continue
            if mono == -1 and lv < rv:
                continue
            gain = 0.5 * (
                (lg * lg) / (lh + reg_lambda)
                + (rg * rg) / (rh + reg_lambda)
                - parent_score
            )
            if gain > best_gain:
                best_gain = gain
                best_feat = fi
                best_thr = val
                best_l_val = lv
                best_r_val = rv

    if best_feat < 0:
        return TreeNode(is_leaf=True, leaf_val=leaf_val)

    left_members = set()
    for value, members in groups[best_feat]:
        if value > best_thr:
            break
        left_members.update(members)
    left_idx = [i for i in indices if i in left_members]
    right_idx = [i for i in indices if i not in left_members]

    mono = MONOTONIC_CONSTRAINTS[best_feat]
    mid_val = 0.5 * (best_l_val + best_r_val)
    if mono == +1:
        l_lo, l_hi = lo_bound, min(hi_bound, mid_val)
        r_lo, r_hi = max(lo_bound, mid_val), hi_bound
    elif mono == -1:
        l_lo, l_hi = max(lo_bound, mid_val), hi_bound
        r_lo, r_hi = lo_bound, min(hi_bound, mid_val)
    else:
        l_lo, l_hi = lo_bound, hi_bound
        r_lo, r_hi = lo_bound, hi_bound

    args = (grads, hess, depth + 1, max_depth, reg_lambda, min_child_hess)
    left_node = _fit_tree(groups, left_idx, *args, l_lo, l_hi, learning_rate)
    right_node = _fit_tree(groups, right_idx, *args, r_lo, r_hi, learning_rate)
    return TreeNode(is_leaf=False, feat_idx=best_feat, threshold=best_thr, left=left_node, right=right_node)


def _eval_tree(node: TreeNode, feats: List[int]) -> float:
    cur = node
    while not cur.is_leaf:
        cur = cur.left if feats[cur.feat_idx] <= cur.threshold else cur.right  # type: ignore
    return cur.leaf_val


def train_gbdt(
    rows: List[SampleRow],
    num_trees: int = 72,
    max_depth: int = 5,
    lr: float = 0.12,
    reg_lambda: float = 2.0,
    min_child_hess: float = 1.5,
) -> Tuple[float, List[TreeNode]]:
    pos_w = sum(r.weight for r in rows if r.label == 1)
    neg_w = sum(r.weight for r in rows if r.label == 0)
    base_score = math.log(max(pos_w, 1e-6) / max(neg_w, 1e-6))

    preds = [base_score] * len(rows)
    trees: List[TreeNode] = []
    all_idx = list(range(len(rows)))
    # Feature values and their ordering are fixed across all boosting rounds.
    groups = {}
    for fi in range(FEATURE_COUNT):
        buckets: Dict[int, set[int]] = defaultdict(set)
        for i, row in enumerate(rows):
            buckets[row.features[fi]].add(i)
        if len(buckets) > 1:
            groups[fi] = sorted(buckets.items())

    for _ in range(num_trees):
        grads = [0.0] * len(rows)
        hess = [0.0] * len(rows)
        for i, r in enumerate(rows):
            p = _sigmoid(preds[i])
            grads[i] = (p - r.label) * r.weight
            hess[i] = max(p * (1.0 - p), 1e-4) * r.weight

        tree = _fit_tree(
            groups, all_idx, grads, hess, 0, max_depth, reg_lambda, min_child_hess, -10.0, 10.0, lr
        )
        trees.append(tree)
        for i, r in enumerate(rows):
            preds[i] += _eval_tree(tree, r.features)

    return base_score, trees


def pack_tree_payload(base_score: float, trees: List[TreeNode]) -> Tuple[bytes, int, int]:
    """Serialize quantized Q10 integer GBDT forest into TREE binary section."""
    base_q10 = int(round(base_score * 1024.0))
    total_nodes = 0
    max_abs_sum = abs(base_q10)
    tree_blobs: List[bytes] = []

    for tree in trees:
        nodes: List[Tuple[int, int, int]] = []  # (feat_idx, thr, right_or_leaf)
        tree_max_abs = 0

        def _emit(nd: TreeNode) -> int:
            nonlocal tree_max_abs
            my_idx = len(nodes)
            if nd.is_leaf:
                q = int(round(nd.leaf_val * 1024.0))
                q = max(-32767, min(32767, q))
                if abs(q) > tree_max_abs:
                    tree_max_abs = abs(q)
                nodes.append((0xFF, 0, q))
                return my_idx
            nodes.append((nd.feat_idx, nd.threshold, 0))
            _emit(nd.left)  # type: ignore  # always placed at my_idx + 1
            r_idx = _emit(nd.right)  # type: ignore
            nodes[my_idx] = (nd.feat_idx, nd.threshold, r_idx)
            return my_idx

        _emit(tree)
        assert len(nodes) < 256, f"Tree exceeds 255 nodes: {len(nodes)}"
        max_abs_sum += tree_max_abs
        total_nodes += len(nodes)
        tb = bytearray()
        tb.append(len(nodes))
        for fi, thr, rol in nodes:
            if fi == 0xFF:
                tb += struct.pack("<Bh", 0xFF, rol)
            else:
                assert rol < 256
                tb += bytes((fi, thr, rol))
        tree_blobs.append(bytes(tb))

    assert max_abs_sum < (1 << 31), f"i32 overflow risk: {max_abs_sum}"
    buf = bytearray()
    buf += struct.pack("<H", 1)  # headCount = 1
    buf += struct.pack("<HHiI", 0, len(trees), base_q10, max_abs_sum)
    for tb in tree_blobs:
        buf += tb
    return bytes(buf), total_nodes, max_abs_sum


def calibrate_thresholds(
    val_rows: List[SampleRow],
    tree_payload: bytes,
) -> Tuple[int, int, int, int, int]:
    """Calibrate (acceptQ10, acceptAlphaQ10, conflictQ10, floorQ10, minMarginQ10) in exact Q10 integer space."""
    from otpxtract.model import _parse_tree_section

    head = _parse_tree_section(tree_payload, FEATURE_COUNT)
    pos_num_scores: List[int] = []
    neg_num_scores: List[int] = []
    pos_alpha_scores: List[int] = []
    neg_alpha_scores: List[int] = []

    for r in val_rows:
        sc = head.score_q10(r.features)
        if r.is_alpha:
            (pos_alpha_scores if r.label == 1 else neg_alpha_scores).append(sc)
        else:
            (pos_num_scores if r.label == 1 else neg_num_scores).append(sc)

    max_neg_num = max(neg_num_scores) if neg_num_scores else -2048
    max_neg_alpha = max(neg_alpha_scores) if neg_alpha_scores else -2048

    # Zero-FA safe accept threshold: strictly above highest non-conflict validation negative + margin
    accept_q10 = max(600, max_neg_num + 640)
    # Alphanumeric gets a strictly higher bar than numeric
    accept_alpha_q10 = max(accept_q10 + 480, max_neg_alpha + 768)
    conflict_q10 = max(0, min(accept_q10 - 256, 256))
    floor_q10 = max(-512, max_neg_num + 128)
    if floor_q10 >= accept_q10:
        floor_q10 = accept_q10 - 512
    min_margin_q10 = 768  # 0.75 logit

    print(
        f"Calibration Q10: max_neg_num={max_neg_num}, min_pos_num={min(pos_num_scores) if pos_num_scores else 0}, "
        f"max_neg_alpha={max_neg_alpha}, min_pos_alpha={min(pos_alpha_scores) if pos_alpha_scores else 0}"
    )
    print(
        f"Thresholds Q10: accept={accept_q10}, acceptAlpha={accept_alpha_q10}, "
        f"conflict={conflict_q10}, floor={floor_q10}, minMargin={min_margin_q10}"
    )
    return accept_q10, accept_alpha_q10, conflict_q10, floor_q10, min_margin_q10


def pack_otpx(
    cann_payload: bytes,
    lexi_payload: bytes,
    tree_payload: bytes,
    thresholds: Tuple[int, int, int, int, int],
    meta: dict,
    default_alphanumeric: bool = True,
) -> bytes:
    feat_payload = struct.pack("<HHHH", FEATURE_COUNT, SAME_CLAUSE_MAX_WIDTH, CROSS_CLAUSE_MAX_WIDTH, 0)
    feat_payload += struct.pack(f"<{FEATURE_COUNT}H", *range(FEATURE_COUNT))

    acc, acc_a, conf, flr, min_m = thresholds
    deci_payload = struct.pack("<iiiiiHH", acc, acc_a, conf, flr, min_m, 8, 0)
    meta_payload = json.dumps(meta, sort_keys=True, separators=(",", ":")).encode("utf-8")

    sections = [
        (b"CANN", cann_payload),
        (b"LEXI", lexi_payload),
        (b"FEAT", feat_payload),
        (b"TREE", tree_payload),
        (b"DECI", deci_payload),
        (b"meta", meta_payload),
    ]
    dir_size = len(sections) * 12
    offset = 32 + dir_size
    directory = bytearray()
    body = bytearray()
    for tag, payload in sections:
        directory += tag + struct.pack("<II", offset, len(payload))
        body += payload
        offset += len(payload)

    after_header = bytes(directory) + bytes(body)
    crc = zlib.crc32(after_header) & 0xFFFFFFFF
    flags = FLAG_DEFAULT_ALPHANUMERIC if default_alphanumeric else 0
    header = MAGIC + struct.pack(
        "<HHHHIIIII",
        FORMAT_MAJOR,
        0,             # formatMinor
        FEATURE_SET_V1,
        flags,
        1,             # modelVersion
        0x000F0100,    # Unicode 15.1.0
        crc,
        len(sections),
        0,
    )
    assert len(header) == 32
    return header + after_header


def lzss_compress(data: bytes) -> bytes:
    """Deterministic LZSS (4096-byte window, 3..18-byte matches) for compact embedded models."""
    n = len(data)
    out = bytearray()
    out += struct.pack("<I", n)
    i = 0
    head: Dict[bytes, List[int]] = {}
    while i < n:
        flag_pos = len(out)
        out.append(0)
        flags = 0
        for bit in range(8):
            if i >= n:
                break
            best_len = 0
            best_dist = 0
            if i + 3 <= n:
                key = data[i : i + 3]
                cands = head.get(key)
                if cands:
                    for pos in reversed(cands):
                        dist = i - pos
                        if dist > 4096:
                            break
                        ml = 3
                        lim = min(18, n - i)
                        while ml < lim and data[pos + ml] == data[i + ml]:
                            ml += 1
                        if ml > best_len:
                            best_len = ml
                            best_dist = dist
                            if ml == 18:
                                break
                lst = head.setdefault(key, [])
                lst.append(i)
                if len(lst) > 32:
                    lst.pop(0)
            if best_len >= 3:
                flags |= 1 << bit
                token = ((best_dist - 1) << 4) | (best_len - 3)
                out.append(token & 0xFF)
                out.append((token >> 8) & 0xFF)
                for k in range(1, best_len):
                    if i + k + 3 <= n:
                        kk = data[i + k : i + k + 3]
                        lst2 = head.setdefault(kk, [])
                        lst2.append(i + k)
                        if len(lst2) > 32:
                            lst2.pop(0)
                i += best_len
            else:
                out.append(data[i])
                i += 1
        out[flag_pos] = flags
    return bytes(out)


def emit_embedded_models(model_bytes: bytes) -> None:
    lz_bytes = lzss_compress(model_bytes)
    b64 = base64.b64encode(lz_bytes).decode("ascii")
    lines = [b64[i : i + 100] for i in range(0, len(b64), 100)]

    # 1. Python
    py_path = ROOT / "runtimes" / "python" / "otpxtract" / "_model_data.py"
    py_path.write_text(
        "# Auto-generated by training/train.py. Do not edit by hand.\n"
        "import base64\n"
        "from .model import decompress_lzss\n\n"
        'MODEL_LZ_B64 = (\n'
        + "".join(f'    "{ln}"\n' for ln in lines)
        + ")\n"
        "MODEL_BYTES: bytes = decompress_lzss(base64.b64decode(MODEL_LZ_B64))\n",
        encoding="utf-8",
    )

    # 2. TypeScript (single literal string -> minimum overhead)
    ts_path = ROOT / "runtimes" / "typescript" / "src" / "model.gen.ts"
    ts_path.parent.mkdir(parents=True, exist_ok=True)
    ts_path.write_text(
        "// Auto-generated by training/train.py. Do not edit by hand.\n"
        f'export const MODEL_LZ_BASE64 = "{b64}";\n',
        encoding="utf-8",
    )

    # 3. Swift (multi-line string literal -> fast type-checking, Zero Foundation!)
    swift_path = ROOT / "runtimes" / "swift" / "Sources" / "OtpXtract" / "ModelGenerated.swift"
    swift_path.parent.mkdir(parents=True, exist_ok=True)
    swift_path.write_text(
        "// Auto-generated by training/train.py. Do not edit by hand.\n"
        "enum EmbeddedModel {\n"
        '    static let lzBase64: String = """\n'
        + "".join(f"    {ln}\n" for ln in lines)
        + '    """\n'
        "}\n",
        encoding="utf-8",
    )

    # 4. Kotlin (chunked string array -> safe under JVM string constant limit)
    kt_path = ROOT / "runtimes" / "kotlin" / "src" / "main" / "kotlin" / "dev" / "otpxtract" / "ModelGenerated.kt"
    kt_path.parent.mkdir(parents=True, exist_ok=True)
    kt_path.write_text(
        "// Auto-generated by training/train.py. Do not edit by hand.\n"
        "package dev.otpxtract\n\n"
        "internal object EmbeddedModel {\n"
        "    val lzBase64Chunks: Array<String> = arrayOf(\n"
        + "".join(f'        "{ln}",\n' for ln in lines)
        + "    )\n"
        "}\n",
        encoding="utf-8",
    )


def main() -> None:
    t0 = time.perf_counter()
    rng = random.Random(20260504)

    cann_payload = build_cann_payload()
    cann = _parse_cann(cann_payload)
    lexi_payload, raw_lex_n, canon_lex_n = compile_lexi_payload(ROOT / "data" / "lexicon.json", cann)
    automaton = _build_ac_from_lexi(lexi_payload)
    print(
        f"CANN: {len(cann_payload)} B raw ({len(gzip.compress(cann_payload))} B gz) | "
        f"LEXI: {raw_lex_n}->{canon_lex_n} entries, {len(lexi_payload)} B raw ({len(gzip.compress(lexi_payload))} B gz), "
        f"AC states={automaton.num_states}"
    )

    templates_data = json.loads((ROOT / "data" / "templates.json").read_text(encoding="utf-8"))
    ml_data = json.loads((ROOT / "data" / "multilingual_templates.json").read_text(encoding="utf-8"))

    train_splits = [
        "seed", "train", "refine", "formatTrain",
        "ml_train_explicit", "ml_train_implicit_and_crossref",
        "ml_train_alphanumeric", "ml_train_hard_negatives", "ml_train_html",
    ]
    val_splits = ["validation", "formatValidation"]

    train_rows, _ = build_dataset(train_splits, templates_data, ml_data, cann, automaton, rng, variants_per_template=4, neg_weight=2.2)
    val_rows, _ = build_dataset(val_splits, templates_data, ml_data, cann, automaton, rng, variants_per_template=3, neg_weight=1.0)
    # Add dedicated alphanumeric validation rows (separate rng seed)
    val_rng = random.Random(998877)
    alpha_val_rows, _ = build_dataset(["ml_train_alphanumeric", "ml_train_hard_negatives"], {}, ml_data, cann, automaton, val_rng, variants_per_template=2, neg_weight=1.0)
    val_rows.extend(alpha_val_rows)

    print(
        f"Training rows: {len(train_rows)} (pos={sum(r.label for r in train_rows)}, neg={sum(1 - r.label for r in train_rows)}) | "
        f"Validation rows: {len(val_rows)}"
    )

    base_score, trees = train_gbdt(train_rows, num_trees=72, max_depth=5, lr=0.12, reg_lambda=2.5, min_child_hess=1.5)
    tree_payload, total_nodes, max_abs_sum = pack_tree_payload(base_score, trees)
    print(
        f"TREE: {len(trees)} trees, {total_nodes} nodes, maxAbsSum={max_abs_sum}, "
        f"{len(tree_payload)} B raw ({len(gzip.compress(tree_payload))} B gz)"
    )

    thresholds = calibrate_thresholds(val_rows, tree_payload)

    meta = {
        "schema": 1,
        "lexiconEntries": canon_lex_n,
        "trees": len(trees),
        "nodes": total_nodes,
        "features": FEATURE_COUNT,
        "datasetHash": hashlib.sha256(
            (ROOT / "data" / "lexicon.json").read_bytes()
            + (ROOT / "data" / "templates.json").read_bytes()
            + (ROOT / "data" / "multilingual_templates.json").read_bytes()
        ).hexdigest()[:16],
    }

    model_bytes = pack_otpx(cann_payload, lexi_payload, tree_payload, thresholds, meta, default_alphanumeric=True)
    gz_bytes = gzip.compress(model_bytes, compresslevel=9)

    model_path = ROOT / "model" / "model.otpx"
    model_path.parent.mkdir(parents=True, exist_ok=True)
    model_path.write_bytes(model_bytes)

    # Round-trip verification
    loaded = load_model(model_bytes)
    assert loaded.code_head.tree_count == len(trees)
    assert loaded.automaton.num_states == automaton.num_states

    emit_embedded_models(model_bytes)
    elapsed = time.perf_counter() - t0
    print(
        f"Wrote {model_path}: {len(model_bytes):,} B raw ({len(gz_bytes):,} B gzip) "
        f"and embedded files for Python/TS/Swift/Kotlin in {elapsed:.2f}s"
    )


if __name__ == "__main__":
    main()
