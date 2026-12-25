# OtpXtract Benchmark Report

- **Model**: `model/model.otpx` (21,984 B raw / **12,643 B gzip**)
- **Engine**: 72 monotonic integer trees, 10,788 AC states, 48 u8 features
- **TypeScript Bundles**: `otpxtract/code` 52,323 B min (**25,749 B gz**) · `otpxtract` full 75,823 B min (**35,890 B gz**)

## Cross-Solution Comparison

| Solution | Core 257 FA / Recall | 5,159 Neg FA | Alphanum (180) FA / Recall | HTML (120) FA / Recall | Messy (200) FA / Recall | Provider | Core p50 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **OtpXtract (v1.0)** | 0 / 97.9% | 0 | 0 / 100.0% | 0 / 100.0% | 0 / 100.0% | 95.5% | 4.96 µs (TS) |
| `parse-otp-message` (npm) | 138 / 74.3% | 4673 | 79 / 61.0% | 62 / 68.6% | 97 / 33.6% | 6.9% | 13.83 µs (JS) |
| Keyword Regex Baseline | 41 / 28.5% | 1164 | 1 / 0.0% | 17 / 41.4% | 40 / 40.0% | — | 4.08 µs (Py) |
| Naive Digit Regex | 146 / 72.9% | 3863 | 29 / 0.0% | 63 / 58.6% | 137 / 37.3% | — | 0.79 µs (Py) |

## Multi-Runtime Latency (Apple Silicon)

| Runtime | Core 257 `extractCode` p50 / p99 | Core 257 `analyze` p50 / p99 | 5,159 Neg `extractCode` p50 / p99 |
| :--- | ---: | ---: | ---: |
| TypeScript (Bun) | 4.96 / 16.50 µs | 9.17 / 28.21 µs | 4.12 / 9.87 µs |
| Swift (Zero-Foundation) | 5.08 / 12.17 µs | 12.21 / 31.96 µs | 5.33 / 8.92 µs |
| Kotlin (JVM) | 11.63 / 32.71 µs | 15.04 / 48.29 µs | 3.50 / 6.38 µs |
| Python (Pure Stdlib) | 193.08 / 523.54 µs | 237.96 / 642.83 µs | 214.62 / 460.00 µs |

## OtpXtract Slice Breakdown

- **Core 257 Overall**: FA=0, Recall=141/144 (97.9%), UncertainNeg=0
- **Core Multilingual**: Recall=95/98 (96.9%)
- **Core Non-ZH/EN**: Recall=85/87 (97.7%)
- **Core Complex Distractor**: Recall=40/40 (100.0%)
- **Extended Negatives (5,159)**: FA=0, Uncertain=4 (0.08%)
- **Alphanumeric OTP (180)**: FA=0, Recall=100/100 (100.0%)
- **Raw HTML Emails (120)**: FA=0, Recall=70/70 (100.0%)
- **Real-World Messy (200)**: FA=0, Recall=110/110 (100.0%)
- **CodeDrop 100 CodeFixtures**: FA=0, Recall=60/61 (98.4%)
- **CodeDrop 67 ServiceFixtures**: Provider Accuracy=64/67 (95.5%)
