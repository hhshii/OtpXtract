#!/usr/bin/env python3
"""Check benchmark/reports/latest.json against benchmark/gates.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    gates = json.loads((ROOT / "benchmark" / "gates.json").read_text(encoding="utf-8"))["gates"]
    report = json.loads((ROOT / "benchmark" / "reports" / "latest.json").read_text(encoding="utf-8"))
    failures = []

    c = report["core_257"]
    gc = gates["core_257"]
    if c["overall"]["fa"] > gc["max_fa"]:
        failures.append(f"core_257.fa={c['overall']['fa']} > {gc['max_fa']}")
    if c["overall"]["recall"] < gc["min_overall_recall"]:
        failures.append(f"core_257.recall={c['overall']['recall']:.4f} < {gc['min_overall_recall']}")
    if c["multilingual"]["recall"] < gc["min_multilingual_recall"]:
        failures.append(f"core_257.multilingual={c['multilingual']['recall']:.4f} < {gc['min_multilingual_recall']}")
    if c["complex_distractor"]["recall"] < gc["min_distractor_recall"]:
        failures.append(f"core_257.distractor={c['complex_distractor']['recall']:.4f} < {gc['min_distractor_recall']}")
    if c["non_zh_en"]["recall"] < gc["min_non_zh_en_recall"]:
        failures.append(f"core_257.non_zh_en={c['non_zh_en']['recall']:.4f} < {gc['min_non_zh_en_recall']}")
    if c["overall"]["neg_uncertain"] > gc["max_uncertain_neg"]:
        failures.append(f"core_257.neg_uncertain={c['overall']['neg_uncertain']} > {gc['max_uncertain_neg']}")

    en = report["extended_negatives"]
    gen = gates["extended_negatives"]
    if en["neg_total"] < gen["min_samples"]:
        failures.append(f"extended_negatives.total={en['neg_total']} < {gen['min_samples']}")
    if en["fa"] > gen["max_fa"]:
        failures.append(f"extended_negatives.fa={en['fa']} > {gen['max_fa']}")
    if en["neg_uncertain_rate"] > gen["max_uncertain_rate"]:
        failures.append(f"extended_negatives.uncertain_rate={en['neg_uncertain_rate']:.4f} > {gen['max_uncertain_rate']}")

    al = report["alphanumeric_otp"]
    gal = gates["alphanumeric_otp"]
    if al["fa"] > gal["max_fa"]:
        failures.append(f"alphanumeric.fa={al['fa']} > {gal['max_fa']}")
    if al["recall"] < gal["min_recall"]:
        failures.append(f"alphanumeric.recall={al['recall']:.4f} < {gal['min_recall']}")

    ht = report["email_html"]
    ght = gates["email_html"]
    if ht["fa"] > ght["max_fa"]:
        failures.append(f"email_html.fa={ht['fa']} > {ght['max_fa']}")
    if ht["recall"] < ght["min_recall"]:
        failures.append(f"email_html.recall={ht['recall']:.4f} < {ght['min_recall']}")

    cd = report["codedrop_compat"]
    gcd = gates["codedrop_compat"]
    if cd["code"]["fa"] > gcd["max_code_fa"]:
        failures.append(f"codedrop.code.fa={cd['code']['fa']} > {gcd['max_code_fa']}")
    if cd["code"]["recall"] < gcd["min_code_recall"]:
        failures.append(f"codedrop.code.recall={cd['code']['recall']:.4f} < {gcd['min_code_recall']}")
    if cd["provider"]["accuracy"] < gcd["min_provider_accuracy"]:
        failures.append(f"codedrop.provider.acc={cd['provider']['accuracy']:.4f} < {gcd['min_provider_accuracy']}")

    if report["model"]["gzip_bytes"] > gates["model_budget"]["max_otpx_gzip_bytes"]:
        failures.append(f"model.gzip_bytes={report['model']['gzip_bytes']} > {gates['model_budget']['max_otpx_gzip_bytes']}")

    if failures:
        print("QUALITY GATES FAILED:")
        for f in failures:
            print("  -", f)
        return 1
    print("ALL QUALITY GATES PASSED!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
