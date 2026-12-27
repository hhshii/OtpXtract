# API 参考 {#api}

所有调用都同步返回。Swift 使用 `OTPX`，Kotlin 使用 `OtpXtract`，Python 使用下划线命名。可以在[示例页](./examples)切换 SDK 试用。

## 调用入口 {#entry-points}

| API | 返回值 |
| --- | --- |
| `extractCode` / `extract_code` | `accept` 时返回字符串，否则返回 `null`（Swift 为 `nil`，Python 为 `None`）。 |
| `extract` | `accept` 时返回 `ExtractResult`，否则为空。 |
| `analyze` | 返回 `Analysis`，包括 `decision`、`result`、`reasons` 和 `candidates`。 |
| `extractHtml` / `extract_html`<br>`analyzeHtml` / `analyze_html` | 分别对应 `extract` 和 `analyze`，输入为 HTML 源码。 |

JavaScript 只需从纯文本取码时，可以从 `otpxtract/code` 导入 `extractCode` 或 `createCodeExtractor`。要解析邮件或读取附加信息，使用 `otpxtract`。

## ExtractResult {#extractresult}

| 字段 | 含义 |
| --- | --- |
| `code` | 整理后的字符串，例如 `"051732"`。用字符串保留开头的零。 |
| `rawCode` / `raw_code` | 原始片段，保留分隔符，例如 `"482 910"`。 |
| `span` | 按 Unicode 码点计数，包含 `start`，不含 `end`。HTML 对应解析后的文本。JavaScript 处理纯文本时可用 `Array.from(text).slice(start, end)` 截取。 |
| `provider` | 从消息推断出的服务商名称，可能为空。 |
| `domain` | 从 `@github.com #482917` 这类 WebOTP 行提取的域名。 |
| `expiresIn` / `expires_in` | 相对有效期，单位为秒。`600` 表示十分钟。 |
| `intent` | 识别到的用途，如 `login`、`payment` 或 `verify`。 |
| `confidence` | 用于展示的 0 到 1 分值。业务分支使用 `decision`。 |

## Options {#options}

选项作为第二个参数传入。以下默认值适用于内置模型。

- `allowBareCode` / `allow_bare_code` (`false`) — 允许整条消息只有 4–8 位数字。建议仅在输入来源明确时启用。
- `alphanumeric` (`true`) — 允许 5–8 位 ASCII 字母数字混合码，包括 `4F8B-2C1A`。
- `format` (`text`) — 可选 `text`、`html` 或 `auto`。已知是邮件源码时选 `html`。
- `maxLength` / `max_length` (`4096` / HTML `262144`) — 按 Unicode 标量计数。超限时返回 `reject`，原因为 `input_too_long`。

## 判定与复核 {#analysis}

`accept` 提供结果，`uncertain` 需要确认，`reject` 保留空输入框。`bestGuess` 供排查使用。每个候选项都有 Q10 分数 `logit` 和排除标记 `vetoes`。

遇到 `uncertain`，`analysis.escalation()` 可能返回脱敏对象或 `null`。`maskedText` 将合格候选替换为标签，其他十进制数字替换为零。姓名等文字仍可能保留。`candidateMap` 和 `candidateResults` 应留在本地。

调用 `resolve("C1")` 按标签取回验证码。可用 `resolveResult("C1")` 取回完整结果，或用 `analysis.metadata(code)` 查询候选信息。未知标签返回 `null`。

npm 包支持 `resolve(label)`。源码构建还提供 `candidateResults`、`resolveResult` 和 `metadata`。

| TypeScript / Kotlin | Swift | Python |
| --- | --- | --- |
| `maskedText` | `maskedText` | `masked_text` |
| `resolveResult(label)` | `resolveResult(label)` | `resolve_result(label)` |
| `metadata(code)` | `metadata(forCode:)` | `metadata(code)` |

## Extractor {#extractor}

用对应运行时的构造方法从字节加载自定义 `.otpx`。[查看模型格式](./architecture#model)。

| SDK | API |
| --- | --- |
| TypeScript | `createExtractor(bytes)` |
| Swift | `try Extractor(modelBytes: bytes)` |
| Python | `create_extractor(data)` |
| Kotlin | `Extractor.fromBytes(bytes)` |
