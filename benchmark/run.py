#!/usr/bin/env python3
"""Run OtpXtract full benchmark suite (internal gates + cross-baseline & multi-runtime latency)."""

from __future__ import annotations

import gzip, json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "runtimes/python"))
sys.path.insert(0, str(ROOT / "benchmark/runners"))

from otpxtract import Options, create_extractor
from regex_baseline import extract_keyword_regex, extract_naive_regex

CORPUS_DIR, REPORTS_DIR = ROOT / "benchmark/corpus", ROOT / "benchmark/reports"


def load_jsonl(path: Path) -> List[dict]:
    return [json.loads(l) for l in path.read_text("utf-8").splitlines() if l.strip()]


def pct_stats(xs: List[float]) -> dict:
    xs.sort(); n = len(xs)
    if not n: return {"p50": 0.0, "p95": 0.0, "p99": 0.0}
    return {"p50": round(xs[n // 2], 2), "p95": round(xs[min(n - 1, int(n * 0.95))], 2), "p99": round(xs[min(n - 1, int(n * 0.99))], 2)}


def eval_slice(rows: List[dict], predict_fn: Callable[[str, bool], Tuple[Optional[str], str]], default_html: bool = False) -> dict:
    pos_t = pos_ok = pos_unc = neg_t = neg_fa = neg_unc = wrong_fa = 0
    errors: List[dict] = []; lats: List[float] = []
    for r in rows:
        msg, exp, is_html = r["message"], r.get("expected_code"), default_html or r.get("format") == "html"
        t0 = time.perf_counter(); pred, dec = predict_fn(msg, is_html); lats.append((time.perf_counter() - t0) * 1e6)
        if exp is not None:
            pos_t += 1
            if pred == exp: pos_ok += 1
            else:
                if pred is not None: wrong_fa += 1
                elif dec == "uncertain": pos_unc += 1
                if len(errors) < 30:
                    errors.append({"id": r["id"], "lang": r.get("language", ""), "subcat": r.get("subcategory", ""),
                                   "expected": exp, "predicted": pred, "decision": dec, "message": msg[:160]})
        else:
            neg_t += 1
            if pred is not None:
                neg_fa += 1
                if len(errors) < 30:
                    errors.append({"id": r["id"], "lang": r.get("language", ""), "subcat": r.get("subcategory", ""),
                                   "expected": None, "predicted": pred, "decision": dec, "message": msg[:160]})
            elif dec == "uncertain": neg_unc += 1
    return {
        "total": len(rows), "pos_total": pos_t, "pos_correct": pos_ok, "recall": (pos_ok / pos_t) if pos_t else 1.0,
        "pos_uncertain": pos_unc, "neg_total": neg_t, "fa": neg_fa + wrong_fa, "neg_fa": neg_fa,
        "wrong_code_fa": wrong_fa, "neg_uncertain": neg_unc, "neg_uncertain_rate": (neg_unc / neg_t) if neg_t else 0.0,
        "latency_us": pct_stats(lats), "sample_errors": errors,
    }


def bench_native(command: List[str], env: Optional[Dict[str, str]] = None) -> dict:
    timings = {}
    for suite, corpus in (("core_257", "core_text.jsonl"), ("extended_negatives", "extended_negatives.jsonl")):
        args = [*command, "--bench", "--bench-file", str(CORPUS_DIR / corpus)] + (["--no-alpha"] if suite == "core_257" else [])
        out = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True, timeout=60, check=True).stdout
        timings[suite] = {}
        for key in ("extractCode_us", "analyze_us"):
            m = re.search(key + r":\s+p50=([\d.]+)\s+p95=([\d.]+)\s+p99=([\d.]+)", out)
            if not m: raise ValueError(f"Missing {key} for {suite}")
            timings[suite][key] = dict(zip(("p50", "p95", "p99"), map(float, m.groups())))
    return timings


def main() -> None:
    model_bytes = (ROOT / "model/model.otpx").read_bytes()
    model_gz = len(gzip.compress(model_bytes, compresslevel=9))
    t_init = time.perf_counter(); ext = create_extractor(model_bytes); init_ms = (time.perf_counter() - t_init) * 1000.0

    def otpx_pred(msg: str, is_html: bool, alpha: Optional[bool] = None) -> Tuple[Optional[str], str]:
        a = ext.analyze(msg, Options(alphanumeric=alpha, format="html" if is_html else "text"))
        return (a.result.code if a.result else None, a.decision)

    otpx_num = lambda m, h: otpx_pred(m, h, False)
    naive_pred = lambda m, h: ((c := extract_naive_regex(m, h)), "accept" if c else "reject")
    kw_pred = lambda m, h: ((c := extract_keyword_regex(m, h)), "accept" if c else "reject")

    core_rows = load_jsonl(CORPUS_DIR / "core_text.jsonl")
    ext_neg_rows = load_jsonl(CORPUS_DIR / "extended_negatives.jsonl")
    alpha_rows = load_jsonl(CORPUS_DIR / "alphanumeric_otp.jsonl")
    html_rows = load_jsonl(CORPUS_DIR / "email_html.jsonl")
    rw_rows = load_jsonl(CORPUS_DIR / "realworld_messy.jsonl")
    cd_rows = load_jsonl(CORPUS_DIR / "codedrop_compat.jsonl")

    core_all = eval_slice(core_rows, otpx_num)
    core_ml = eval_slice([r for r in core_rows if r["category"] == "multilingual_otp"], otpx_num)
    core_dist = eval_slice([r for r in core_rows if r["category"] == "complex_distractor_otp"], otpx_num)
    core_non_zh_en = eval_slice([r for r in core_rows if r["language"] not in ("en", "zh-Hans", "zh-Hant") and r.get("expected_code") is not None], otpx_num)
    ext_neg_res = eval_slice(ext_neg_rows, otpx_pred)
    alpha_res = eval_slice(alpha_rows, otpx_pred)
    html_res = eval_slice(html_rows, otpx_pred, True)
    rw_res = eval_slice(rw_rows, otpx_pred)
    cd_code_res = eval_slice([r for r in cd_rows if r["suite"] == "code"], otpx_pred)

    from otpxtract.canon import canonicalize
    from otpxtract.features import compute_vetoes_and_features
    from otpxtract.scanner import scan_candidates, scan_lexicon, scan_webotp
    from otpxtract.structured import extract_provider

    cd_svc_rows = [r for r in cd_rows if r["suite"] in ("service", "service_selected")]
    svc_correct, svc_errors = 0, []
    for r in cd_svc_rows:
        if r["suite"] == "service":
            res = ext.extract(r["message"]); got = res.provider if res else None
        else:
            doc = canonicalize(r["message"], ext.model.cann)
            hits = scan_lexicon(doc, ext.model.automaton)
            cands = scan_candidates(doc, hits, allow_alphanumeric=False)
            web = scan_webotp(doc, cands)
            vetoes, _ = compute_vetoes_and_features(doc, cands, hits, web, ext.model.same_clause_max_width, ext.model.cross_clause_max_width)
            idx = next((i for i, c in enumerate(cands) if c.code == r["selected_code"]), -1)
            got = extract_provider(doc, cands, idx, hits, web, vetoes) if idx >= 0 else None
        if got == r["expected_provider"]: svc_correct += 1
        elif len(svc_errors) < 20:
            svc_errors.append({"id": r["id"], "name": r["name"], "expected": r["expected_provider"], "got": got, "message": r["message"][:120]})
    svc_acc = svc_correct / len(cd_svc_rows) if cd_svc_rows else 1.0

    slice_defs = [("core_257", core_rows, False), ("extended_negatives", ext_neg_rows, False),
                  ("alphanumeric_otp", alpha_rows, False), ("email_html", html_rows, True), ("realworld_messy", rw_rows, False)]
    baselines = {
        "otpxtract_python": {"core_257": core_all, "extended_negatives": ext_neg_res, "alphanumeric_otp": alpha_res, "email_html": html_res, "realworld_messy": rw_res},
        "naive_regex": {name: eval_slice(rows, naive_pred, is_h) for name, rows, is_h in slice_defs},
        "keyword_regex": {name: eval_slice(rows, kw_pred, is_h) for name, rows, is_h in slice_defs},
    }

    ext_js = swift_perf = kotlin_perf = None
    bun_bin = shutil.which("bun")
    if bun_bin and (ROOT / "runtimes/typescript/dist/index.js").exists():
        try:
            ext_js = json.loads(subprocess.run([bun_bin, "run", str(ROOT / "benchmark/runners/external_js.mjs")], cwd=ROOT, capture_output=True, text=True, timeout=120, check=True).stdout)
        except Exception as exc: print(f"[warn] external_js.mjs skipped: {exc}", file=sys.stderr)
    swift_bin = ROOT / ".build/release/otpxtract-cli"
    if swift_bin.exists():
        try: swift_perf = bench_native([str(swift_bin)])
        except Exception as exc: print(f"[warn] swift bench skipped: {exc}", file=sys.stderr)
    env_kt = os.environ.copy()
    if Path("/opt/homebrew/opt/openjdk/bin").exists(): env_kt["PATH"] = f"/opt/homebrew/opt/openjdk/bin:{env_kt.get('PATH', '')}"
    kotlinc_bin, java_bin = shutil.which("kotlinc", path=env_kt["PATH"]), shutil.which("java", path=env_kt["PATH"])
    if kotlinc_bin and java_bin:
        try:
            with tempfile.TemporaryDirectory() as td:
                jar = Path(td) / "otpxtract-kt.jar"
                kt_files = sorted(str(p) for p in (ROOT / "runtimes/kotlin/src/main/kotlin/dev/otpxtract").glob("*.kt"))
                subprocess.run([kotlinc_bin, "-include-runtime", "-d", str(jar), *kt_files], env=env_kt, capture_output=True, check=True, timeout=120)
                kotlin_perf = bench_native([java_bin, "-jar", str(jar)], env_kt)
        except Exception as exc: print(f"[warn] kotlin bench skipped: {exc}", file=sys.stderr)

    def bench_py_code(rows: List[dict], alpha: bool) -> dict:
        opts = Options(alphanumeric=alpha); ts = []
        for r in rows: t0 = time.perf_counter(); ext.extract_code(r["message"], opts); ts.append((time.perf_counter() - t0) * 1e6)
        return pct_stats(ts)

    py_core_code_us = bench_py_code(core_rows, False)
    runtimes_perf: Dict[str, dict] = {
        "python": {"core_257": {"extractCode_us": py_core_code_us, "analyze_us": core_all["latency_us"]},
                   "extended_negatives": {"extractCode_us": bench_py_code(ext_neg_rows, True), "analyze_us": ext_neg_res["latency_us"]}}
    }
    if ext_js:
        ts = ext_js["otpxtract_ts"]
        runtimes_perf["typescript"] = {
            "runtime": ext_js["runtime"], "sizes": ext_js["sizes"],
            "core_257": {"extractCode_us": ts["core_257_extractCode_us"], "createAndExtract_us": ts["core_257_createAndExtract_us"], "analyze_us": ts["core_257_analyze_us"]},
            "extended_negatives": {"extractCode_us": ts["extended_negatives_extractCode_us"], "analyze_us": ts["extended_negatives_analyze_us"]},
        }
    if swift_perf: runtimes_perf["swift"] = swift_perf
    if kotlin_perf: runtimes_perf["kotlin"] = kotlin_perf

    baselines_out = {
        name: {sl: {"fa": v["fa"], "recall": round(v["recall"], 4), "pos_correct": v["pos_correct"], "pos_total": v["pos_total"],
                    "neg_total": v["neg_total"], "p50_us": v["latency_us"]["p50"], "p99_us": v["latency_us"]["p99"]}
               for sl, v in slices.items()} for name, slices in baselines.items()
    }
    if ext_js and ext_js.get("parse_otp_message"):
        pom = ext_js["parse_otp_message"]
        baselines_out["parse_otp_message"] = {k: pom.get(k) for k in ("size", "core_257", "extended_negatives", "alphanumeric_otp", "email_html", "realworld_messy", "codedrop_100", "codedrop_provider")}

    report = {
        "model": {"raw_bytes": len(model_bytes), "gzip_bytes": model_gz, "python_init_ms": round(init_ms, 2),
                  "trees": ext.model.code_head.tree_count, "ac_states": ext.model.automaton.num_states, "features": ext.model.feature_count},
        "runtimes_perf": runtimes_perf,
        "core_257": {"overall": core_all, "multilingual": core_ml, "complex_distractor": core_dist, "non_zh_en": core_non_zh_en},
        "extended_negatives": ext_neg_res, "alphanumeric_otp": alpha_res, "email_html": html_res, "realworld_messy": rw_res,
        "codedrop_compat": {"code": cd_code_res, "provider": {"total": len(cd_svc_rows), "correct": svc_correct, "accuracy": round(svc_acc, 4), "sample_errors": svc_errors}},
        "baselines": baselines_out,
    }
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (REPORTS_DIR / "latest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    md = [
        "# OtpXtract Benchmark Report", "",
        f"- **Model**: `model/model.otpx` ({len(model_bytes):,} B raw / **{model_gz:,} B gzip**)",
        f"- **Engine**: {ext.model.code_head.tree_count} monotonic integer trees, {ext.model.automaton.num_states:,} AC states, {ext.model.feature_count} u8 features",
    ]
    if "typescript" in runtimes_perf:
        sz = runtimes_perf["typescript"]["sizes"]; fac = runtimes_perf["typescript"]["core_257"]["createAndExtract_us"]
        md += [
            f"- Creating a fresh TypeScript `createCodeExtractor()` and extracting a code for each Core 257 message takes {fac['p50']:.2f} µs at p50 and {fac['p99']:.2f} µs at p99 after model initialization.",
            f"- **TypeScript Bundles**: `otpxtract/code` {sz['ts_code_min_bytes']:,} B min (**{sz['ts_code_gzip_bytes']:,} B gz**) · `otpxtract` full {sz['ts_index_min_bytes']:,} B min (**{sz['ts_index_gzip_bytes']:,} B gz**)",
        ]
    md += [
        "", "## Cross-Solution Comparison", "",
        "| Solution | Core 257 FA / Recall | 5,159 Neg FA | Alphanum (180) FA / Recall | HTML (120) FA / Recall | Messy (200) FA / Recall | Provider | Core p50 |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    ts_p50 = f"{runtimes_perf['typescript']['core_257']['extractCode_us']['p50']:.2f} µs (TS)" if "typescript" in runtimes_perf else f"{py_core_code_us['p50']:.1f} µs (Py)"
    rows_cmp = [("**OtpXtract (v1.0)**", "otpxtract_python", f"{svc_acc*100:.1f}%", ts_p50)]
    if "parse_otp_message" in baselines_out:
        pb = baselines_out["parse_otp_message"]
        rows_cmp.append(("`parse-otp-message` (npm)", "parse_otp_message", f"{pb['codedrop_provider']['accuracy']*100:.1f}%", f"{pb['core_257']['p50_us']:.2f} µs (JS)"))
    rows_cmp += [
        ("Keyword Regex Baseline", "keyword_regex", "—", f"{baselines_out['keyword_regex']['core_257']['p50_us']:.2f} µs (Py)"),
        ("Naive Digit Regex", "naive_regex", "—", f"{baselines_out['naive_regex']['core_257']['p50_us']:.2f} µs (Py)"),
    ]
    for label, key, prov_s, lat_s in rows_cmp:
        b = baselines_out[key]
        md.append(f"| {label} | {b['core_257']['fa']} / {b['core_257']['recall']*100:.1f}% | {b['extended_negatives']['fa']} | {b['alphanumeric_otp']['fa']} / {b['alphanumeric_otp']['recall']*100:.1f}% | {b['email_html']['fa']} / {b['email_html']['recall']*100:.1f}% | {b['realworld_messy']['fa']} / {b['realworld_messy']['recall']*100:.1f}% | {prov_s} | {lat_s} |")

    md += ["", "## Multi-Runtime Latency (Apple Silicon)", "",
           "| Runtime | Core 257 `extractCode` p50 / p99 | Core 257 `analyze` p50 / p99 | 5,159 Neg `extractCode` p50 / p99 |",
           "| :--- | ---: | ---: | ---: |"]
    for lbl, rk in (("TypeScript (Bun)", "typescript"), ("Swift (Zero-Foundation)", "swift"), ("Kotlin (JVM)", "kotlin"), ("Python (Pure Stdlib)", "python")):
        if rk in runtimes_perf:
            rp = runtimes_perf[rk]
            md.append(f"| {lbl} | {rp['core_257']['extractCode_us']['p50']:.2f} / {rp['core_257']['extractCode_us']['p99']:.2f} µs | {rp['core_257']['analyze_us']['p50']:.2f} / {rp['core_257']['analyze_us']['p99']:.2f} µs | {rp['extended_negatives']['extractCode_us']['p50']:.2f} / {rp['extended_negatives']['extractCode_us']['p99']:.2f} µs |")

    md += [
        "", "## OtpXtract Slice Breakdown", "",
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
    for lbl, errs in (("Core 257", core_all["sample_errors"]), ("Extended Negative FAs", ext_neg_res["sample_errors"]),
                      ("Alphanumeric", alpha_res["sample_errors"]), ("HTML", html_res["sample_errors"]),
                      ("CodeDrop CodeFixtures", cd_code_res["sample_errors"]), ("CodeDrop ServiceFixtures", svc_errors)):
        if errs:
            print(f"\n--- {lbl} errors ---")
            for e in errs[:10]: print(e)


if __name__ == "__main__":
    main()
