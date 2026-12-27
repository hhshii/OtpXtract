# OtpXtract Benchmark Report

- **Model**: `model/model.otpx` (22,224 B raw / **12,891 B gzip**)
- **Engine**: 72 monotonic integer trees, 7,206 AC states, 48 u8 features
- Creating a fresh TypeScript `createCodeExtractor()` and extracting a code for each Core 257 message takes 2.92 µs at p50 and 12.83 µs at p99 after model initialization.
- **TypeScript Bundles**: `otpxtract/code` 52,442 B min (**27,654 B gz**) · `otpxtract` full 74,647 B min (**37,305 B gz**)

## Cross-Solution Comparison

| Solution | Core 257 FA / Recall | 5,159 Neg FA | Alphanum (180) FA / Recall | HTML (120) FA / Recall | Messy (200) FA / Recall | Provider | Core p50 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **OtpXtract (v1.0)** | 0 / 100.0% | 0 | 0 / 100.0% | 0 / 100.0% | 0 / 100.0% | 100.0% | 2.71 µs (TS) |
| `parse-otp-message` (npm) | 138 / 74.3% | 4673 | 79 / 61.0% | 62 / 68.6% | 97 / 33.6% | 6.9% | 14.00 µs (JS) |
| Keyword Regex Baseline | 41 / 28.5% | 1164 | 1 / 0.0% | 17 / 41.4% | 40 / 40.0% | — | 4.21 µs (Py) |
| Naive Digit Regex | 146 / 72.9% | 3863 | 29 / 0.0% | 63 / 58.6% | 137 / 37.3% | — | 0.83 µs (Py) |

## Multi-Runtime Latency (Apple Silicon)

| Runtime | Core 257 `extractCode` p50 / p99 | Core 257 `analyze` p50 / p99 | 5,159 Neg `extractCode` p50 / p99 |
| :--- | ---: | ---: | ---: |
| TypeScript (Bun) | 2.71 / 11.25 µs | 7.42 / 23.83 µs | 1.50 / 4.58 µs |
| Swift (Zero-Foundation) | 1.79 / 7.00 µs | 8.58 / 33.42 µs | 0.83 / 2.17 µs |
| Kotlin (JVM) | 2.17 / 7.46 µs | 7.38 / 32.00 µs | 0.88 / 2.21 µs |
| Python (Pure Stdlib) | 47.83 / 133.79 µs | 97.00 / 324.62 µs | 21.04 / 68.08 µs |

## OtpXtract Slice Breakdown

- **Core 257 Overall**: FA=0, Recall=144/144 (100.0%), UncertainNeg=0
- **Core Multilingual**: Recall=98/98 (100.0%)
- **Core Non-ZH/EN**: Recall=87/87 (100.0%)
- **Core Complex Distractor**: Recall=40/40 (100.0%)
- **Extended Negatives (5,159)**: FA=0, Uncertain=0 (0.00%)
- **Alphanumeric OTP (180)**: FA=0, Recall=100/100 (100.0%)
- **Raw HTML Emails (120)**: FA=0, Recall=70/70 (100.0%)
- **Real-World Messy (200)**: FA=0, Recall=110/110 (100.0%)
- **CodeDrop 100 CodeFixtures**: FA=0, Recall=61/61 (100.0%)
- **CodeDrop 67 ServiceFixtures**: Provider Accuracy=67/67 (100.0%)
