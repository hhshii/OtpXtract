# OtpXtract for Kotlin (JVM & Android)

Zero-dependency Kotlin runtime for [OtpXtract](../../README.md). Extracts one-time verification codes from SMS, notifications, and raw HTML emails locally on JVM 17+ and Android using an embedded 12.6 KB (gzip) integer GBDT model with no regex and no platform Unicode calls.

Docs & live playground: https://otpxtract.pages.dev

## Requirements

- Kotlin 2.0+ / JVM 17+ (or Android with Java 17 desugaring/toolchain)
- Zero third-party runtime dependencies

## Installation

### Gradle

Copy `runtimes/kotlin` from the [source archive](https://github.com/hhshii/OtpXtract/releases/latest) to the root of your project and name the folder `otpxtract`. Use JDK 17 for the included build.

```kotlin
// settings.gradle.kts
includeBuild("otpxtract")
```

```kotlin
// App module build.gradle.kts
dependencies {
    implementation("dev.otpxtract:otpxtract")
}
```

Sync Gradle to resolve the dependency from the included build.

### Maven Local

```sh
cd runtimes/kotlin
gradle publishToMavenLocal
```

Then depend on `dev.otpxtract:otpxtract:0.0.3` in your `build.gradle.kts`:

```kotlin
repositories {
    mavenLocal()
    mavenCentral()
}

dependencies {
    implementation("dev.otpxtract:otpxtract:0.0.3")
}
```

### Standalone JAR (`kotlinc`)

```sh
kotlinc runtimes/kotlin/src/main/kotlin/dev/otpxtract/*.kt \
  -include-runtime -d otpxtract-0.0.3.jar
```

## Quick start

```kotlin
import dev.otpxtract.Decision
import dev.otpxtract.InputFormat
import dev.otpxtract.Options
import dev.otpxtract.OtpXtract

// 1. Bare code only (returns null unless it clears the accept threshold)
val code = OtpXtract.extractCode("Your GitHub verification code is 482 910. Valid for 10 minutes.")
// "482910"

// 2. Structured result (code, provider, expiresIn seconds, domain, intent, span)
val otp = OtpXtract.extract("【招商银行】您的登录验证码为 605281，5分钟内有效，请勿泄露。")
if (otp != null) {
    println("${otp.code} / ${otp.provider} / ${otp.expiresIn}s / ${otp.intent}")
    // 605281 / 招商银行 / 300s / login
}

// 3. Raw HTML emails
val emailOtp = OtpXtract.extractHtml(
    "<html><body><p>Code:</p><b style='font-size:28px'>739205</b></body></html>"
)
// emailOtp?.code == "739205"

// 4. 3-state triage + masked escalation() for optional LLM fallback
val analysis = OtpXtract.analyze(rawMessage, Options(format = InputFormat.AUTO))
when (analysis.decision) {
    Decision.ACCEPT -> println(analysis.result?.code)
    Decision.UNCERTAIN -> {
        val esc = analysis.escalation()
        // Send esc?.maskedText to an LLM, then map the returned label back locally:
        val chosen = esc?.resolve("C1")
        val full = esc?.resolveResult("C1") // ExtractResult with provider, domain, expiresIn, intent
        // Or look up metadata by code: analysis.metadata(chosen)
    }
    Decision.REJECT -> Unit // Stay quiet on non-OTP text
}
```

## API overview

| Method | Returns | Purpose |
| :--- | :--- | :--- |
| `OtpXtract.extractCode(text, options)` | `String?` | Fast path returning only the code on `Decision.ACCEPT`. |
| `OtpXtract.extract(text, options)` | `ExtractResult?` | Code plus `rawCode`, `span`, `provider`, `domain`, `expiresIn`, `intent`, `confidence`. |
| `OtpXtract.analyze(text, options)` | `Analysis` | 3-state `decision` (`ACCEPT` / `UNCERTAIN` / `REJECT`), `candidates`, `reasons`, `escalation()`. |
| `OtpXtract.extractHtml(html, options)` | `ExtractResult?` | Shorthand for `extract` with `InputFormat.HTML`. |
| `OtpXtract.analyzeHtml(html, options)` | `Analysis` | Shorthand for `analyze` with `InputFormat.HTML`. |
| `Extractor.fromBytes(byteArray)` | `Extractor` | Load a custom `.otpx` binary from `ByteArray` synchronously. |

### `Options`

```kotlin
data class Options(
    val allowBareCode: Boolean = false,         // Accept 4-8 digit bare codes with no surrounding text
    val alphanumeric: Boolean? = null,          // null uses model default (true: strict 5-8 char ASCII alnum)
    val maxLength: Int? = null,                 // Default: 4096 (text) / 262144 (HTML)
    val format: InputFormat = InputFormat.TEXT, // TEXT | HTML | AUTO
)
```

### Loading a custom `.otpx` model

```kotlin
import dev.otpxtract.Extractor
import java.io.File

val extractor = Extractor.fromBytes(File("model/model.otpx").readBytes())
val result = extractor.extract("Your code is 482917.")
```

## CLI & parity verification

Run from the repository root:

```sh
kotlinc -include-runtime -d /tmp/otpxtract-kt.jar runtimes/kotlin/src/main/kotlin/dev/otpxtract/*.kt
java -jar /tmp/otpxtract-kt.jar "Your GitHub verification code is 482917."
python3 conformance/verify.py --name kotlin --cmd "java -jar /tmp/otpxtract-kt.jar --jsonl" --fuzz 2000
```

## License

MIT. See [LICENSE](../../LICENSE).
