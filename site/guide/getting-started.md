# Getting started

OtpXtract ships native TypeScript, Swift, Python, and Kotlin runtimes with zero runtime dependencies. Every runtime loads the same `model.otpx` file (12.6 KB gzipped, 21.7 KB raw), so you get the exact same output on mobile, desktop, browser, and backend.

## TypeScript / JavaScript

Runs synchronously in browsers, Cloudflare Workers, Node.js, Bun, Deno, and React Native (Hermes). If you only need `extractCode` on plain text, import `"otpxtract/code"` (25.1 KB gzipped with the model embedded). Import `"otpxtract"` (34.6 KB gzipped) when you also want provider/expiry metadata or raw HTML parsing.

```bash
npm install otpxtract
```

```ts
import { extractCode, extract, analyze } from "otpxtract";

// 1. Just the code (returns null unless it clears the accept threshold)
const code = extractCode("Your GitHub verification code is 482917. Expires in 10 minutes.");
// -> "482917"

// 2. Code plus structured metadata
const otp = extract("【招商银行】您的登录验证码为 605281，5分钟内有效，请勿泄露。");
// -> { code: "605281", provider: "招商银行", expiresIn: 300, intent: "login", ... }

// 3. Full breakdown with optional masked LLM fallback
const analysis = analyze(rawMessage);
if (analysis.decision === "uncertain") {
  const esc = analysis.escalation();
  // Send esc.maskedText to an LLM; non-candidate digits are zeroed and candidates become ⟦C1⟧..⟦Cn⟧
  const resolved = esc?.resolveResult("C1"); // Full ExtractResult with provider, expiry, intent
}
```

## Swift (SwiftPM, no Foundation)

Add the repo in Xcode or `Package.swift`:

```swift
dependencies: [
    .package(url: "https://github.com/hhshii/OtpXtract.git", from: "0.0.2"),
]
```

The core package only imports the Swift standard library. Everything is `Sendable` and synchronous, which keeps memory flat inside iOS AutoFill, Share, and Shortcuts extensions:

```swift
import OtpXtract

let code = OTPX.extractCode("Your verification code is 482917.")
let result = OTPX.extract("【招商银行】您的登录验证码为 605281，5分钟内有效，请勿泄露。")
// result?.code == "605281", result?.provider == "招商银行", result?.expiresIn == 300

let analysis = OTPX.analyze(message)
if analysis.decision == .uncertain, let esc = analysis.escalation() {
    // Ask Apple Intelligence or another LLM using esc.maskedText, then resolve locally
    let resolved = esc.resolveResult("C1") // ExtractResult? with provider, expiry, and intent
}
```

## Python

Pure Python 3.9+ standard library:

```python
from otpxtract import extract_code, extract, analyze, extract_html

code = extract_code("Your verification code is A7K9M2. Valid for 5 minutes.")
otp = extract("Your GitHub verification code is 482917.\n@github.com #482917")
# otp.code == "482917", otp.provider == "GitHub", otp.domain == "github.com"

email_otp = extract_html("<html><body><p>Code:</p><b>739205</b></body></html>")
```

## Kotlin (JVM & Android)

No third-party dependencies, works on Android and JVM 17+:

```kotlin
import dev.otpxtract.OtpXtract

val code = OtpXtract.extractCode("Your verification code is 482917.")
val otp = OtpXtract.extract("【示例银行】您的登录验证码为 482917，5分钟内有效。")
// otp?.code == "482917", otp?.provider == "示例银行", otp?.expiresIn == 300
```
