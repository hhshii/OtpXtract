#!/usr/bin/env python3
"""OtpXtract CLI and JSONL conformance driver."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .engine import Options, create_extractor


def analysis_to_dict(a) -> dict:
    return {
        "decision": a.decision,
        "code": a.result.code if a.result else None,
        "rawCode": a.result.raw_code if a.result else None,
        "span": [a.result.span.start, a.result.span.end] if a.result else None,
        "provider": a.result.provider if a.result else None,
        "domain": a.result.domain if a.result else None,
        "expiresIn": a.result.expires_in if a.result else None,
        "intent": a.result.intent if a.result else None,
        "bestGuess": a.best_guess,
        "candidates": [
            {
                "code": c.code,
                "span": [c.span.start, c.span.end],
                "alpha": c.is_alphanumeric,
                "logit": c.logit,
                "vetoes": c.vetoes,
                "features": list(c.features),
            }
            for c in a.candidates
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="OtpXtract Python CLI")
    parser.add_argument("--jsonl", action="store_true", help="Read JSONL tasks from stdin and emit JSONL")
    parser.add_argument("--model", type=Path, default=None, help="Path to .otpx model file")
    parser.add_argument("--html", action="store_true", help="Treat input as HTML")
    parser.add_argument("text", nargs="?", default=None, help="Single text to extract")
    args = parser.parse_args()

    ext = create_extractor(args.model.read_bytes() if args.model else None)

    if args.jsonl:
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            opts = Options(
                allow_bare_code=bool(item.get("allowBareCode", False)),
                alphanumeric=item.get("alphanumeric", None),
                max_length=item.get("maxLength"),
                format=item.get("format", "text"),
            )
            a = ext.analyze(item["text"], opts)
            print(json.dumps(analysis_to_dict(a), ensure_ascii=False))
        return

    text = args.text if args.text is not None else sys.stdin.read()
    opts = Options(format="html" if args.html else "text")
    a = ext.analyze(text, opts)
    print(json.dumps(analysis_to_dict(a), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
