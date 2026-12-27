#!/usr/bin/env python3
"""Deterministic pure-stdlib OtpXtract trainer, calibrator, .otpx packer, and 4-runtime emitter."""

from __future__ import annotations

import base64, gzip, hashlib, json, math, random, struct, sys, time, zlib
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "runtimes" / "python"))
sys.path.insert(0, str(ROOT / "training"))

from build_cann import build_cann_payload
from otpxtract.canon import canonicalize, stream_html_to_text
from otpxtract.features import MONOTONIC_CONSTRAINTS, compute_vetoes_and_features
from otpxtract.model import (
    CATEGORY_COUNT, CATEGORY_NAMES, FEATURE_COUNT, FEATURE_SET_V1, FLAG_DEFAULT_ALPHANUMERIC,
    FORMAT_MAJOR, MAGIC, CannTables, _build_ac_from_lexi, _parse_cann, _parse_tree_section, load_model,
)
from otpxtract.scanner import scan_candidates, scan_lexicon, scan_webotp

SAME_CLAUSE_MAX_WIDTH, CROSS_CLAUSE_MAX_WIDTH = 80, 160
_AR_D = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
_TH_D = str.maketrans("0123456789", "๐๑๒๓๔๕๖๗๘๙")
_FW_D = str.maketrans("0123456789", "０１２３４５６７８９")
_ALPHA_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def compile_lexi_payload(lexicon_path: Path, cann: CannTables) -> Tuple[bytes, int, int]:
    raw_lex = json.loads(lexicon_path.read_text("utf-8"))
    merged: Dict[bytes, Tuple[int, int, int]] = {}
    raw_count = 0
    for cat_id, cat_name in enumerate(CATEGORY_NAMES):
        bit = 1 << cat_id
        for entry in raw_lex.get(cat_name, []):
            pat, wb = str(entry["pattern"]), int(bool(entry.get("wordBoundary", False)))
            raw_count += 1
            doc = canonicalize(pat, cann)
            if not doc.cps: continue
            canon_str = "".join(chr(c) for c in doc.cps)
            assert canonicalize(canon_str, cann).cps == doc.cps, f"Non-idempotent canon: {pat!r}"
            tb = canon_str.encode("utf-8")
            if len(tb) > 255: raise ValueError(f"Lexicon term exceeds 255 UTF-8 bytes: {pat!r}")
            prev = merged.get(tb)
            merged[tb] = (bit, len(doc.cps), wb) if prev is None else (prev[0] | bit, prev[1], prev[2] | wb)

    for tb, (cm, cl, fl) in list(merged.items()):
        if len(tb) == 1 and tb[0] < 128 and (cm & 0x0B):
            cm &= ~0x0B
            if cm: merged[tb] = (cm, cl, fl)
            else: del merged[tb]

    sorted_terms = sorted(merged)
    buf = bytearray(struct.pack("<HI", CATEGORY_COUNT, len(sorted_terms)))
    prev_b = b""
    for term in sorted_terms:
        cm, _, fl = merged[term]
        plen = 0; lim = min(len(prev_b), len(term), 255)
        while plen < lim and prev_b[plen] == term[plen]: plen += 1
        suffix = term[plen:]; wb_bit = 0x80 if (fl & 1) else 0
        buf.extend((plen, len(suffix)))
        if cm and (cm & (cm - 1)) == 0:
            buf.append(wb_bit | (cm.bit_length() - 1))
        else:
            assert cm < (1 << 24)
            buf.append(wb_bit | 0x40); buf.extend(struct.pack("<I", cm)[:3])
        buf.extend(suffix); prev_b = term
    return bytes(buf), raw_count, len(sorted_terms)


def _rand_digits(rng: random.Random, n: int) -> str:
    return "".join(str(rng.randint(0, 9)) for _ in range(n))


