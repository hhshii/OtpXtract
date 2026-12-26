# OtpXtract Benchmark Report

- **Model**: `model/model.otpx` (22,224 B raw / **12,891 B gzip**)
- **Engine**: 72 monotonic integer trees, 10,836 AC states, 48 u8 features
- Creating a fresh TypeScript `createCodeExtractor()` and extracting a code for each Core 257 message takes 2.92 µs at p50 and 13.75 µs at p99 after model initialization.
- **TypeScript Bundles**: `otpxtract/code` 48,782 B min (**25,718 B gz**) · `otpxtract` full 72,408 B min (**35,444 B gz**)

## Cross-Solution Comparison

| Solution | Core 257 FA / Recall | 5,159 Neg FA | Alphanum (180) FA / Recall | HTML (120) FA / Recall | Messy (200) FA / Recall | Provider | Core p50 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **OtpXtract (v1.0)** | 0 / 100.0% | 0 | 0 / 100.0% | 0 / 100.0% | 0 / 100.0% | 100.0% | 3.38 µs (TS) |
| `parse-otp-message` (npm) | 138 / 74.3% | 4673 | 79 / 61.0% | 62 / 68.6% | 97 / 33.6% | 6.9% | 13.71 µs (JS) |
| Keyword Regex Baseline | 41 / 28.5% | 1164 | 1 / 0.0% | 17 / 41.4% | 40 / 40.0% | — | 4.33 µs (Py) |
| Naive Digit Regex | 146 / 72.9% | 3863 | 29 / 0.0% | 63 / 58.6% | 137 / 37.3% | — | 0.83 µs (Py) |

## Multi-Runtime Latency (Apple Silicon)

| Runtime | Core 257 `extractCode` p50 / p99 | Core 257 `analyze` p50 / p99 | 5,159 Neg `extractCode` p50 / p99 |
| :--- | ---: | ---: | ---: |
| TypeScript (Bun) | 3.38 / 14.58 µs | 6.71 / 21.71 µs | 1.33 / 6.17 µs |
| Swift (Zero-Foundation) | 4.00 / 11.00 µs | 10.00 / 32.00 µs | 2.00 / 6.00 µs |
| Kotlin (JVM) | 4.67 / 19.83 µs | 8.38 / 30.83 µs | 1.38 / 3.42 µs |
| Python (Pure Stdlib) | 74.62 / 237.92 µs | 125.46 / 317.04 µs | 27.58 / 131.92 µs |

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
