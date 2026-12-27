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
  <a href="https://otpxtract.pages.dev/zh/"><strong>官网与在线体验</strong></a> · <a href="#快速开始">快速开始</a> · <a href="spec/SPEC.md">规范文档</a> · <a href="benchmark/reports/latest.md">评测报告</a><br>
  <a href="runtimes/swift/README.md">Swift 6.0+</a> · <a href="runtimes/typescript/README.md">TypeScript / JS</a> · <a href="runtimes/python/README.md">Python 3.9+</a> · <a href="runtimes/kotlin/README.md">Kotlin JVM 17+</a>
</p>

## 关于 OtpXtract

OtpXtract 通过单遍确定性管线在纯 CPU 上提取短信、通知与邮件中的一次性验证码：查表式 Unicode 规整、UTF-8 Aho-Corasick 词典自动机、48 维整型特征与量化单调约束 GBDT 模型，全部打包进单个 21.7 KB 二进制模型文件（[model/model.otpx](model/model.otpx)，gzip 后 12.6 KB）。

决策路径无任何第三方运行时依赖，不调用正则表达式，也不依赖宿主平台的 Unicode 大小写/分词实现，在 Python、TypeScript、Swift 与 Kotlin 四端输出逐比特一致的结果。本项目仅用于文本与邮件中的 OTP 结构化提取，不涉及任何图形或人机验证码（CAPTCHA）识别。

## 主要特性

- **三层分级 API**。按需调用 `extractCode` 直接获取验证码字符串、`extract` 获取结构化结果（`code`、`rawCode`、`span`、`provider`、`domain`、`expiresIn`、`intent`、`confidence`），或调用 `analyze` 获取三态决策（`accept` / `uncertain` / `reject`）、候选分值与否决原因。
- **零误报护栏**。在整型打分之前通过确定性规则拦截 URL、电话号码、日期、金额、订单/卡号引用与多码冲突消息，默认优先保证 FA = 0。
- **纯数字与字母数字混合码**。支持 68 种 Unicode 数字脚本下的 4–8 位数字码（含 `123 456`、`123-456` 等分组形式）、WebOTP `@domain #code` 协议行，以及严格门控的 5–8 位 ASCII 字母数字混合验证码。
- **原始 HTML 邮件直出**。内置流式 HTML 扫描器，保留加粗、大字号、居中、`code`/`pre`、超链接与独立区块等排版特征，无需 DOM 解析器或正则。
- **安全 LLM 脱敏兜底**。当 `analyze` 返回 `uncertain` 时，可调用 `escalation()` 生成脱敏文本，将候选码替换为 `⟦C1⟧..⟦Cn⟧` 并将无关数字归零，避免验证码明文离开设备。

## 快速开始

### Node.js 和浏览器项目

```sh
npm install otpxtract
```

```js
import { extractCode } from "otpxtract";

console.log(extractCode("Your code is 482 910.")); // "482910"
```

### Swift（SwiftPM，零 Foundation）

在 Xcode 的「文件 → 添加包依赖」中搜索 `OtpXtract`，选择 hhshii 的包并添加到应用目标。本地 SwiftPM 接入方式和系统要求见 [Swift 指南](runtimes/swift/README.md)。

```swift
import OtpXtract

let code = OTPX.extractCode("Your GitHub verification code is 482 910. Valid for 10 minutes.")
// "482910"

if let result = OTPX.extract("【Stripe】验证码 739104，5分钟内有效") {
    print(result.code, result.provider ?? "", result.expiresIn ?? 0)
    // "739104" "Stripe" 300
}
```

### 各语言 SDK 文档

| 语言 | 包 / 运行时 | 文档 |
| :--- | :--- | :--- |
| Swift | SwiftPM（`OtpXtract`，零 Foundation） | [runtimes/swift/README.md](runtimes/swift/README.md) |
| TypeScript / JS | npm `otpxtract`（ESM + CJS，含 `otpxtract/code` 轻量入口） | [runtimes/typescript/README.md](runtimes/typescript/README.md) |
| Python | 纯标准库 `otpxtract`（Python 3.9+） | [runtimes/python/README.md](runtimes/python/README.md) |
| Kotlin | JVM 17+ 与 Android（`dev.otpxtract`） | [runtimes/kotlin/README.md](runtimes/kotlin/README.md) |

<details>
<summary>Python、TypeScript / JS 与 Kotlin 示例</summary>

**Python**（`runtimes/python`，Python 3.9+）：

```python
from otpxtract import extract_code, extract, analyze

code = extract_code("Your GitHub verification code is 482 910.")
res = extract("【Stripe】验证码 739104，5分钟内有效")
analysis = analyze("Use 123456 or 654321 for your login")
```

**TypeScript / JS**（`runtimes/typescript`，ESM / CJS / 浏览器；轻量入口 `otpxtract/code` 27.0 KB gz，全功能 `otpxtract` 36.4 KB gz，均内置 30 语种模型）：

```ts
import { extractCode } from "otpxtract/code"; // 仅提取验证码的轻量入口
import { extract, extractHtml, analyze } from "otpxtract";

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

在 6,083 条零泄漏留出集上的头对头对比结果（6 大评测套件完整报告见 [benchmark/reports/latest.md](benchmark/reports/latest.md)）：

| 方案 | Core 257 | 5,159 负例 FA | 字母数字 (180) | HTML (120) | 杂乱场景 (200) | 服务商 | Core p50 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **OtpXtract v1.0** | 0 / 100.0% | 0 | 0 / 100.0% | 0 / 100.0% | 0 / 100.0% | 100.0% | 1.79 µs (Swift) · 2.17 µs (Kotlin) · 2.71 µs (TS) |
| `parse-otp-message` (npm) | 138 / 74.3% | 4,673 | 79 / 61.0% | 62 / 68.6% | 97 / 33.6% | 6.9% | 14.00 µs (JS) |
| Keyword Regex | 41 / 28.5% | 1,164 | 1 / 0.0% | 17 / 41.4% | 40 / 40.0% | — | 4.21 µs (Py) |

在 Apple M2 Pro 上运行 Core 257，`extractCode` 的 p50 / p99 延迟为 Swift 1.79 / 7.00 µs，Kotlin (JVM) 2.17 / 7.46 µs，TypeScript (Bun) 2.71 / 11.25 µs，Python 3.9 为 47.83 / 133.79 µs（5,159 条负样本 p50：Swift 0.83 µs · Kotlin 0.88 µs · TS 1.50 µs · Python 21.04 µs）。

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
