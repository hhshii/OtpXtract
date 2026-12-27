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
  <a href="https://otpxtract.pages.dev"><strong>Website & Playground</strong></a> · <a href="#quick-start">Quick start</a> · <a href="spec/SPEC.md">Specification</a> · <a href="benchmark/reports/latest.md">Benchmarks</a><br>
  <a href="runtimes/swift/README.md">Swift 6.0+</a> · <a href="runtimes/typescript/README.md">TypeScript / JS</a> · <a href="runtimes/python/README.md">Python 3.9+</a> · <a href="runtimes/kotlin/README.md">Kotlin JVM 17+</a>
</p>

## About

OtpXtract extracts one-time verification codes from plain text and raw HTML emails entirely on CPU using a single-pass deterministic pipeline: table-driven Unicode canonicalization, a UTF-8 Aho-Corasick lexicon automaton, 48 integer features, and a quantized monotonic GBDT model packed into a 21.7 KB binary ([model/model.otpx](model/model.otpx), 12.6 KB gzipped).

It has no runtime dependencies, uses no regular expressions or platform Unicode APIs on the decision path, and produces bit-exact identical outputs across Python, TypeScript, Swift, and Kotlin. Its scope is strictly SMS, push notification, and email OTP parsing; it does not read or bypass visual CAPTCHAs.

## Features

- **Three-tier API.** Call `extractCode` for just the code string, `extract` for structured metadata (`code`, `rawCode`, `span`, `provider`, `domain`, `expiresIn`, `intent`, `confidence`), or `analyze` for 3-state triage (`accept` / `uncertain` / `reject`) with candidate logits and vetoes.
- **Zero-false-accept guardrails.** Deterministic vetoes reject URLs, phone numbers, dates, currency amounts, order/card references, and conflicting multi-code messages before integer logit scoring.
- **Numeric and alphanumeric OTPs.** Supports 4–8 digit codes across 68 Unicode decimal scripts (including grouped formats such as `123 456` and `123-456`), WebOTP `@domain #code` lines, and strict 5–8 character ASCII alphanumeric codes.
- **Raw HTML email parsing.** Streams HTML directly while tracking bold, large-font, centered, code/pre, link, and isolated-block layout hints without DOM or regex dependencies.
- **Safe LLM escalation.** When `analyze` returns `uncertain`, `escalation()` builds a masked prompt that replaces candidates with `⟦C1⟧..⟦Cn⟧` tags and zeroes out non-candidate digits so secrets never leave the device in plaintext.

## Quick start

### Node.js and browser projects

```sh
npm install otpxtract
```

```js
import { extractCode } from "otpxtract";

console.log(extractCode("Your code is 482 910.")); // "482910"
```

### Swift (SwiftPM, Zero-Foundation)

In Xcode, choose **File → Add Package Dependencies…**, search for `OtpXtract` by `hhshii`, and link the library to your app target. For local SwiftPM setup and platform requirements, see the [Swift guide](runtimes/swift/README.md).

```swift
import OtpXtract

let code = OTPX.extractCode("Your GitHub verification code is 482 910. Valid for 10 minutes.")
// "482910"

if let result = OTPX.extract("【Stripe】验证码 739104，5分钟内有效") {
    print(result.code, result.provider ?? "", result.expiresIn ?? 0)
    // "739104" "Stripe" 300
}
```

### SDK Documentation

| Language | Package / Runtime | Guide |
| :--- | :--- | :--- |
| Swift | SwiftPM (`OtpXtract`, Zero-Foundation) | [runtimes/swift/README.md](runtimes/swift/README.md) |
| TypeScript / JS | npm `otpxtract` (ESM + CJS, `otpxtract/code` & `otpxtract`) | [runtimes/typescript/README.md](runtimes/typescript/README.md) |
| Python | Pure stdlib `otpxtract` (Python 3.9+) | [runtimes/python/README.md](runtimes/python/README.md) |
| Kotlin | JVM 17+ & Android (`dev.otpxtract`) | [runtimes/kotlin/README.md](runtimes/kotlin/README.md) |

<details>
<summary>Python, TypeScript / JS, and Kotlin examples</summary>

**Python** (`runtimes/python`, Python 3.9+):

```python
from otpxtract import extract_code, extract, analyze

code = extract_code("Your GitHub verification code is 482 910.")
res = extract("【Stripe】验证码 739104，5分钟内有效")
analysis = analyze("Use 123456 or 654321 for your login")
```

**TypeScript / JS** (`runtimes/typescript`, ESM / CJS / browser; `otpxtract/code` 27.0 KB gz, full `otpxtract` 36.4 KB gz with embedded 30-language model):

```ts
import { extractCode } from "otpxtract/code"; // lightweight code-only entry
import { extract, extractHtml, analyze } from "otpxtract";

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

Evaluated head-to-head on 6,083 zero-leakage holdout messages across 6 suites (full report in [benchmark/reports/latest.md](benchmark/reports/latest.md)):

| Solution | Core 257 | 5,159 Neg FA | Alphanum (180) | HTML (120) | Messy (200) | Provider | Core p50 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **OtpXtract v1.0** | 0 / 100.0% | 0 | 0 / 100.0% | 0 / 100.0% | 0 / 100.0% | 100.0% | 1.79 µs (Swift) · 2.17 µs (Kotlin) · 2.71 µs (TS) |
| `parse-otp-message` (npm) | 138 / 74.3% | 4,673 | 79 / 61.0% | 62 / 68.6% | 97 / 33.6% | 6.9% | 14.00 µs (JS) |
| Keyword Regex | 41 / 28.5% | 1,164 | 1 / 0.0% | 17 / 41.4% | 40 / 40.0% | — | 4.21 µs (Py) |

On an Apple M2 Pro, Core 257 `extractCode` p50 / p99 latency was 1.79 / 7.00 µs in Swift, 2.17 / 7.46 µs in Kotlin (JVM), 2.71 / 11.25 µs in TypeScript (Bun), and 47.83 / 133.79 µs in Python 3.9 (5,159 Extended Negatives p50: 0.83 µs Swift · 0.88 µs Kotlin · 1.50 µs TS · 21.04 µs Python).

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
