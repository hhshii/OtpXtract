#!/usr/bin/env python3
"""Run OtpXtract full benchmark suite (internal gates + public cross-baseline comparison).

Outputs:
- benchmark/reports/latest.json
- benchmark/reports/latest.md
"""

from __future__ import annotations

import gzip
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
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
    rw_rows = load_jsonl(CORPUS_DIR / "realworld_messy.jsonl")
    cd_rows = load_jsonl(CORPUS_DIR / "codedrop_compat.jsonl")

    # Core 257 (CodeDrop Build 16 numeric-only corpus: run with alphanumeric=False for exact apples-to-apples)
    core_all = eval_slice(core_rows, otpx_num_pred)
    core_ml = eval_slice([r for r in core_rows if r["category"] == "multilingual_otp"], otpx_num_pred)
    core_dist = eval_slice([r for r in core_rows if r["category"] == "complex_distractor_otp"], otpx_num_pred)
    core_non_zh_en = eval_slice(
        [r for r in core_rows if r["language"] not in ("en", "zh-Hans", "zh-Hant") and r.get("expected_code") is not None],
        otpx_num_pred,
    )

    # Extended negatives (5,159), Alphanumeric (180), HTML (120), Real-world messy (200): all with default alphanumeric=True!
    ext_neg_res = eval_slice(ext_neg_rows, otpx_pred)
    alpha_res = eval_slice(alpha_rows, otpx_pred)
    html_res = eval_slice(html_rows, otpx_pred, default_html=True)
    rw_res = eval_slice(rw_rows, otpx_pred)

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
            from otpxtract.features import compute_vetoes_and_features
            from otpxtract.scanner import scan_candidates, scan_lexicon, scan_webotp
            from otpxtract.structured import extract_provider
            doc = canonicalize(r["message"], ext.model.cann)
            hits = scan_lexicon(doc, ext.model.automaton)
            web = scan_webotp(doc)
            cands = scan_candidates(doc, hits, allow_alphanumeric=False)
            vetoes, _ = compute_vetoes_and_features(
                doc, cands, hits, web,
                same_clause_max_w=ext.model.same_clause_max_width,
                cross_clause_max_w=ext.model.cross_clause_max_width,
            )
            idx = next((i for i, c in enumerate(cands) if c.code == r["selected_code"]), -1)
            got = extract_provider(doc, cands, idx, hits, web, vetoes) if idx >= 0 else None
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
            "realworld_messy": rw_res,
        },
        "naive_regex": {
            "core_257": eval_slice(core_rows, naive_pred),
            "extended_negatives": eval_slice(ext_neg_rows, naive_pred),
            "alphanumeric_otp": eval_slice(alpha_rows, naive_pred),
            "email_html": eval_slice(html_rows, naive_pred, default_html=True),
            "realworld_messy": eval_slice(rw_rows, naive_pred),
        },
        "keyword_regex": {
            "core_257": eval_slice(core_rows, kw_pred),
            "extended_negatives": eval_slice(ext_neg_rows, kw_pred),
            "alphanumeric_otp": eval_slice(alpha_rows, kw_pred),
            "email_html": eval_slice(html_rows, kw_pred, default_html=True),
            "realworld_messy": eval_slice(rw_rows, kw_pred),
        },
    }

    # Optional multi-runtime & external OSS JS benchmark harness (TS/Bun + parse-otp-message + Swift + Kotlin)
    ext_js: Optional[dict] = None
    ts_dist = ROOT / "runtimes" / "typescript" / "dist" / "index.js"
    bun_bin = shutil.which("bun")
    if bun_bin and ts_dist.exists():
        try:
            proc = subprocess.run(
                [bun_bin, "run", str(ROOT / "benchmark" / "runners" / "external_js.mjs")],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                timeout=120,
                check=True,
            )
            ext_js = json.loads(proc.stdout)
        except Exception as exc:
            print(f"[warn] external_js.mjs skipped: {exc}", file=sys.stderr)

    swift_perf: Optional[dict] = None
    swift_bin = ROOT / ".build" / "release" / "otpxtract-cli"
    if swift_bin.exists():
        def _run_swift_bench(corpus_name: str, no_alpha: bool) -> Optional[dict]:
            cmd = [str(swift_bin), "--bench", "--bench-file", str(CORPUS_DIR / corpus_name)]
            if no_alpha:
                cmd.append("--no-alpha")
            p = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=60, check=True)
            m = re.search(
                r"swift_extractCode_us:\s+p50=([\d.]+)\s+p95=([\d.]+)\s+p99=([\d.]+)\s+\|\s+swift_analyze_us:\s+p50=([\d.]+)\s+p95=([\d.]+)\s+p99=([\d.]+)",
                p.stdout,
            )
            if not m:
                return None
            return {
                "extractCode_us": {"p50": float(m.group(1)), "p95": float(m.group(2)), "p99": float(m.group(3))},
                "analyze_us": {"p50": float(m.group(4)), "p95": float(m.group(5)), "p99": float(m.group(6))},
            }
        try:
            c_sw = _run_swift_bench("core_text.jsonl", True)
            n_sw = _run_swift_bench("extended_negatives.jsonl", False)
            if c_sw and n_sw:
                swift_perf = {"core_257": c_sw, "extended_negatives": n_sw}
        except Exception as exc:
            print(f"[warn] swift bench skipped: {exc}", file=sys.stderr)

    kotlin_perf: Optional[dict] = None
    env_kt = os.environ.copy()
    if Path("/opt/homebrew/opt/openjdk/bin").exists():
        env_kt["PATH"] = f"/opt/homebrew/opt/openjdk/bin:{env_kt.get('PATH', '')}"
    kotlinc_bin = shutil.which("kotlinc", path=env_kt["PATH"])
    java_bin = shutil.which("java", path=env_kt["PATH"])
    if kotlinc_bin and java_bin:
        try:
            with tempfile.TemporaryDirectory() as td:
                jar = Path(td) / "otpxtract-kt.jar"
                kt_files = sorted(str(p) for p in (ROOT / "runtimes" / "kotlin" / "src" / "main" / "kotlin" / "dev" / "otpxtract").glob("*.kt"))
                subprocess.run([kotlinc_bin, "-include-runtime", "-d", str(jar), *kt_files], env=env_kt, capture_output=True, check=True, timeout=120)

                def _run_kt_bench(corpus_name: str, no_alpha: bool) -> Optional[dict]:
                    cmd = [java_bin, "-jar", str(jar), "--bench", "--bench-file", str(CORPUS_DIR / corpus_name)]
                    if no_alpha:
                        cmd.append("--no-alpha")
                    p = subprocess.run(cmd, cwd=str(ROOT), env=env_kt, capture_output=True, text=True, timeout=60, check=True)
                    m = re.search(
                        r"kotlin_extractCode_us:\s+p50=([\d.]+)\s+p95=([\d.]+)\s+p99=([\d.]+)\s+\|\s+kotlin_analyze_us:\s+p50=([\d.]+)\s+p95=([\d.]+)\s+p99=([\d.]+)",
                        p.stdout,
                    )
                    if not m:
                        return None
                    return {
                        "extractCode_us": {"p50": float(m.group(1)), "p95": float(m.group(2)), "p99": float(m.group(3))},
                        "analyze_us": {"p50": float(m.group(4)), "p95": float(m.group(5)), "p99": float(m.group(6))},
                    }
                c_kt = _run_kt_bench("core_text.jsonl", True)
                n_kt = _run_kt_bench("extended_negatives.jsonl", False)
                if c_kt and n_kt:
                    kotlin_perf = {"core_257": c_kt, "extended_negatives": n_kt}
        except Exception as exc:
            print(f"[warn] kotlin bench skipped: {exc}", file=sys.stderr)

    # Measure Python extract_code fast-path latency on core_257 + extended_negatives
    def _bench_py_code(rows: List[dict], allow_alpha: bool) -> dict:
        opts_l = Options(alphanumeric=allow_alpha)
        ts = []
        for r in rows:
            t0 = time.perf_counter()
            ext.extract_code(r["message"], opts_l)
            ts.append((time.perf_counter() - t0) * 1e6)
        ts.sort()
        nl = len(ts)
        return {"p50": round(ts[nl // 2], 2), "p95": round(ts[int(nl * 0.95)], 2), "p99": round(ts[int(nl * 0.99)], 2)}

    py_core_code_us = _bench_py_code(core_rows, False)
    py_neg_code_us = _bench_py_code(ext_neg_rows, True)

    runtimes_perf = {
        "python": {
            "core_257": {"extractCode_us": py_core_code_us, "analyze_us": core_all["latency_us"]},
            "extended_negatives": {"extractCode_us": py_neg_code_us, "analyze_us": ext_neg_res["latency_us"]},
        }
    }
    if ext_js:
        runtimes_perf["typescript"] = {
            "runtime": ext_js["runtime"],
            "sizes": ext_js["sizes"],
            "core_257": {
                "extractCode_us": ext_js["otpxtract_ts"]["core_257_extractCode_us"],
                "analyze_us": ext_js["otpxtract_ts"]["core_257_analyze_us"],
            },
            "extended_negatives": {
                "extractCode_us": ext_js["otpxtract_ts"]["extended_negatives_extractCode_us"],
                "analyze_us": ext_js["otpxtract_ts"]["extended_negatives_analyze_us"],
            },
        }
    if swift_perf:
        runtimes_perf["swift"] = swift_perf
    if kotlin_perf:
        runtimes_perf["kotlin"] = kotlin_perf

    baselines_out = {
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
    }
    if ext_js and ext_js.get("parse_otp_message"):
        pom = ext_js["parse_otp_message"]
        baselines_out["parse_otp_message"] = {
            "size": pom.get("size"),
            "core_257": pom["core_257"],
            "extended_negatives": pom["extended_negatives"],
            "alphanumeric_otp": pom["alphanumeric_otp"],
            "email_html": pom["email_html"],
            "realworld_messy": pom["realworld_messy"],
            "codedrop_100": pom["codedrop_100"],
            "codedrop_provider": pom["codedrop_provider"],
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
        "runtimes_perf": runtimes_perf,
        "core_257": {
            "overall": core_all,
            "multilingual": core_ml,
            "complex_distractor": core_dist,
            "non_zh_en": core_non_zh_en,
        },
        "extended_negatives": ext_neg_res,
        "alphanumeric_otp": alpha_res,
        "email_html": html_res,
        "realworld_messy": rw_res,
        "codedrop_compat": {
            "code": cd_code_res,
            "provider": {
                "total": len(cd_svc_rows),
                "correct": svc_correct,
                "accuracy": round(svc_acc, 4),
                "sample_errors": svc_errors,
            },
        },
        "baselines": baselines_out,
    }

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (REPORTS_DIR / "latest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Markdown report
    md = [
        "# OtpXtract Benchmark Report",
        "",
        f"- **Model**: `model/model.otpx` ({len(model_bytes):,} B raw / **{model_gz:,} B gzip**)",
        f"- **Engine**: {ext.model.code_head.tree_count} monotonic integer trees, {ext.model.automaton.num_states:,} AC states, {ext.model.feature_count} u8 features",
    ]
    if "typescript" in runtimes_perf:
        sz = runtimes_perf["typescript"]["sizes"]
        md.append(
            f"- **TypeScript Bundles**: `otpxtract/code` {sz['ts_code_min_bytes']:,} B min (**{sz['ts_code_gzip_bytes']:,} B gz**) · "
            f"`otpxtract` full {sz['ts_index_min_bytes']:,} B min (**{sz['ts_index_gzip_bytes']:,} B gz**)"
        )
    md += [
        "",
        "## Cross-Solution Comparison",
        "",
        "| Solution | Core 257 FA / Recall | 5,159 Neg FA | Alphanum (180) FA / Recall | HTML (120) FA / Recall | Messy (200) FA / Recall | Provider | Core p50 |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    ts_p50 = f"{runtimes_perf['typescript']['core_257']['extractCode_us']['p50']:.2f} µs (TS)" if "typescript" in runtimes_perf else f"{py_core_code_us['p50']:.1f} µs (Py)"
    rows_cmp = [("**OtpXtract (v1.0)**", "otpxtract_python", f"{svc_acc*100:.1f}%", ts_p50)]
    if "parse_otp_message" in baselines_out:
        pom_b = baselines_out["parse_otp_message"]
        rows_cmp.append((
            "`parse-otp-message` (npm)",
            "parse_otp_message",
            f"{pom_b['codedrop_provider']['accuracy']*100:.1f}%",
            f"{pom_b['core_257']['p50_us']:.2f} µs (JS)",
        ))
    rows_cmp.append(("Keyword Regex Baseline", "keyword_regex", "—", f"{baselines_out['keyword_regex']['core_257']['p50_us']:.2f} µs (Py)"))
    rows_cmp.append(("Naive Digit Regex", "naive_regex", "—", f"{baselines_out['naive_regex']['core_257']['p50_us']:.2f} µs (Py)"))

    for label, key, prov_s, lat_s in rows_cmp:
        b = baselines_out[key]
        md.append(
            f"| {label} | {b['core_257']['fa']} / {b['core_257']['recall']*100:.1f}% "
            f"| {b['extended_negatives']['fa']} | {b['alphanumeric_otp']['fa']} / {b['alphanumeric_otp']['recall']*100:.1f}% "
            f"| {b['email_html']['fa']} / {b['email_html']['recall']*100:.1f}% "
            f"| {b['realworld_messy']['fa']} / {b['realworld_messy']['recall']*100:.1f}% | {prov_s} | {lat_s} |"
        )

    md += [
        "",
        "## Multi-Runtime Latency (Apple Silicon)",
        "",
        "| Runtime | Core 257 `extractCode` p50 / p99 | Core 257 `analyze` p50 / p99 | 5,159 Neg `extractCode` p50 / p99 |",
        "| :--- | ---: | ---: | ---: |",
    ]
    for rlabel, rkey in [("TypeScript (Bun)", "typescript"), ("Swift (Zero-Foundation)", "swift"), ("Kotlin (JVM)", "kotlin"), ("Python (Pure Stdlib)", "python")]:
        if rkey in runtimes_perf:
            rp = runtimes_perf[rkey]
            md.append(
                f"| {rlabel} | {rp['core_257']['extractCode_us']['p50']:.2f} / {rp['core_257']['extractCode_us']['p99']:.2f} µs "
                f"| {rp['core_257']['analyze_us']['p50']:.2f} / {rp['core_257']['analyze_us']['p99']:.2f} µs "
                f"| {rp['extended_negatives']['extractCode_us']['p50']:.2f} / {rp['extended_negatives']['extractCode_us']['p99']:.2f} µs |"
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
        f"- **Alphanumeric OTP ({alpha_res['total']})**: FA={alpha_res['fa']}, Recall={alpha_res['pos_correct']}/{alpha_res['pos_total']} ({alpha_res['recall']*100:.1f}%)",
        f"- **Raw HTML Emails ({html_res['total']})**: FA={html_res['fa']}, Recall={html_res['pos_correct']}/{html_res['pos_total']} ({html_res['recall']*100:.1f}%)",
        f"- **Real-World Messy ({rw_res['total']})**: FA={rw_res['fa']}, Recall={rw_res['pos_correct']}/{rw_res['pos_total']} ({rw_res['recall']*100:.1f}%)",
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
