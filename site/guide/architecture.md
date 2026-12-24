# Architecture & `.otpx` Binary Format

OtpXtract follows a **spec-first, data-driven, all-integer decision** architecture:

```text
Input ──► 1. Canon ──► 2. Scan ──► 3. Score ──► 4. Decide
         (1 -> 0/1)   (Zero-Regex)  (u8 + GBDT)  (i32 Logit)
```

## Why Zero Regex and Zero Platform Unicode?

- **Linear-time guarantee**: Eliminating regex prevents ReDoS and cross-dialect incompatibilities (`NSRegularExpression` ICU vs JS RegExp vs Python `re`).
- **Bit-exact cross-language parity**: Platform Unicode versions differ (e.g., Python 3.9 uses Unicode 13.0 while iOS uses 15.x). Freezing all character classes, widths, 68 `Nd` decimal digit blocks, and stateless 1→0/1 de-diacritic case folding inside `model.otpx` guarantees identical canonicalization across every OS and runtime.
- **Exact integer decision path**: Decision trees are invariant to monotonic transforms. Using `u8` width-weighted closeness features (`0..255`), `i16` Q10 leaves (`logit × 1024`), and `i32` accumulation achieves **zero-tolerance bit-exact parity** across Python, TypeScript, Swift, and Kotlin.

## `.otpx` Container (~16.3 KB gzipped)

A PNG-style chunked little-endian container verified by IEEE CRC-32:

| Section | Critical? | Contents |
| :--- | :--- | :--- |
| `CANN` | Critical | Sorted Unicode 15.1 character classes, widths, drop ranges, 68 `Nd` digit starts, linear & single fold tables. |
| `LEXI` | Critical | Pre-canonicalized, globally UTF-8-sorted, prefix-compressed 19-category lexicon (~10 KB gz; runtimes build CSR Aho-Corasick on load in ~1 ms). |
| `FEAT` | Critical | Feature schema contract (`featureCount = 48`, clause window widths). |
| `TREE` | Critical | Preorder quantized monotonic GBDT forest(s) (`featIdx: u8`, `threshold: u8`, `rightOffset: u16` or `leafQ10: i16`). |
| `DECI` | Critical | Calibrated integer Q10 thresholds (`accept`, `acceptAlpha`, `conflict`, `floor`, `minMargin`). |
| `meta` | Ancillary | Optional UTF-8 JSON provenance metadata (safe for older readers to skip). |

See [spec/SPEC.md](https://github.com/hhshii/OtpXtract/blob/main/spec/SPEC.md) and [spec/FORMAT.md](https://github.com/hhshii/OtpXtract/blob/main/spec/FORMAT.md) for the complete normative specifications.
