# How it works & `.otpx` format

Every message passes through the same four-stage integer pipeline:

```text
Input ──► 1. Canon ──► 2. Scan ──► 3. Score ──► 4. Decide
         (1 -> 0/1)   (No regex)   (u8 + GBDT)  (i32 logit)
```

## Why no regex, no platform Unicode, and no floats in scoring?

- **Predictable linear speed**: Regex engines vary across platforms (ICU `NSRegularExpression`, JS RegExp, Python `re`) and can backtrack badly on hostile email HTML. Hand-written state machines handle candidate scanning, WebOTP lines, HTML tokenization, and expiry parsing in a single linear pass — tracking HTML style bits incrementally per tag and caching clause boundaries so even deeply nested markup or long timestamp-heavy emails stay O(n).
- **No cross-OS drift**: Python 3.9 ships Unicode 13.0, while iOS ships 15.x. Calling `.lowercased()` or `Character.isNumber` produces subtle differences across devices. Freezing the Unicode 15.1 classes, widths, 68 `Nd` digit blocks, and stateless 1→0/1 de-diacritic folding inside `model.otpx` keeps every runtime locked together. On load, TypeScript, Swift, and Kotlin expand these tables into shared 256-scalar pages for O(1) lookup, while Python uses precomputed ASCII tables and a bounded scalar cache.
- **All-integer decision path**: Decision trees only care about order, not floating-point precision. Mapping distances to `u8` closeness (`0..255`), quantizing leaves to `i16` Q10 (`logit * 1024`), and summing in `i32` avoids floating-point rounding drift completely. Fast paths exit early on inputs with no digits or once remaining trees cannot cross the threshold, while `analyze` keeps exact logits for every candidate.

## `.otpx` container (~12.6 KB gzipped / 21.7 KB raw)

A compact PNG-style chunked little-endian binary verified with IEEE CRC-32. Uppercase chunk names are required; lowercase chunks can be skipped by older readers.

| Chunk | Required | What's inside |
| :--- | :--- | :--- |
| `CANN` | Yes | Delta + ULEB128/SLEB128 compressed Unicode 15.1 classes, widths, drop ranges, 68 `Nd` digit starts, and case/diacritic fold tables (~1.5 KB gz). |
| `LEXI` | Yes | Pre-canonicalized, globally UTF-8-sorted, prefix-compressed 19-category lexicon (1,620 entries, ~9.0 KB gz). Runtimes build a CSR Aho-Corasick automaton on load. |
| `FEAT` | Yes | Feature contract (`featureCount = 48`, clause and cross-clause window widths). |
| `TREE` | Yes | Compact 3-byte preorder quantized monotonic GBDT forest (72 trees, `featIdx: u8`, `threshold: u8`, `rightU8: u8` or `0xFF + leafQ10: i16`). |
| `DECI` | Yes | Holdout-calibrated integer Q10 thresholds (`accept`, `acceptAlpha`, `conflict`, `floor`, `minMargin`). |
| `meta` | Optional | UTF-8 JSON provenance info (safe for older readers to skip). |

Full normative specs live in [spec/SPEC.md](https://github.com/hhshii/OtpXtract/blob/main/spec/SPEC.md) and [spec/FORMAT.md](https://github.com/hhshii/OtpXtract/blob/main/spec/FORMAT.md).
