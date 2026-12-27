# OtpXtract for Swift

Zero-Foundation, thread-safe Swift runtime for [OtpXtract](../../README.md). Extracts one-time verification codes from SMS, push notifications, and raw HTML emails locally on CPU with no regex and no network calls.

Docs & live playground: https://otpxtract.pages.dev

## Requirements

- Swift 6.0+
- iOS 15+ · macOS 13+ · watchOS 8+ · tvOS 15+ · visionOS 1+
- Zero third-party dependencies, zero `Foundation` import in the core library (`OtpXtract`)
- Every public type is `Sendable` with no `@MainActor` isolation, suited for iOS AutoFill, Share, and Shortcuts extensions

## Installation

In Xcode, open **File → Add Package Dependencies…**, search for `OtpXtract` by `hhshii`, and add the `OtpXtract` library to your app target. To use a local package, unpack the [source archive](https://github.com/hhshii/OtpXtract/releases/latest) into an `OtpXtract` folder next to your `Package.swift`, then add the dependency.

```swift
dependencies: [
    .package(path: "OtpXtract"),
]
```

Then add the `OtpXtract` product to your target:

```swift
.target(
    name: "YourApp",
    dependencies: [
        .product(name: "OtpXtract", package: "OtpXtract"),
    ]
)
```

## Quick start

```swift
import OtpXtract

// 1. Bare code only (returns nil unless the message passes the accept threshold)
let code = OTPX.extractCode("Your GitHub verification code is 482 910. Valid for 10 minutes.")
// Optional("482910")

// 2. Structured result (code, provider, expiry in seconds, WebOTP domain, intent, span)
if let otp = OTPX.extract("【招商银行】您的登录验证码为 605281，5分钟内有效，请勿泄露。") {
    print(otp.code)           // "605281"
    print(otp.provider ?? "") // "招商银行"
    print(otp.expiresIn ?? 0) // 300
    print(otp.intent ?? "")   // "login"
}

// 3. Raw HTML emails (strips styles/scripts/hidden blocks, keeps layout cues)
let emailOtp = OTPX.extractHtml(
    "<p>Your code is:</p><div style='font-size:28px;font-weight:bold'>739205</div>"
)
// emailOtp?.code == "739205"
```

## Handling uncertain messages with `escalation()`

When a message has no clear OTP keyword or sits in the gray zone, `OTPX.analyze` returns `.uncertain` instead of guessing. Call `analysis.escalation()` to redact all digits before passing the text to Apple Intelligence or another LLM:

```swift
let analysis = OTPX.analyze(message, options: Options(format: .auto))

switch analysis.decision {
case .accept:
    if let otp = analysis.result {
        // Safe to autofill otp.code
    }
case .uncertain:
    if let esc = analysis.escalation() {
        // esc.maskedText replaces candidates with ⟦C1⟧..⟦Cn⟧ and zeroes all other Unicode decimal digits.
        // Send esc.maskedText to your LLM, then map the returned label back locally:
        let chosenCode = esc.resolve("C1")
        let fullResult = esc.resolveResult("C1") // ExtractResult with provider, domain, expiresIn, intent
        // Or look up metadata later by code: analysis.metadata(forCode: chosenCode)
    }
case .reject:
    // Non-OTP message; stay quiet
    break
}
```

## API overview

| API | Returns | Purpose |
| :--- | :--- | :--- |
| `OTPX.extractCode(_:options:)` | `String?` | Fast path returning only the code on `.accept`. |
| `OTPX.extract(_:options:)` | `ExtractResult?` | Code plus `rawCode`, `span`, `provider`, `domain`, `expiresIn`, `intent`, `confidence`. |
| `OTPX.analyze(_:options:)` | `Analysis` | 3-state `decision` (`.accept` / `.uncertain` / `.reject`), `candidates`, `reasons`, `escalation()`. |
| `OTPX.extractHtml(_:options:)` | `ExtractResult?` | Shorthand for `extract` with `format: .html`. |
| `OTPX.analyzeHtml(_:options:)` | `Analysis` | Shorthand for `analyze` with `format: .html`. |

### `Options`

```swift
public struct Options: Sendable, Equatable {
    public var allowBareCode: Bool = false       // Accept 4-8 digit bare codes with no surrounding text
    public var alphanumeric: Bool? = nil         // nil uses model default (true: strict 5-8 char ASCII alnum)
    public var maxLength: Int? = nil             // Default: 4096 (text) / 262144 (HTML)
    public var format: InputFormat = .text       // .text | .html | .auto
}
```

### Loading a custom `.otpx` model

The embedded 12.6 KB (gzip) model loads automatically on first call to `OTPX.shared`. To hot-load a custom or updated `.otpx` binary from bytes (zero filesystem I/O in the core library):

```swift
// From [UInt8]
let extractor = try Extractor(modelBytes: bytes)

// Zero-copy from Foundation.Data in your app target
let extractor = try data.withUnsafeBytes { rawBuf in
    try Extractor(modelBytes: rawBuf)
}

let otp = extractor.extract("Your code is 482917.")
```

## Build & test from source

Run from the repository root:

```sh
swift test
swift build -c release
.build/release/otpxtract-cli "Your GitHub verification code is 482917."
.build/release/otpxtract-cli --bench
```

## License

MIT. See [LICENSE](../../LICENSE).
