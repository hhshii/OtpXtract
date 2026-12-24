# OtpXtract Benchmark Report

- **Model**: `model/model.otpx` (34,043 B raw / **16,341 B gzip**)
- **Engine**: 72 monotonic integer trees, 10,630 AC states, 48 u8 features

## Cross-Solution Comparison

| Solution | Core 257 FA | Core 257 Recall | 3,359 Neg FA | Alphanum FA / Recall | HTML Email FA / Recall |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **OtpXtract (v1.0)** | 0 | 97.9% | 0 | 0 / 100.0% | 0 / 100.0% |
| Keyword Regex Baseline | 41 | 28.5% | 1109 | 0 / 0.0% | 6 / 33.3% |
| Naive Digit Regex | 146 | 72.9% | 2186 | 3 / 0.0% | 12 / 66.7% |

## OtpXtract Slice Breakdown

- **Core 257 Overall**: FA=0, Recall=141/144 (97.9%), UncertainNeg=0
- **Core Multilingual**: Recall=95/98 (96.9%)
- **Core Non-ZH/EN**: Recall=85/87 (97.7%)
- **Core Complex Distractor**: Recall=40/40 (100.0%)
- **Extended Negatives (3,359)**: FA=0, Uncertain=4 (0.12%)
- **Alphanumeric OTP**: FA=0, Recall=25/25 (100.0%)
- **Raw HTML Emails**: FA=0, Recall=12/12 (100.0%)
- **CodeDrop 100 CodeFixtures**: FA=0, Recall=60/61 (98.4%)
- **CodeDrop 67 ServiceFixtures**: Provider Accuracy=64/67 (95.5%)
