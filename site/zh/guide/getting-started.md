# 快速开始

OtpXtract 为 **TypeScript**、**Swift**、**Python** 和 **Kotlin** 提供四套零依赖纯原生运行时，全部由同一份约 12.5 KB (gzip) 的 `model.otpx` 驱动。

## TypeScript / JavaScript

同步运行于浏览器、Cloudflare Workers、Node.js、Bun、Deno 与 React Native（Hermes），无需异步加载 WASM。仅需纯文本 `extractCode` 时可引入轻量入口 `"otpxtract/code"`（约 25 KB gzip，含模型），需要结构化元信息或 HTML 邮件解析时引入 `"otpxtract"`（约 34.8 KB gzip）。

```ts
import { extractCode, extract, analyze } from "otpxtract";

// 1. 最简 API：直接拿验证码（仅高置信 accept 返回，否则返回 null）
const code = extractCode("Your GitHub verification code is 482917. Expires in 10 minutes.");
// -> "482917"

// 2. 标准结构化 API：同步拿到 provider、expiresIn、domain、intent
const otp = extract("【招商银行】您的登录验证码为 605281，5分钟内有效，请勿泄露。");
// -> { code: "605281", provider: "招商银行", expiresIn: 300, intent: "login", ... }

// 3. 完整分析 API：三态判定（accept / uncertain / reject）+ 灰区安全脱敏协议
const analysis = analyze(rawMessage);
if (analysis.decision === "uncertain") {
  const esc = analysis.escalation();
  // 将 esc.maskedText（所有数字置零、候选替换为 ⟦C1⟧..⟦Cn⟧）安全交给 LLM 裁决
}
```

## Swift（SwiftPM · 零 Foundation 依赖）

在 Xcode 或 `Package.swift` 中直接添加仓库地址即可接入（例如 CodeDrop 端侧接入）：

```swift
dependencies: [
    .package(url: "https://github.com/hhshii/OtpXtract.git", from: "1.0.0"),
]
```

核心库完全不导入 `Foundation`，全部类型 `Sendable`、无 `@MainActor` 绑定，适合 iOS AutoFill / Shortcuts / Share 扩展：

```swift
import OtpXtract

let code = OTPX.extractCode("Your verification code is 482917.")
let result = OTPX.extract("【招商银行】您的登录验证码为 605281，5分钟内有效，请勿泄露。")
// result?.code == "605281", result?.provider == "招商银行", result?.expiresIn == 300

let analysis = OTPX.analyze(message)
if analysis.decision == .uncertain, let esc = analysis.escalation() {
    // 交给 Apple Intelligence 或其他 LLM 后，调用 esc.resolve(answer) 安全还原
}
```

## Python

纯 Python 3.9+ 标准库零依赖：

```python
from otpxtract import extract_code, extract, analyze, extract_html

code = extract_code("Your verification code is A7K9M2. Valid for 5 minutes.")
otp = extract("Your GitHub verification code is 482917.\n@github.com #482917")
# otp.code == "482917", otp.provider == "GitHub", otp.domain == "github.com"

email_otp = extract_html("<html><body><p>Code:</p><b>739205</b></body></html>")
```

## Kotlin（JVM 与 Android）

零第三方依赖，直接兼容 Android 与 JVM 17+：

```kotlin
import dev.otpxtract.OtpXtract

val code = OtpXtract.extractCode("Your verification code is 482917.")
val otp = OtpXtract.extract("【示例银行】您的登录验证码为 482917，5分钟内有效。")
// otp?.code == "482917", otp?.provider == "示例银行", otp?.expiresIn == 300
```