def _rand_alpha(rng: random.Random, n: int, hyphen: bool = False) -> str:
    while True:
        s = "".join(rng.choice(_ALPHA_CHARS) for _ in range(n))
        nd = sum("0" <= c <= "9" for c in s)
        tr = sum(("0" <= a <= "9") != ("0" <= b <= "9") for a, b in zip(s, s[1:]))
        if nd >= 2 and n - nd >= 2 and tr >= 2:
            return (s[: n // 2] + "-" + s[n // 2 :]) if (hyphen and n in (6, 8)) else s


def _instantiate_template(tmpl: str, rng: random.Random, variant: int = 0) -> Tuple[str, Optional[str], bool]:
    is_html = "<html" in tmpl or "<body" in tmpl
    expected: Optional[str] = None
    vals: Dict[str, str] = {}
    if "{code}" in tmpl:
        c = _rand_digits(rng, 6); expected = c
        if variant == 1: vals["code"] = f"{c[:3]}-{c[3:]}"
        elif variant == 2: vals["code"] = f"{c[:3]} {c[3:]}"
        elif variant == 3: vals["code"] = c.translate(_FW_D)
        elif variant == 4: vals["code"] = f"{c[:2]} {c[2:4]} {c[4:]}"
        elif variant == 5 and any(ord(ch) > 0x0590 for ch in tmpl):
            vals["code"] = c.translate(_TH_D if any(0x0E00 <= ord(ch) <= 0x0E7F for ch in tmpl) else _AR_D)
        else: vals["code"] = c
    if "{code4}" in tmpl: expected = vals["code4"] = _rand_digits(rng, 4)
    if "{code8}" in tmpl:
        c = _rand_digits(rng, 8); expected = c
        vals["code8"] = f"{c[:4]}-{c[4:]}" if variant == 1 else c
    if "{alpha6}" in tmpl: expected = vals["alpha6"] = _rand_alpha(rng, 6, False)
    if "{alpha8}" in tmpl:
        a = _rand_alpha(rng, 8, variant == 1); expected = a.replace("-", ""); vals["alpha8"] = a
    if "{alpha_hyphen}" in tmpl:
        a = _rand_alpha(rng, 6, True); expected = a.replace("-", ""); vals["alpha_hyphen"] = a

    vals.update({
        "id": _rand_digits(rng, 6), "id2": _rand_digits(rng, 6), "parcel": _rand_digits(rng, 6),
        "amount": _rand_digits(rng, 4), "decimal": f"{rng.randint(10, 999)}.{rng.randint(0, 99):02d}",
        "phone": f"95{rng.randint(100, 999)}", "year": str(rng.randint(2024, 2028)),
        "first": _rand_digits(rng, 6), "second": _rand_digits(rng, 6), "third": _rand_digits(rng, 6),
        "flight": f"{rng.choice(['CA','MU','AA','LH'])}{rng.randint(100,9999)}",
        "ord_alpha": f"{rng.choice(['ORD','SKU','TKT','REF'])}{rng.randint(1000,9999)}",
        "promo_alpha": f"{rng.choice(['SAVE','VIP','DEAL'])}{rng.randint(10,99)}",
        "postcode": f"SW1A {rng.randint(1,9)}AA", "ver_alpha": f"v202{rng.randint(4,8)}",
        "model_alpha": rng.choice(["M4Max", "RTX5090", "A18Pro", "iOS26"]),
    })
    if expected and vals["id"] == expected: vals["id"] = _rand_digits(rng, 6)
    if vals["first"] == vals["second"]: vals["second"] = _rand_digits(rng, 6)
    msg = tmpl
    for k, v in vals.items(): msg = msg.replace("{" + k + "}", v)
    if ("{first}" in tmpl and "{second}" in tmpl) or ("{alpha6}" in tmpl and "{alpha8}" in tmpl):
        expected = None
    return msg, expected, is_html


@dataclass
class SampleRow:
    features: List[int]; label: int; weight: float; is_alpha: bool; msg_id: int; code: str; vetoes: int


def build_dataset(
    splits: List[str], templates_data: dict, ml_data: dict, cann: CannTables, automaton,
    rng: random.Random, variants_per_template: int = 3, neg_weight: float = 2.0, skip_conflict: bool = True,
) -> Tuple[List[SampleRow], List[Tuple[str, Optional[str], bool]]]:
    raw_messages: List[Tuple[str, Optional[str], bool]] = []
    conflicts: List[bool] = []
    for sp in splits:
        if sp in templates_data:
            for arr in templates_data[sp].values():
                for tmpl in arr:
                    nv = variants_per_template if any(k in tmpl for k in ("{code}", "{code8}", "{alpha")) else max(2, variants_per_template - 1)
                    cf = ("{first}" in tmpl and "{second}" in tmpl) or ("{alpha6}" in tmpl and "{alpha8}" in tmpl)
                    for v in range(nv): raw_messages.append(_instantiate_template(tmpl, rng, v)); conflicts.append(cf)
        elif sp in ml_data:
            for tmpl in ml_data[sp]:
                cf = ("{first}" in tmpl and "{second}" in tmpl) or ("{alpha6}" in tmpl and "{alpha8}" in tmpl)
                for v in range(variants_per_template + 1): raw_messages.append(_instantiate_template(tmpl, rng, v)); conflicts.append(cf)

    rows: List[SampleRow] = []
    for msg_id, ((msg, expected, is_html), is_conf) in enumerate(zip(raw_messages, conflicts)):
        if skip_conflict and is_conf: continue
        if is_html:
            content = stream_html_to_text(msg); assert content is not None
            doc = canonicalize(content[0], cann, content[1])
        else:
            doc = canonicalize(msg, cann)
        hits = scan_lexicon(doc, automaton)
        cands = scan_candidates(doc, hits, allow_alphanumeric=True)
        if not cands: continue
        vetoes, feats_list = compute_vetoes_and_features(
            doc, cands, hits, scan_webotp(doc, cands), SAME_CLAUSE_MAX_WIDTH, CROSS_CLAUSE_MAX_WIDTH
        )
        for cand, v, f in zip(cands, vetoes, feats_list):
            if v != 0: continue
            if cand.is_grouped and len(cand.code) in (6, 8) and not cand.is_alphanumeric:
                end = cand.end_cp; mid = cand.start_cp + len(cand.code) // 2
                if (end - cand.start_cp == len(cand.code) + 1 and end + 1 < len(doc.cps)
                        and doc.cps[end] == doc.cps[mid] and doc.digit_scripts[end + 1]):
                    continue
            is_pos = 1 if (expected is not None and cand.code == expected) else 0
            w = 1.0 if is_pos else (neg_weight * 1.5 if cand.is_alphanumeric else neg_weight)
            rows.append(SampleRow(f, is_pos, w, cand.is_alphanumeric, msg_id, cand.code, v))
    return rows, raw_messages


@dataclass
class TreeNode:
    is_leaf: bool; feat_idx: int = 0xFF; threshold: int = 0; leaf_val: float = 0.0
    left: Optional["TreeNode"] = None; right: Optional["TreeNode"] = None


def _sigmoid(x: float) -> float:
    return 1.0 if x >= 20.0 else (0.0 if x <= -20.0 else 1.0 / (1.0 + math.exp(-x)))


def _fit_tree(
    groups: Dict[int, List[Tuple[int, set[int]]]], indices: List[int], grads: List[float], hess: List[float],
    depth: int, max_depth: int, reg: float, min_h: float, lo: float, hi: float, lr: float,
) -> TreeNode:
    sum_g, sum_h = sum(grads[i] for i in indices), sum(hess[i] for i in indices)
    leaf_val = lr * max(lo, min(hi, -sum_g / (sum_h + reg)))
    if depth >= max_depth or len(indices) < 4 or sum_h < 2.0 * min_h:
        return TreeNode(True, leaf_val=leaf_val)

    parent_score = (sum_g * sum_g) / (sum_h + reg)
    best_gain, best_feat, best_thr, best_lv, best_rv = 1e-6, -1, 0, 0.0, 0.0
    active = set(indices)
    for fi, buckets in groups.items():
        mono = MONOTONIC_CONSTRAINTS[fi]; lg = lh = 0.0; left_sz = 0
        for val, members in buckets:
            sel = active.intersection(members)
            if not sel: continue
            left_sz += len(sel)
            if left_sz == len(indices): break
            bg = bh = 0.0
            for i in sorted(sel): bg += grads[i]; bh += hess[i]
            lg += bg; lh += bh; rg, rh = sum_g - lg, sum_h - lh
            if lh < min_h or rh < min_h: continue
            lv, rv = max(lo, min(hi, -lg / (lh + reg))), max(lo, min(hi, -rg / (rh + reg)))
            if (mono == 1 and lv > rv) or (mono == -1 and lv < rv): continue
            gain = 0.5 * ((lg * lg) / (lh + reg) + (rg * rg) / (rh + reg) - parent_score)
            if gain > best_gain: best_gain, best_feat, best_thr, best_lv, best_rv = gain, fi, val, lv, rv

    if best_feat < 0: return TreeNode(True, leaf_val=leaf_val)
    left_members: set[int] = set()
    for val, members in groups[best_feat]:
        if val > best_thr: break
        left_members.update(members)
    l_idx = [i for i in indices if i in left_members]
    r_idx = [i for i in indices if i not in left_members]
    mono = MONOTONIC_CONSTRAINTS[best_feat]; mid = 0.5 * (best_lv + best_rv)
    if mono == 1: l_lo, l_hi, r_lo, r_hi = lo, min(hi, mid), max(lo, mid), hi
    elif mono == -1: l_lo, l_hi, r_lo, r_hi = max(lo, mid), hi, lo, min(hi, mid)
    else: l_lo, l_hi, r_lo, r_hi = lo, hi, lo, hi
    args = (grads, hess, depth + 1, max_depth, reg, min_h)
    return TreeNode(False, best_feat, best_thr, 0.0,
                    _fit_tree(groups, l_idx, *args, l_lo, l_hi, lr),
                    _fit_tree(groups, r_idx, *args, r_lo, r_hi, lr))


def train_gbdt(rows: List[SampleRow], num_trees=72, max_depth=5, lr=0.12, reg_lambda=2.0, min_child_hess=1.5) -> Tuple[float, List[TreeNode]]:
    pos_w = sum(r.weight for r in rows if r.label == 1)
    neg_w = sum(r.weight for r in rows if r.label == 0)
    base_score = math.log(max(pos_w, 1e-6) / max(neg_w, 1e-6))
    preds, trees, all_idx = [base_score] * len(rows), [], list(range(len(rows)))
    groups = {}
    for fi in range(FEATURE_COUNT):
        b: Dict[int, set[int]] = defaultdict(set)
        for i, r in enumerate(rows): b[r.features[fi]].add(i)
        if len(b) > 1: groups[fi] = sorted(b.items())
    for _ in range(num_trees):
        grads = [0.0] * len(rows); hess = [0.0] * len(rows)
        for i, r in enumerate(rows):
            p = _sigmoid(preds[i]); grads[i] = (p - r.label) * r.weight; hess[i] = max(p * (1.0 - p), 1e-4) * r.weight
        tree = _fit_tree(groups, all_idx, grads, hess, 0, max_depth, reg_lambda, min_child_hess, -10.0, 10.0, lr)
        trees.append(tree)
        for i, r in enumerate(rows):
            cur = tree
            while not cur.is_leaf: cur = cur.left if r.features[cur.feat_idx] <= cur.threshold else cur.right  # type: ignore
            preds[i] += cur.leaf_val
    return base_score, trees


def pack_tree_payload(base_score: float, trees: List[TreeNode]) -> Tuple[bytes, int, int]:
    base_q10 = int(round(base_score * 1024.0))
    total_nodes, max_abs_sum, blobs = 0, abs(base_q10), []
    for tree in trees:
        nodes: List[Tuple[int, int, int]] = []; tmax = 0
        def _emit(nd: TreeNode) -> int:
            nonlocal tmax
            idx = len(nodes)
            if nd.is_leaf:
                q = max(-32767, min(32767, int(round(nd.leaf_val * 1024.0))))
                tmax = max(tmax, abs(q)); nodes.append((0xFF, 0, q)); return idx
            nodes.append((nd.feat_idx, nd.threshold, 0))
            _emit(nd.left)  # type: ignore
            nodes[idx] = (nd.feat_idx, nd.threshold, _emit(nd.right))  # type: ignore
            return idx
        _emit(tree); assert len(nodes) < 256
        max_abs_sum += tmax; total_nodes += len(nodes)
        tb = bytearray([len(nodes)])
        for fi, thr, rol in nodes:
            tb.extend(struct.pack("<Bh", 0xFF, rol) if fi == 0xFF else bytes((fi, thr, rol)))
        blobs.append(bytes(tb))
    assert max_abs_sum < (1 << 31)
    return struct.pack("<HHHiI", 1, 0, len(trees), base_q10, max_abs_sum) + b"".join(blobs), total_nodes, max_abs_sum


def calibrate_thresholds(val_rows: List[SampleRow], tree_payload: bytes) -> Tuple[int, int, int, int, int]:
    head = _parse_tree_section(tree_payload, FEATURE_COUNT)
    pn: List[int] = []; nn: List[int] = []; pa: List[int] = []; na: List[int] = []
    for r in val_rows:
        ((pa if r.label else na) if r.is_alpha else (pn if r.label else nn)).append(head.score_q10(r.features))
    mn, ma = max(nn, default=-2048), max(na, default=-2048)
    acc = max(600, mn + 640); acc_a = max(acc + 480, ma + 768)
    conf = max(0, min(acc - 256, 256)); flr = max(-512, mn + 128)
    if flr >= acc: flr = acc - 512
    print(f"Calibration Q10: max_neg_num={mn}, min_pos_num={min(pn, default=0)}, max_neg_alpha={ma}, min_pos_alpha={min(pa, default=0)}")
    print(f"Thresholds Q10: accept={acc}, acceptAlpha={acc_a}, conflict={conf}, floor={flr}, minMargin=768")
    return acc, acc_a, conf, flr, 768


def pack_otpx(cann_p: bytes, lexi_p: bytes, tree_p: bytes, thr: Tuple[int, int, int, int, int], meta: dict, default_alphanumeric=True) -> bytes:
    feat_p = struct.pack(f"<HHHH{FEATURE_COUNT}H", FEATURE_COUNT, SAME_CLAUSE_MAX_WIDTH, CROSS_CLAUSE_MAX_WIDTH, 0, *range(FEATURE_COUNT))
    deci_p = struct.pack("<iiiiiHH", *thr, 8, 0)
    meta_p = json.dumps(meta, sort_keys=True, separators=(",", ":")).encode("utf-8")
    sections = [(b"CANN", cann_p), (b"LEXI", lexi_p), (b"FEAT", feat_p), (b"TREE", tree_p), (b"DECI", deci_p), (b"meta", meta_p)]
    offset = 32 + len(sections) * 12
    directory, body = bytearray(), bytearray()
    for tag, payload in sections:
        directory += tag + struct.pack("<II", offset, len(payload)); body += payload; offset += len(payload)
    after = bytes(directory) + bytes(body)
    crc = zlib.crc32(after) & 0xFFFFFFFF
    header = MAGIC + struct.pack("<HHHHIIIII", FORMAT_MAJOR, 0, FEATURE_SET_V1, FLAG_DEFAULT_ALPHANUMERIC if default_alphanumeric else 0, 1, 0x000F0100, crc, len(sections), 0)
    return header + after


def lzss_compress(data: bytes) -> bytes:
    n = len(data); out = bytearray(struct.pack("<I", n)); i = 0; head: Dict[bytes, List[int]] = {}
    while i < n:
        fp = len(out); out.append(0); flags = 0
        for bit in range(8):
            if i >= n: break
            best_len = best_dist = 0
            if i + 3 <= n:
                key = data[i : i + 3]
                for pos in reversed(head.get(key, ())):
                    dist = i - pos
                    if dist > 4096: break
                    ml, lim = 3, min(18, n - i)
                    while ml < lim and data[pos + ml] == data[i + ml]: ml += 1
                    if ml > best_len:
                        best_len, best_dist = ml, dist
                        if ml == 18: break
                lst = head.setdefault(key, []); lst.append(i)
                if len(lst) > 32: lst.pop(0)
            if best_len >= 3:
                flags |= 1 << bit; tok = ((best_dist - 1) << 4) | (best_len - 3)
                out.extend((tok & 0xFF, (tok >> 8) & 0xFF))
                for k in range(1, best_len):
                    if i + k + 3 <= n:
                        lst2 = head.setdefault(data[i + k : i + k + 3], []); lst2.append(i + k)
                        if len(lst2) > 32: lst2.pop(0)
                i += best_len
            else:
                out.append(data[i]); i += 1
        out[fp] = flags
    return bytes(out)


def emit_embedded_models(model_bytes: bytes) -> None:
    b64 = base64.b64encode(lzss_compress(model_bytes)).decode("ascii")
    lines = [b64[i : i + 100] for i in range(0, len(b64), 100)]
    outputs = [
        (ROOT / "runtimes/python/otpxtract/_model_data.py",
         "# Auto-generated by training/train.py. Do not edit by hand.\nimport base64\nfrom .model import decompress_lzss\n\n"
         "MODEL_LZ_B64 = (\n" + "".join(f'    "{ln}"\n' for ln in lines) +
         ")\nMODEL_BYTES: bytes = decompress_lzss(base64.b64decode(MODEL_LZ_B64))\n"),
        (ROOT / "runtimes/typescript/src/model.gen.ts",
         f'// Auto-generated by training/train.py. Do not edit by hand.\nexport const MODEL_LZ_BASE64 = "{b64}";\n'),
        (ROOT / "runtimes/swift/Sources/OtpXtract/ModelGenerated.swift",
         '// Auto-generated by training/train.py. Do not edit by hand.\nenum EmbeddedModel {\n    static let lzBase64: String = """\n'
         + "".join(f"    {ln}\n" for ln in lines) + '    """\n}\n'),
        (ROOT / "runtimes/kotlin/src/main/kotlin/dev/otpxtract/ModelGenerated.kt",
         "// Auto-generated by training/train.py. Do not edit by hand.\npackage dev.otpxtract\n\n"
         "internal object EmbeddedModel {\n    val lzBase64Chunks: Array<String> = arrayOf(\n"
         + "".join(f'        "{ln}",\n' for ln in lines) + "    )\n}\n"),
    ]
    for path, content in outputs:
        path.parent.mkdir(parents=True, exist_ok=True); path.write_text(content, encoding="utf-8")


def main() -> None:
    t0 = time.perf_counter(); rng = random.Random(20260504)
    cann_p = build_cann_payload(); cann = _parse_cann(cann_p)
    lexi_p, raw_lex_n, canon_lex_n = compile_lexi_payload(ROOT / "data/lexicon.json", cann)
    automaton = _build_ac_from_lexi(lexi_p)
    print(f"CANN: {len(cann_p)} B raw ({len(gzip.compress(cann_p))} B gz) | LEXI: {raw_lex_n}->{canon_lex_n} entries, {len(lexi_p)} B raw ({len(gzip.compress(lexi_p))} B gz), AC states={automaton.num_states}")

    templates_data = json.loads((ROOT / "data/templates.json").read_text("utf-8"))
    ml_data = json.loads((ROOT / "data/multilingual_templates.json").read_text("utf-8"))
    train_splits = ["seed", "train", "refine", "formatTrain", "ml_train_explicit",
                    "ml_train_implicit_and_crossref", "ml_train_alphanumeric", "ml_train_hard_negatives", "ml_train_html"]
    train_rows, _ = build_dataset(train_splits, templates_data, ml_data, cann, automaton, rng, 4, 2.2)
    val_rows, _ = build_dataset(["validation", "formatValidation"], templates_data, ml_data, cann, automaton, rng, 3, 1.0)
    alpha_val, _ = build_dataset(["ml_train_alphanumeric", "ml_train_hard_negatives"], {}, ml_data, cann, automaton, random.Random(998877), 2, 1.0)
    val_rows.extend(alpha_val)
    print(f"Training rows: {len(train_rows)} (pos={sum(r.label for r in train_rows)}, neg={sum(1 - r.label for r in train_rows)}) | Validation rows: {len(val_rows)}")

    base_score, trees = train_gbdt(train_rows, 72, 5, 0.12, 2.5, 1.5)
    tree_p, total_nodes, max_abs = pack_tree_payload(base_score, trees)
    print(f"TREE: {len(trees)} trees, {total_nodes} nodes, maxAbsSum={max_abs}, {len(tree_p)} B raw ({len(gzip.compress(tree_p))} B gz)")
    thresholds = calibrate_thresholds(val_rows, tree_p)
    meta = {
        "schema": 1, "lexiconEntries": canon_lex_n, "trees": len(trees), "nodes": total_nodes, "features": FEATURE_COUNT,
        "datasetHash": hashlib.sha256(b"".join((ROOT / f"data/{n}").read_bytes() for n in ("lexicon.json", "templates.json", "multilingual_templates.json"))).hexdigest()[:16],
    }
    model_bytes = pack_otpx(cann_p, lexi_p, tree_p, thresholds, meta, default_alphanumeric=True)
    model_path = ROOT / "model/model.otpx"; model_path.parent.mkdir(parents=True, exist_ok=True); model_path.write_bytes(model_bytes)
    loaded = load_model(model_bytes)
    assert loaded.code_head.tree_count == len(trees) and loaded.automaton.num_states == automaton.num_states
    emit_embedded_models(model_bytes)
    print(f"Wrote {model_path}: {len(model_bytes):,} B raw ({len(gzip.compress(model_bytes, 9)):,} B gzip) and embedded files for Python/TS/Swift/Kotlin in {time.perf_counter() - t0:.2f}s")


if __name__ == "__main__":
    main()
