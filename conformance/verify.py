#!/usr/bin/env python3
"""Cross-language bit-exact conformance and differential fuzzing driver.

Compares any runtime CLI (--jsonl mode) against golden.jsonl AND against the Python
reference runtime on random Unicode/SMS/HTML differential fuzz inputs with ZERO tolerance.
"""

from __future__ import annotations

import argparse
import json
import random
import shlex
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "runtimes" / "python"))

from otpxtract import Options, create_extractor
from otpxtract.cli import analysis_to_dict


def run_cli_batch(cmd: List[str], tasks: List[dict]) -> Tuple[List[dict], float]:
    payload = "\n".join(json.dumps(t, ensure_ascii=False) for t in tasks) + "\n"
    t0 = time.perf_counter()
    proc = subprocess.run(
        cmd,
        input=payload,
        text=True,
        capture_output=True,
        cwd=str(ROOT),
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    if proc.returncode != 0:
        raise RuntimeError(f"CLI failed ({proc.returncode}): {' '.join(cmd)}\nSTDERR:\n{proc.stderr}")
    lines = [l for l in proc.stdout.split("\n") if l.strip()]
    if len(lines) != len(tasks):
        raise RuntimeError(f"Expected {len(tasks)} output lines, got {len(lines)}\nSTDERR:\n{proc.stderr}")
    return [json.loads(l) for l in lines], elapsed_ms


def compare_record(tid: str, exp: dict, got: dict) -> List[str]:
    diffs: List[str] = []
    for key in ("decision", "code", "rawCode", "span", "provider", "domain", "expiresIn", "intent", "bestGuess"):
        if exp.get(key) != got.get(key):
            diffs.append(f"{tid}.{key}: expected={exp.get(key)!r} got={got.get(key)!r}")
    ec = exp.get("candidates", [])
    gc = got.get("candidates", [])
    if len(ec) != len(gc):
        diffs.append(f"{tid}.candidates.len: expected={len(ec)} got={len(gc)}")
    else:
        for i, (e1, g1) in enumerate(zip(ec, gc)):
            for ck in ("code", "span", "alpha", "logit", "vetoes", "features"):
                if e1.get(ck) != g1.get(ck):
                    diffs.append(f"{tid}.cand[{i}].{ck}: expected={e1.get(ck)!r} got={g1.get(ck)!r}")
                    break
    return diffs


def check_boundaries(cmd: List[str]) -> None:
    """Check explicit expected codes at input, token, and HTML boundaries."""
    message = "Your verification code is 482910"
    astral = "😀" + message
    nested = "<b>" * 800 + message + "</b>" * 800
    durations = {
        message + ". Valid for 5 minutes. Schedule: " + "5分钟 " * 300: 300,
        message + ". Valid for " + "x" * 65 + " 3 minutes. 30 seconds to resend.": 180,
        message + ". " + "60 seconds to retry. " * 32 + "Valid for 5 minutes.": 300,
    }
    cases = [
        (message.ljust(16381) + "&hellip;", "html", None, "482910", 0),
        (message.ljust(16382) + "&hellip;", "html", None, None, None),
        ("Your verification code" + ":" * 75 + "482910", "text", None, "482910", 0),
        ("Your verification code:\n\n482910", "text", None, None, 0),
        (message, "text", 0, None, None),
        (astral, "text", len(astral), "482910", 0),
        (astral, "text", len(astral) - 1, None, None),
        (nested, "html", None, "482910", 40),
        (nested, "html", 4096, None, None),
        ("<div>" + nested + "</div>", "auto", None, "482910", 40),
        ('<span style="font-weight:bold"><span></span>' + message + '</span>', "html", None, "482910", 40),
        ('<b><strong></b>' + message + '</strong>', "html", None, "482910", 40),
        ('<span style="font-size:' + "9" * 80 + 'px">' + message + '</span>', "html", None, "482910", 60),
        ('<p title="x > 654321">' + message + '</p>', "html", None, "482910", 0),
        ("<script>if(x<y)f()</script>" + message, "html", None, "482910", 0),
        (message.replace("4", "&#52;"), "html", None, "482910", 0),
        (message.replace("4", "&#52x;"), "html", None, None, 0),
        ("Your verification code is 123 456 5 minutes", "text", None, "123456", 0),
        ("Your verification code is 1 2 3 4 5 6 5 minutes", "text", None, "123456", 0),
        ("Your verification code is 12 34 56 10 minutes", "text", None, "123456", 0),
        ("Your verification code is 123 456 789", "text", None, None, None),
        ("Your verification code is 1234-ABCD", "text", None, "1234ABCD", 0),
        ("Your verification code is 1234-1A2B", "text", None, "12341A2B", 0),
        ("Your verification code is 123-AB4", "text", None, "123AB4", 0),
        ("@example.com #482-910 @frame.example.com", "text", None, "482910", 0),
        ("@example.com #482910 @", "text", None, None, 0),
        ("@example.com #482910 @-bad.example", "text", None, None, 0),
        ("@example.com #482910@frame.example.com", "text", None, None, 0),
        ("@example.com #-482910", "text", None, None, 0),
        ("<a>@example.com #482910</a>", "html", None, None, 0),
        ("<p>Your verification code is 48<a>2910</a></p>", "html", None, None, 0),
        ("Your verification code is 𝟜𝟠𝟚𝟡𝟙𝟘", "text", None, "482910", 0),
        (("Code 123456. " * 17), "text", None, None, None),
    ]
    cases.extend((text, "html", None, "482910", 0) for text in durations)
    tasks = [{"text": text, "format": fmt, "maxLength": limit} for text, fmt, limit, _, _ in cases]
    outputs, _ = run_cli_batch(cmd, tasks)
    ext = create_extractor()
    for i, (case, output) in enumerate(zip(cases, outputs)):
        text, fmt, limit, expected, prominence = case
        opts = Options(format=fmt, max_length=limit)
        analysis = ext.analyze(text, opts)
        actual = analysis.result.code if analysis.result else None
        if actual != expected or ext.extract_code(text, opts) != expected or ext.extract(text, opts) != analysis.result:
            raise AssertionError(f"case {i}: inconsistent extraction APIs")
        if text in durations and output.get("expiresIn") != durations[text]:
            raise AssertionError(f"case {i}: incorrect expiry")
        features = analysis.candidates[0].features if analysis.candidates else None
        if (features[45] if features else None) != prominence:
            raise AssertionError(f"case {i}: incorrect HTML prominence")
        diffs = compare_record(f"boundary-{i}", analysis_to_dict(analysis), output)
        if diffs:
            raise AssertionError("\n".join(diffs))


def generate_fuzz_tasks(count: int, seed: int = 20261225) -> List[dict]:
    rng = random.Random(seed)
    fragments = [
        "Your verification code is ", "【星河银行】验证码：", "GİRİŞ KODUNUZ: ",
        "رمز التحقق ", "รหัส OTP คือ ", "Ваш код подтверждения: ",
        "Order #", "Card ending in ", "Use code ", " for 20% off",
        "Send OTP to ", "expires in 5 minutes", "5分钟内有效", "请勿泄露",
        " or ", ", ", "\n", " ", " : ", " - ", "（登录验证码）",
        "<b>", "</b>", "<div>", "</div>", "&nbsp;", "&eacute;",
        "\u200b", "\u200e", "\u200f", "\u0301", "\u0307", "İ", "ı", "é", "É",
        "https://demo.example/verify?code=", "@auth.demo.example #",
        "A7K9M2", "4F8B-2C1A", "SAVE20", "CA1832", "123456", "123-456", "12 34 56",
        "０１４２７５", "٠١٤٢٧٥", "๘๑๙๘๘๑", "95555", "2026-12-25", "$1200",
    ]
    tasks = []
    for i in range(count):
        k = rng.randint(1, 7)
        text = "".join(rng.choice(fragments) for _ in range(k))
        is_html = "<b>" in text or "<div>" in text
        tasks.append({
            "id": f"fuzz-{i:05d}",
            "text": text,
            "format": "html" if is_html else "text",
            "allowBareCode": rng.random() < 0.1,
            "alphanumeric": rng.random() < 0.7,
        })
    return tasks


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", required=True, help="Runtime display name")
    parser.add_argument("--cmd", required=True, help="Command string to launch runtime CLI in --jsonl mode")
    parser.add_argument("--fuzz", type=int, default=2000, help="Number of differential fuzz inputs")
    args = parser.parse_args()
    cmd_argv = shlex.split(args.cmd)

    vectors_path = ROOT / "conformance" / "vectors" / "golden.jsonl"
    vectors = [json.loads(l) for l in vectors_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    tasks = [v["input"] for v in vectors]
    # The threshold path may exit early, including on exact equality.
    head = create_extractor().model.code_head
    for vector in vectors:
        for c in vector["expected"]["candidates"]:
            if c["vetoes"]:
                continue
            score = c["logit"]
            if not head.meets_threshold(c["features"], score) or head.meets_threshold(c["features"], score + 1):
                raise AssertionError(f"{vector['id']}: incorrect early threshold decision")

    got_list, golden_ms = run_cli_batch(cmd_argv, tasks)
    mismatches: List[str] = []
    for v, got in zip(vectors, got_list):
        diffs = compare_record(v["id"], v["expected"], got)
        if diffs:
            mismatches.extend(diffs)
            if len(mismatches) >= 20:
                break

    if mismatches:
        print(f"[{args.name}] GOLDEN CONFORMANCE FAILED ({len(mismatches)}+ diffs):")
        for m in mismatches[:20]:
            print("  -", m)
        return 1

    print(f"[{args.name}] GOLDEN CONFORMANCE PASSED: {len(vectors)}/{len(vectors)} bit-exact ({golden_ms:.1f} ms)")

    check_boundaries(cmd_argv)
    if args.fuzz > 0:
        ext = create_extractor((ROOT / "model" / "model.otpx").read_bytes())
        fuzz_tasks = generate_fuzz_tasks(args.fuzz)
        got_fuzz, fuzz_ms = run_cli_batch(cmd_argv, fuzz_tasks)
        fuzz_diffs: List[str] = []
        for t, got in zip(fuzz_tasks, got_fuzz):
            opts = Options(allow_bare_code=t["allowBareCode"], alphanumeric=t["alphanumeric"], format=t["format"])
            exp = analysis_to_dict(ext.analyze(t["text"], opts))
            if ext.extract_code(t["text"], opts) != exp["code"]:
                raise AssertionError(f"{t['id']}: fast extraction disagrees with analysis")
            diffs = compare_record(t["id"], exp, got)
            if diffs:
                fuzz_diffs.extend(diffs)
                if len(fuzz_diffs) >= 20:
                    break
        if fuzz_diffs:
            print(f"[{args.name}] DIFFERENTIAL FUZZ FAILED ({len(fuzz_diffs)}+ diffs):")
            for m in fuzz_diffs[:20]:
                print("  -", m)
            return 1
        print(f"[{args.name}] DIFFERENTIAL FUZZ PASSED: {args.fuzz}/{args.fuzz} bit-exact ({fuzz_ms:.1f} ms)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
