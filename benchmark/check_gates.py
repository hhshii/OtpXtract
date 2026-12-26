#!/usr/bin/env python3
"""Check benchmark/reports/latest.json against benchmark/gates.json."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    gates = json.loads((ROOT / "benchmark" / "gates.json").read_text(encoding="utf-8"))["gates"]
    report = json.loads((ROOT / "benchmark" / "reports" / "latest.json").read_text(encoding="utf-8"))
    failures = []

    def check(metric: str, actual: float, limits: dict, name: str) -> None:
        bound = limits[name]
        if not math.isfinite(actual):
            failures.append(f"{metric} must be finite")
        elif name.startswith("max_") and actual > bound:
            failures.append(f"{metric}={actual} > {bound}")
        elif name.startswith("min_") and actual < bound:
            failures.append(f"{metric}={actual} < {bound}")

    core, limits = report["core_257"], gates["core_257"]
    check("core_257.fa", core["overall"]["fa"], limits, "max_fa")
    check("core_257.neg_uncertain", core["overall"]["neg_uncertain"], limits, "max_uncertain_neg")
    for section, key in (("overall", "overall"), ("multilingual", "multilingual"),
                         ("complex_distractor", "distractor"), ("non_zh_en", "non_zh_en")):
        check(f"core_257.{section}.recall", core[section]["recall"], limits, f"min_{key}_recall")

    for suite in ("extended_negatives", "alphanumeric_otp", "email_html", "realworld_messy"):
        data, limits = report[suite], gates[suite]
        negative = suite == "extended_negatives"
        check(f"{suite}.total", data["neg_total" if negative else "total"], limits, "min_samples")
        check(f"{suite}.fa", data["fa"], limits, "max_fa")
        if negative:
            check(f"{suite}.uncertain_rate", data["neg_uncertain_rate"], limits, "max_uncertain_rate")
        else:
            check(f"{suite}.recall", data["recall"], limits, "min_recall")

    codedrop, limits = report["codedrop_compat"], gates["codedrop_compat"]
    check("codedrop.code.fa", codedrop["code"]["fa"], limits, "max_code_fa")
    check("codedrop.code.recall", codedrop["code"]["recall"], limits, "min_code_recall")
    check("codedrop.provider.accuracy", codedrop["provider"]["accuracy"], limits, "min_provider_accuracy")

    budget = gates["model_budget"]
    for key in ("raw_bytes", "gzip_bytes"):
        check(f"model.{key}", report["model"][key], budget, f"max_otpx_{key}")
    perf = report.get("runtimes_perf", {})
    if "typescript" in perf:
        for key in ("ts_code_gzip_bytes", "ts_index_gzip_bytes"):
            check(key, perf["typescript"]["sizes"][key], budget, f"max_{key}")
    for runtime, prefix in (("typescript", "ts"), ("swift", "swift")):
        if runtime in perf:
            key = f"{prefix}_extract_code_p50_us"
            check(key, perf[runtime]["core_257"]["extractCode_us"]["p50"], budget, f"max_{key}")

    if failures:
        print("QUALITY GATES FAILED:")
        for f in failures:
            print("  -", f)
        return 1
    print("ALL QUALITY GATES PASSED!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
