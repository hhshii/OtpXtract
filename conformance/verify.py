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
    lines = [l for l in proc.stdout.splitlines() if l.strip()]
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

    if args.fuzz > 0:
        ext = create_extractor((ROOT / "model" / "model.otpx").read_bytes())
        fuzz_tasks = generate_fuzz_tasks(args.fuzz)
        ref_outputs = [
            analysis_to_dict(
                ext.analyze(
                    t["text"],
                    Options(
                        allow_bare_code=t["allowBareCode"],
                        alphanumeric=t["alphanumeric"],
                        format=t["format"],
                    ),
                )
            )
            for t in fuzz_tasks
        ]
        got_fuzz, fuzz_ms = run_cli_batch(cmd_argv, fuzz_tasks)
        fuzz_diffs: List[str] = []
        for t, exp, got in zip(fuzz_tasks, ref_outputs, got_fuzz):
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
