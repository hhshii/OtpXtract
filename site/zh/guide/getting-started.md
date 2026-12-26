# 快速上手

OtpXtract 提供 TypeScript、Swift、Python、Kotlin 四套纯原生运行时，零外部依赖。四端共享同一份 `model.otpx`（gzip 后 12.6 KB，原始 21.7 KB），不管在手机、桌面、浏览器还是服务端，同一条消息都会得到完全一致的结果。

## TypeScript / JavaScript

直接同步运行在浏览器、Cloudflare Workers、Node.js、Bun、Deno 和 React Native（Hermes），不用等 WASM 加载。只做纯文本取码可以引入轻量入口 `"otpxtract/code"`（含模型 25.1 KB gzip）；需要来源、有效期或 HTML 邮件解析就引入完整入口 `"otpxtract"`（34.6 KB gzip）。

```bash
npm install otpxtract
```

```ts
import { extractCode, extract, analyze } from "otpxtract";

// 1. 只拿验证码（只有确定是验证码时才返回，否则直接返回 null）
const code = extractCode("Your GitHub verification code is 482917. Expires in 10 minutes.");
// -> "482917"

// 2. 连服务商、有效期、域名和场景一起拿
const otp = extract("【招商银行】您的登录验证码为 605281，5分钟内有效，请勿泄露。");
// -> { code: "605281", provider: "招商银行", expiresIn: 300, intent: "login", ... }

// 3. 拿完整三态结果，灰区消息可脱敏后走 LLM 兜底
const analysis = analyze(rawMessage);
if (analysis.decision === "uncertain") {
  const esc = analysis.escalation();
  // esc.maskedText 会把无关数字归零、候选换成 ⟦C1⟧..⟦Cn⟧，再交给 LLM 判别
  const resolved = esc?.resolveResult("C1"); // 直接拿回带服务商、有效期与意图的 ExtractResult
}
```

## Swift（SwiftPM，不依赖 Foundation）

在 Xcode 或 `Package.swift` 中直接添加仓库即可接入（例如给 CodeDrop 之类的端侧工具用）：

```swift
dependencies: [
    .package(url: "https://github.com/hhshii/OtpXtract.git", from: "0.0.2"),
]
```

核心包只依赖 Swift 标准库，全部类型 `Sendable` 且不绑主线程，放在 iOS AutoFill、Shortcuts 或 Share Extension 里内存开销极小：

```swift
import OtpXtract

let code = OTPX.extractCode("Your verification code is 482917.")
let result = OTPX.extract("【招商银行】您的登录验证码为 605281，5分钟内有效，请勿泄露。")
// result?.code == "605281", result?.provider == "招商银行", result?.expiresIn == 300

let analysis = OTPX.analyze(message)
if analysis.decision == .uncertain, let esc = analysis.escalation() {
    // 把 esc.maskedText 交给 Apple Intelligence 或其他模型，再用 esc.resolveResult(answer) 还原完整结果
    let resolved = esc.resolveResult("C1")
}
```

## Python

纯 Python 3.9+ 标准库，装完即用：

```python
from otpxtract import extract_code, extract, analyze, extract_html

code = extract_code("Your verification code is A7K9M2. Valid for 5 minutes.")
otp = extract("Your GitHub verification code is 482917.\n@github.com #482917")
# otp.code == "482917", otp.provider == "GitHub", otp.domain == "github.com"

email_otp = extract_html("<html><body><p>Code:</p><b>739205</b></body></html>")
```

## Kotlin（JVM 与 Android）

零第三方依赖，支持 Android 和 JVM 17+：

```kotlin
import dev.otpxtract.OtpXtract

val code = OtpXtract.extractCode("Your verification code is 482917.")
val otp = OtpXtract.extract("【示例银行】您的登录验证码为 482917，5分钟内有效。")
// otp?.code == "482917", otp?.provider == "示例银行", otp?.expiresIn == 300
```
