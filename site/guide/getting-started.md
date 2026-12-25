# Getting Started

OtpXtract ships native, zero-dependency runtimes for **TypeScript**, **Swift**, **Python**, and **Kotlin**, backed by a single deterministic `model.otpx` binary (~12.5 KB gzipped).

## TypeScript / JavaScript

Works synchronously in browsers, Cloudflare Workers, Node.js, Bun, Deno, and React Native (Hermes). Use `"otpxtract/code"` (~25 KB gzipped, model included) if you only need plain-text `extractCode`, or `"otpxtract"` (~34.8 KB gzipped) for full structured metadata and HTML emails.

```ts
import { extractCode, extract, analyze } from "otpxtract";

// 1. Simple: bare code only (returns null unless high-confidence accept)
const code = extractCode("Your GitHub verification code is 482917. Expires in 10 minutes.");
// -> "482917"

// 2. Standard: structured metadata
const otp = extract("【招商银行】您的登录验证码为 605281，5分钟内有效，请勿泄露。");
// -> { code: "605281", provider: "招商银行", expiresIn: 300, intent: "login", ... }

// 3. Full: 3-state decision + safe LLM escalation
const analysis = analyze(rawMessage);
if (analysis.decision === "uncertain") {
  const esc = analysis.escalation();
  // Send esc.maskedText (digits zeroed, candidates replaced by ⟦C1⟧..⟦Cn⟧) to an LLM
}
```

## Swift (SwiftPM · Zero Foundation)

Add the repository URL in Xcode or `Package.swift`:

```swift
dependencies: [
    .package(url: "https://github.com/hhshii/OtpXtract.git", from: "1.0.0"),
]
```

Use directly without importing `Foundation` (thread-safe, `Sendable`, ideal for iOS AutoFill / Share / Shortcuts extensions):

```swift
import OtpXtract

let code = OTPX.extractCode("Your verification code is 482917.")
let result = OTPX.extract("【招商银行】您的登录验证码为 605281，5分钟内有效，请勿泄露。")
// result?.code == "605281", result?.provider == "招商银行", result?.expiresIn == 300

let analysis = OTPX.analyze(message)
if analysis.decision == .uncertain, let esc = analysis.escalation() {
    // Pass esc.maskedText to Apple Intelligence or any LLM, then esc.resolve(answer)
}
```

## Python

Zero external dependencies (Python 3.9+ stdlib only):

```python
from otpxtract import extract_code, extract, analyze, extract_html

code = extract_code("Your verification code is A7K9M2. Valid for 5 minutes.")
otp = extract("Your GitHub verification code is 482917.\n@github.com #482917")
# otp.code == "482917", otp.provider == "GitHub", otp.domain == "github.com"

email_otp = extract_html("<html><body><p>Code:</p><b>739205</b></body></html>")
```

## Kotlin (JVM & Android)

Zero third-party dependencies, compatible with Android and JVM 17+:

```kotlin
import dev.otpxtract.OtpXtract

val code = OtpXtract.extractCode("Your verification code is 482917.")
val otp = OtpXtract.extract("【示例银行】您的登录验证码为 482917，5分钟内有效。")
// otp?.code == "482917", otp?.provider == "示例银行", otp?.expiresIn == 300
```
