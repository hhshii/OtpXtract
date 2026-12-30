# How it works {#architecture}

A single payment SMS often contains a card suffix, an amount, a code, and a timeout. OtpXtract uses a single-pass deterministic pipeline — no regex engine, no platform Unicode APIs, and no floating-point divergence across runtimes.

## Extraction pipeline {#pipeline}

```text
Input (text / raw HTML)
  │
  ├─ 1. Canonicalize     Streaming HTML strip (skips script/style/hidden, keeps layout hints)
  │                      + bundled Unicode 15.1 table (68 digit scripts -> ASCII)
  │
  ├─ 2. Scan & Veto      Find 4-8 digit & 5-8 alphanum candidates + Aho-Corasick lexicon match
  │                      + deterministic vetoes (URLs, phones, dates, amounts, order/card refs)
  │
  ├─ 3. Score            48 integer features -> 72-tree monotonic GBDT
  │                      -> fixed-point Q10 integer logit (scaled by 1024)
  │
  └─ 4. Decide           WebOTP check, accept/uncertain thresholds, margin & multi-code conflict
                         -> accept | uncertain | reject
```

Because every stage uses embedded tables and integer arithmetic, TypeScript, Swift, Python, and Kotlin produce bit-exact identical outputs regardless of OS or Unicode version. Inspect candidate scores and veto reasons with [`analyze`](./api#analysis).

## `.otpx` binary format {#model}

All four SDKs embed the same little-endian binary model (`21.7 KiB` raw, `12.6 KiB` gzipped), verified with CRC-32:

| Section | Contents |
| --- | --- |
| `CANN` | Compact Unicode 15.1 canonicalization and 68-script decimal mapping tables |
| `LEXI` | Compiled UTF-8 Aho-Corasick automaton for 30+ language OTP and negative keywords |
| `FEAT` | Schema for the 48 integer context and HTML layout features |
| `TREE` | Quantized 72-tree monotonic GBDT ensemble |
| `DECI` | Fixed-point Q10 thresholds and margin parameters |
| `meta` | Optional build provenance metadata |

[Runtime specification](https://github.com/hhshii/OtpXtract/blob/main/spec/SPEC.md) · [Binary format](https://github.com/hhshii/OtpXtract/blob/main/spec/FORMAT.md) · [Benchmarks](../benchmark)
