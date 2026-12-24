#!/usr/bin/env python3
"""Run OtpXtract full benchmark suite (internal gates + public cross-baseline comparison).

Outputs:
- benchmark/reports/latest.json
- benchmark/reports/latest.md
"""

from __future__ import annotations

import gzip
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "runtimes" / "python"))
sys.path.insert(0, str(ROOT / "benchmark" / "runners"))

from otpxtract import Options, create_extractor
from regex_baseline import extract_keyword_regex, extract_naive_regex

CORPUS_DIR = ROOT / "benchmark" / "corpus"
REPORTS_DIR = ROOT / "benchmark" / "reports"


def load_jsonl(path: Path) -> List[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def eval_slice(
    rows: List[dict],
    predict_fn: Callable[[str, bool], Tuple[Optional[str], str]],
    default_html: bool = False,
) -> dict:
    pos_total = 0
    pos_correct = 0
    pos_uncertain = 0
    neg_total = 0
    neg_fa = 0
    neg_uncertain = 0
    wrong_code_fa = 0
    errors: List[dict] = []

    latencies_us: List[float] = []

    for r in rows:
        msg = r["message"]
        exp = r.get("expected_code")
        is_html = default_html or r.get("format") == "html"
        t0 = time.perf_counter()
        pred, dec = predict_fn(msg, is_html)
        latencies_us.append((time.perf_counter() - t0) * 1e6)

        if exp is not None:
            pos_total += 1
            if pred == exp:
                pos_correct += 1
            else:
                if pred is not None:
                    wrong_code_fa += 1
                elif dec == "uncertain":
                    pos_uncertain += 1
                if len(errors) < 30:
                    errors.append({
                        "id": r["id"],
                        "lang": r.get("language", ""),
                        "subcat": r.get("subcategory", ""),
                        "expected": exp,
                        "predicted": pred,
                        "decision": dec,
                        "message": msg[:160],
                    })
        else:
            neg_total += 1
            if pred is not None:
                neg_fa += 1
                if len(errors) < 30:
                    errors.append({
                        "id": r["id"],
                        "lang": r.get("language", ""),
                        "subcat": r.get("subcategory", ""),
                        "expected": None,
                        "predicted": pred,
                        "decision": dec,
                        "message": msg[:160],
                    })
            elif dec == "uncertain":
                neg_uncertain += 1

    latencies_us.sort()
    n_lat = len(latencies_us)
    p50 = latencies_us[n_lat // 2] if n_lat else 0.0
    p95 = latencies_us[min(n_lat - 1, int(n_lat * 0.95))] if n_lat else 0.0
    p99 = latencies_us[min(n_lat - 1, int(n_lat * 0.99))] if n_lat else 0.0

    return {
        "total": len(rows),
        "pos_total": pos_total,
        "pos_correct": pos_correct,
        "recall": (pos_correct / pos_total) if pos_total else 1.0,
        "pos_uncertain": pos_uncertain,
        "neg_total": neg_total,
        "fa": neg_fa + wrong_code_fa,
        "neg_fa": neg_fa,
        "wrong_code_fa": wrong_code_fa,
        "neg_uncertain": neg_uncertain,
        "neg_uncertain_rate": (neg_uncertain / neg_total) if neg_total else 0.0,
        "latency_us": {"p50": round(p50, 2), "p95": round(p95, 2), "p99": round(p99, 2)},
        "sample_errors": errors,
    }


def main() -> None:
    model_path = ROOT / "model" / "model.otpx"
    model_bytes = model_path.read_bytes()
    model_gz = len(gzip.compress(model_bytes, compresslevel=9))

    t_init = time.perf_counter()
    ext = create_extractor(model_bytes)
    init_ms = (time.perf_counter() - t_init) * 1000.0

    def otpx_pred(msg: str, is_html: bool) -> Tuple[Optional[str], str]:
        a = ext.analyze(msg, Options(format="html" if is_html else "text"))
        return (a.result.code if a.result else None, a.decision)

    def otpx_num_pred(msg: str, is_html: bool) -> Tuple[Optional[str], str]:
        a = ext.analyze(msg, Options(alphanumeric=False, format="html" if is_html else "text"))
        return (a.result.code if a.result else None, a.decision)

    def naive_pred(msg: str, is_html: bool) -> Tuple[Optional[str], str]:
        c = extract_naive_regex(msg, is_html)
        return (c, "accept" if c else "reject")

    def kw_pred(msg: str, is_html: bool) -> Tuple[Optional[str], str]:
        c = extract_keyword_regex(msg, is_html)
        return (c, "accept" if c else "reject")

    core_rows = load_jsonl(CORPUS_DIR / "core_text.jsonl")
    ext_neg_rows = load_jsonl(CORPUS_DIR / "extended_negatives.jsonl")
    alpha_rows = load_jsonl(CORPUS_DIR / "alphanumeric_otp.jsonl")
    html_rows = load_jsonl(CORPUS_DIR / "email_html.jsonl")
    cd_rows = load_jsonl(CORPUS_DIR / "codedrop_compat.jsonl")

    # Core 257 (CodeDrop Build 16 numeric-only corpus: run with alphanumeric=False for exact apples-to-apples)
    core_all = eval_slice(core_rows, otpx_num_pred)
    core_ml = eval_slice([r for r in core_rows if r["category"] == "multilingual_otp"], otpx_num_pred)
    core_dist = eval_slice([r for r in core_rows if r["category"] == "complex_distractor_otp"], otpx_num_pred)
    core_non_zh_en = eval_slice(
        [r for r in core_rows if r["language"] not in ("en", "zh-Hans", "zh-Hant") and r.get("expected_code") is not None],
        otpx_num_pred,
    )

    # Extended negatives (3,359 incl. alphanumeric adversarial), Alphanumeric OTP, HTML: all with default alphanumeric=True!
    ext_neg_res = eval_slice(ext_neg_rows, otpx_pred)
    alpha_res = eval_slice(alpha_rows, otpx_pred)
    html_res = eval_slice(html_rows, otpx_pred, default_html=True)

    # CodeDrop 100 CodeFixtures + 67 ServiceFixtures compatibility (tested in default alphanumeric=True mode!)
    cd_code_rows = [r for r in cd_rows if r["suite"] == "code"]
    cd_code_res = eval_slice(cd_code_rows, otpx_pred)

    cd_svc_rows = [r for r in cd_rows if r["suite"] in ("service", "service_selected")]
    svc_correct = 0
    svc_errors = []
    for r in cd_svc_rows:
        if r["suite"] == "service":
            res = ext.extract(r["message"])
            got = res.provider if res else None
        else:
            # Selected code mode: check provider extraction with selected code
            from otpxtract.canon import canonicalize
            from otpxtract.scanner import scan_candidates, scan_lexicon, scan_webotp
            from otpxtract.structured import extract_provider
            doc = canonicalize(r["message"], ext.model.cann)
            hits = scan_lexicon(doc, ext.model.automaton)
            web = scan_webotp(doc)
            cands = scan_candidates(doc, hits, allow_alphanumeric=False)
            idx = next((i for i, c in enumerate(cands) if c.code == r["selected_code"]), -1)
            got = extract_provider(doc, cands, idx, hits, web) if idx >= 0 else None
        if got == r["expected_provider"]:
            svc_correct += 1
        elif len(svc_errors) < 20:
            svc_errors.append({
                "id": r["id"],
                "name": r["name"],
                "expected": r["expected_provider"],
                "got": got,
                "message": r["message"][:120],
            })
    svc_acc = svc_correct / len(cd_svc_rows) if cd_svc_rows else 1.0

    # Cross-baseline comparisons on core_text + extended_negatives + email_html
    baselines = {
        "otpxtract_python": {
            "core_257": core_all,
            "extended_negatives": ext_neg_res,
            "alphanumeric_otp": alpha_res,
            "email_html": html_res,
        },
        "naive_regex": {
            "core_257": eval_slice(core_rows, naive_pred),
            "extended_negatives": eval_slice(ext_neg_rows, naive_pred),
            "alphanumeric_otp": eval_slice(alpha_rows, naive_pred),
            "email_html": eval_slice(html_rows, naive_pred, default_html=True),
        },
        "keyword_regex": {
            "core_257": eval_slice(core_rows, kw_pred),
            "extended_negatives": eval_slice(ext_neg_rows, kw_pred),
            "alphanumeric_otp": eval_slice(alpha_rows, kw_pred),
            "email_html": eval_slice(html_rows, kw_pred, default_html=True),
        },
    }

    report = {
        "model": {
            "raw_bytes": len(model_bytes),
            "gzip_bytes": model_gz,
            "python_init_ms": round(init_ms, 2),
            "trees": ext.model.code_head.tree_count,
            "ac_states": ext.model.automaton.num_states,
            "features": ext.model.feature_count,
        },
        "core_257": {
            "overall": core_all,
            "multilingual": core_ml,
            "complex_distractor": core_dist,
            "non_zh_en": core_non_zh_en,
        },
        "extended_negatives": ext_neg_res,
        "alphanumeric_otp": alpha_res,
        "email_html": html_res,
        "codedrop_compat": {
            "code": cd_code_res,
            "provider": {
                "total": len(cd_svc_rows),
                "correct": svc_correct,
                "accuracy": round(svc_acc, 4),
                "sample_errors": svc_errors,
            },
        },
        "baselines": {
            name: {
                sl: {
                    "fa": v["fa"],
                    "recall": round(v["recall"], 4),
                    "pos_correct": v["pos_correct"],
                    "pos_total": v["pos_total"],
                    "neg_total": v["neg_total"],
                    "p50_us": v["latency_us"]["p50"],
                    "p99_us": v["latency_us"]["p99"],
                }
                for sl, v in slices.items()
            }
            for name, slices in baselines.items()
        },
    }

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (REPORTS_DIR / "latest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Markdown report
    md = [
        "# OtpXtract Benchmark Report",
        "",
        f"- **Model**: `model/model.otpx` ({len(model_bytes):,} B raw / **{model_gz:,} B gzip**)",
        f"- **Engine**: {ext.model.code_head.tree_count} monotonic integer trees, {ext.model.automaton.num_states:,} AC states, {ext.model.feature_count} u8 features",
        "",
        "## Cross-Solution Comparison",
        "",
        "| Solution | Core 257 FA | Core 257 Recall | 3,359 Neg FA | Alphanum FA / Recall | HTML Email FA / Recall |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for label, key in [
        ("**OtpXtract (v1.0)**", "otpxtract_python"),
        ("Keyword Regex Baseline", "keyword_regex"),
        ("Naive Digit Regex", "naive_regex"),
    ]:
        b = report["baselines"][key]
        md.append(
            f"| {label} | {b['core_257']['fa']} | {b['core_257']['recall']*100:.1f}% "
            f"| {b['extended_negatives']['fa']} | {b['alphanumeric_otp']['fa']} / {b['alphanumeric_otp']['recall']*100:.1f}% "
            f"| {b['email_html']['fa']} / {b['email_html']['recall']*100:.1f}% |"
        )
    md += [
        "",
        "## OtpXtract Slice Breakdown",
        "",
        f"- **Core 257 Overall**: FA={core_all['fa']}, Recall={core_all['pos_correct']}/{core_all['pos_total']} ({core_all['recall']*100:.1f}%), UncertainNeg={core_all['neg_uncertain']}",
        f"- **Core Multilingual**: Recall={core_ml['pos_correct']}/{core_ml['pos_total']} ({core_ml['recall']*100:.1f}%)",
        f"- **Core Non-ZH/EN**: Recall={core_non_zh_en['pos_correct']}/{core_non_zh_en['pos_total']} ({core_non_zh_en['recall']*100:.1f}%)",
        f"- **Core Complex Distractor**: Recall={core_dist['pos_correct']}/{core_dist['pos_total']} ({core_dist['recall']*100:.1f}%)",
        f"- **Extended Negatives ({ext_neg_res['neg_total']:,})**: FA={ext_neg_res['fa']}, Uncertain={ext_neg_res['neg_uncertain']} ({ext_neg_res['neg_uncertain_rate']*100:.2f}%)",
        f"- **Alphanumeric OTP**: FA={alpha_res['fa']}, Recall={alpha_res['pos_correct']}/{alpha_res['pos_total']} ({alpha_res['recall']*100:.1f}%)",
        f"- **Raw HTML Emails**: FA={html_res['fa']}, Recall={html_res['pos_correct']}/{html_res['pos_total']} ({html_res['recall']*100:.1f}%)",
        f"- **CodeDrop 100 CodeFixtures**: FA={cd_code_res['fa']}, Recall={cd_code_res['pos_correct']}/{cd_code_res['pos_total']} ({cd_code_res['recall']*100:.1f}%)",
        f"- **CodeDrop 67 ServiceFixtures**: Provider Accuracy={svc_correct}/{len(cd_svc_rows)} ({svc_acc*100:.1f}%)",
    ]
    (REPORTS_DIR / "latest.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    print("\n".join(md))
    if core_all["sample_errors"]:
        print("\n--- Core 257 errors ---")
        for e in core_all["sample_errors"][:15]:
            print(e)
    if ext_neg_res["sample_errors"]:
        print("\n--- Extended Negative FAs ---")
        for e in ext_neg_res["sample_errors"][:10]:
            print(e)
    if alpha_res["sample_errors"]:
        print("\n--- Alphanumeric errors ---")
        for e in alpha_res["sample_errors"][:10]:
            print(e)
    if html_res["sample_errors"]:
        print("\n--- HTML errors ---")
        for e in html_res["sample_errors"][:10]:
            print(e)
    if cd_code_res["sample_errors"]:
        print("\n--- CodeDrop CodeFixtures errors ---")
        for e in cd_code_res["sample_errors"][:10]:
            print(e)
    if svc_errors:
        print("\n--- CodeDrop ServiceFixtures errors ---")
        for e in svc_errors[:10]:
            print(e)


if __name__ == "__main__":
    main()
