<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
    <img src="assets/logo.svg" width="96" height="96" alt="OtpXtract 图标">
  </picture>
</p>

<h1 align="center">OtpXtract</h1>

<p align="center">零依赖、纯离线的端侧一次性验证码（OTP）提取库，支持短信、系统通知与原始 HTML 邮件。</p>

<p align="center">
  <a href="README.md" lang="en">English</a> · <strong>简体中文</strong>
</p>

<p align="center">
  <a href="#快速开始"><strong>快速开始</strong></a> · <a href="spec/SPEC.md">规范文档</a> · <a href="benchmark/reports/latest.md">评测报告</a><br>
  Python 3.9+ · TypeScript / JS · Swift 6.0+（零 Foundation）· Kotlin JVM 17+
</p>

## 关于 OtpXtract

OtpXtract 通过单遍确定性管线在纯 CPU 上提取短信、通知与邮件中的一次性验证码：查表式 Unicode 规整、UTF-8 Aho-Corasick 词典自动机、48 维整型特征与量化单调约束 GBDT 模型，全部打包进单个 34 KB 二进制模型文件（[model/model.otpx](model/model.otpx)，gzip 后 16.3 KB）。

决策路径无任何第三方运行时依赖，不调用正则表达式，也不依赖宿主平台的 Unicode 大小写/分词实现，在 Python、TypeScript、Swift 与 Kotlin 四端输出逐比特一致的结果。本项目仅用于文本与邮件中的 OTP 结构化提取，不涉及任何图形或人机验证码（CAPTCHA）识别。

## 主要特性

- **三层分级 API**。按需调用 `extractCode` 直接获取验证码字符串、`extract` 获取结构化结果（`code`、`rawCode`、`span`、`provider`、`domain`、`expiresIn`、`intent`、`confidence`），或调用 `analyze` 获取三态决策（`accept` / `uncertain` / `reject`）、候选分值与否决原因。
- **零误报护栏**。在整型打分之前通过确定性规则拦截 URL、电话号码、日期、金额、订单/卡号引用与多码冲突消息，默认优先保证 FA = 0。
- **纯数字与字母数字混合码**。支持 68 种 Unicode 数字脚本下的 4–8 位数字码（含 `123 456`、`123-456` 等分组形式）、WebOTP `@domain #code` 协议行，以及严格门控的 5–8 位 ASCII 字母数字混合验证码。
- **原始 HTML 邮件直出**。内置流式 HTML 扫描器，保留加粗、大字号、居中、`code`/`pre`、超链接与独立区块等排版特征，无需 DOM 解析器或正则。
- **安全 LLM 脱敏兜底**。当 `analyze` 返回 `uncertain` 时，可调用 `escalation()` 生成脱敏文本，将候选码替换为 `⟦C1⟧..⟦Cn⟧` 并将无关数字归零，避免验证码明文离开设备。

## 快速开始

### Swift（SwiftPM，零 Foundation）

在 `Package.swift` 中添加仓库依赖（支持 iOS 15+、macOS 13+、watchOS 8+、tvOS 15+、visionOS 1+）：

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
<summary>Python、TypeScript / JS 与 Kotlin 示例</summary>

**Python**（`runtimes/python`，Python 3.9+）：

```python
from otpxtract import extract_code, extract, analyze

code = extract_code("Your GitHub verification code is 482 910.")
res = extract("【Stripe】验证码 739104，5分钟内有效")
analysis = analyze("Use 123456 or 654321 for your login")
```

**TypeScript / JS**（`runtimes/typescript`，ESM / CJS / 浏览器，min+gzip 40.9 KB）：

```ts
import { extractCode, extract, extractHtml, analyze } from "otpxtract";

const code = extractCode("Your GitHub verification code is 482 910.");
const res = extractHtml('<p>Your code is <b style="font-size:28px">849201</b></p>');
```

**Kotlin**（`runtimes/kotlin`，JVM 17+ / Android）：

```kotlin
import dev.otpxtract.OtpXtract

val code = OtpXtract.extractCode("Your GitHub verification code is 482 910.")
val res = OtpXtract.extract("【Stripe】验证码 739104，5分钟内有效")
```

</details>

## 评测表现

在零泄漏留出集上的评测结果（完整对比见 [benchmark/reports/latest.md](benchmark/reports/latest.md)）：

| 评测集 | 误报数（FA） | 召回率 / 准确率 |
| --- | ---: | ---: |
| Core 257（30 种语言） | 0 | 97.9%（141 / 144） |
| 扩展对抗负例（3,359 条） | 0 | 0.12% 不确定（4 / 3,359） |
| 字母数字混合码（45 条） | 0 | 100.0%（25 / 25） |
| 原始 HTML 邮件（22 封） | 0 | 100.0%（12 / 12） |
| CodeDrop 100 验证码 / 67 服务商回归集 | 0 | 98.4% 召回 / 95.5% 服务商 |

Apple Silicon 上 Swift Release 单条推理延迟：p50 25.2 µs，p95 36.4 µs，p99 43.5 µs。

## 隐私与离线边界

全部计算在进程内存中离线完成，不发起网络请求，无遥测上报，也无需在线下载模型。引擎仅读取传入函数的文本字符串。

## 本地开发

需要 Python 3.9+、Swift 6.0+、Bun（用于 TypeScript 构建与 VitePress 官网）以及 Kotlin / JDK 17+。

```sh
python3 benchmark/check_gates.py
swift test
```

<details>
<summary>重新训练模型、运行跨语言一致性测试与预览文档站</summary>

```sh
# 重新训练并生成 model/model.otpx 与四端内嵌模型文件
python3 training/train.py

# 构建 TypeScript、Swift 与 Kotlin 产物并验证四端黄金向量与差分 Fuzz 一致性
cd runtimes/typescript && bun run build && cd ../..
swift build -c release
kotlinc -include-runtime -d /tmp/otpxtract-kt.jar runtimes/kotlin/src/main/kotlin/dev/otpxtract/*.kt
python3 conformance/verify.py --name ts-node --cmd "node runtimes/typescript/dist/cli.js --jsonl" --fuzz 2000
python3 conformance/verify.py --name swift --cmd ".build/release/otpxtract-cli --jsonl" --fuzz 2000
python3 conformance/verify.py --name kotlin --cmd "java -jar /tmp/otpxtract-kt.jar --jsonl" --fuzz 2000

# 本地预览 VitePress 文档站与浏览器实时演示
cd site && bun install && bun run dev
```

</details>

更多文档：[引擎规范](spec/SPEC.md) · [模型二进制格式](spec/FORMAT.md) · [评测报告](benchmark/reports/latest.md)

## 开源协议

基于 MIT 协议发布，详见 [LICENSE](LICENSE)。
