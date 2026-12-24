<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
    <img src="assets/logo.svg" width="96" height="96" alt="OtpXtract icon">
  </picture>
</p>

<h1 align="center">OtpXtract</h1>

<p align="center">Zero-dependency, offline on-device OTP extraction for SMS, notifications, and HTML emails.</p>

<p align="center">
  <strong>English</strong> · <a href="README.zh-CN.md" lang="zh-CN">简体中文</a>
</p>

<p align="center">
  <a href="#quick-start"><strong>Quick start</strong></a> · <a href="spec/SPEC.md">Specification</a> · <a href="benchmark/reports/latest.md">Benchmarks</a><br>
  Python 3.9+ · TypeScript / JS · Swift 6.0+ (Zero-Foundation) · Kotlin JVM 17+
</p>

## About

OtpXtract extracts one-time verification codes from plain text and raw HTML emails entirely on CPU using a single-pass deterministic pipeline: table-driven Unicode canonicalization, a UTF-8 Aho-Corasick lexicon automaton, 48 integer features, and a quantized monotonic GBDT model packed into a 34 KB binary ([model/model.otpx](model/model.otpx), 16.3 KB gzipped).

It has no runtime dependencies, uses no regular expressions or platform Unicode APIs on the decision path, and produces bit-exact identical outputs across Python, TypeScript, Swift, and Kotlin. Its scope is strictly SMS, push notification, and email OTP parsing; it does not read or bypass visual CAPTCHAs.

## Features

- **Three-tier API.** Call `extractCode` for just the code string, `extract` for structured metadata (`code`, `rawCode`, `span`, `provider`, `domain`, `expiresIn`, `intent`, `confidence`), or `analyze` for 3-state triage (`accept` / `uncertain` / `reject`) with candidate logits and vetoes.
- **Zero-false-accept guardrails.** Deterministic vetoes reject URLs, phone numbers, dates, currency amounts, order/card references, and conflicting multi-code messages before integer logit scoring.
- **Numeric and alphanumeric OTPs.** Supports 4–8 digit codes across 68 Unicode decimal scripts (including grouped formats such as `123 456` and `123-456`), WebOTP `@domain #code` lines, and strict 5–8 character ASCII alphanumeric codes.
- **Raw HTML email parsing.** Streams HTML directly while tracking bold, large-font, centered, code/pre, link, and isolated-block layout hints without DOM or regex dependencies.
- **Safe LLM escalation.** When `analyze` returns `uncertain`, `escalation()` builds a masked prompt that replaces candidates with `⟦C1⟧..⟦Cn⟧` tags and zeroes out non-candidate digits so secrets never leave the device in plaintext.

## Quick start

### Swift (SwiftPM, Zero-Foundation)

Add the repository as a package dependency in `Package.swift` (iOS 15+, macOS 13+, watchOS 8+, tvOS 15+, visionOS 1+):

```swift
import OtpXtract

let code = OTPX.extractCode("Your GitHub verification code is 482 910. Valid for 10 minutes.")
// "482910"

if let result = OTPX.extract("【Stripe】验证码 739104，5分钟内有效") {
    print(result.code, result.provider ?? "", result.expiresIn ?? 0)
    // "739104" "Stripe" 300
}
```

<details>
<summary>Python, TypeScript / JS, and Kotlin examples</summary>

**Python** (`runtimes/python`, Python 3.9+):

```python
from otpxtract import extract_code, extract, analyze

code = extract_code("Your GitHub verification code is 482 910.")
res = extract("【Stripe】验证码 739104，5分钟内有效")
analysis = analyze("Use 123456 or 654321 for your login")
```

**TypeScript / JS** (`runtimes/typescript`, ESM / CJS / browser, 40.9 KB min+gzipped):

```ts
import { extractCode, extract, extractHtml, analyze } from "otpxtract";

const code = extractCode("Your GitHub verification code is 482 910.");
const res = extractHtml('<p>Your code is <b style="font-size:28px">849201</b></p>');
```

**Kotlin** (`runtimes/kotlin`, JVM 17+ / Android):

```kotlin
import dev.otpxtract.OtpXtract

val code = OtpXtract.extractCode("Your GitHub verification code is 482 910.")
val res = OtpXtract.extract("【Stripe】验证码 739104，5分钟内有效")
```

</details>

## Benchmarks

Evaluated on zero-leakage holdout corpora (see [benchmark/reports/latest.md](benchmark/reports/latest.md)):

| Suite | False Accepts | Recall / Accuracy |
| --- | ---: | ---: |
| Core 257 (30 languages) | 0 | 97.9% (141 / 144) |
| Extended adversarial negatives (3,359) | 0 | 0.12% uncertain (4 / 3,359) |
| Alphanumeric OTP (45) | 0 | 100.0% (25 / 25) |
| Raw HTML emails (22) | 0 | 100.0% (12 / 12) |
| CodeDrop 100 CodeFixtures / 67 ServiceFixtures | 0 | 98.4% recall / 95.5% provider |

Native Swift release latency on Apple Silicon: 25.2 µs p50, 36.4 µs p95, 43.5 µs p99.

## Privacy

All inference runs offline in process memory with no network requests, telemetry, or external model downloads. The only data read is the string passed to the function.

## Development

Requires Python 3.9+, Swift 6.0+, Bun (for TypeScript and VitePress docs), and Kotlin / JDK 17+.

```sh
python3 benchmark/check_gates.py
swift test
```

<details>
<summary>Retrain model, run cross-runtime parity, and preview docs site</summary>

```sh
# Rebuild model/model.otpx and regenerate embedded runtime models
python3 training/train.py

# Build TypeScript bundles, Swift CLI, and Kotlin JAR, then verify 4-way parity
cd runtimes/typescript && bun run build && cd ../..
swift build -c release
kotlinc -include-runtime -d /tmp/otpxtract-kt.jar runtimes/kotlin/src/main/kotlin/dev/otpxtract/*.kt
python3 conformance/verify.py --name ts-node --cmd "node runtimes/typescript/dist/cli.js --jsonl" --fuzz 2000
python3 conformance/verify.py --name swift --cmd ".build/release/otpxtract-cli --jsonl" --fuzz 2000
python3 conformance/verify.py --name kotlin --cmd "java -jar /tmp/otpxtract-kt.jar --jsonl" --fuzz 2000

# Preview VitePress documentation and browser playground locally
cd site && bun install && bun run dev
```

</details>

Further documentation: [Specification](spec/SPEC.md) · [Binary Format](spec/FORMAT.md) · [Benchmark Report](benchmark/reports/latest.md)

## License

MIT License. See [LICENSE](LICENSE).
