# API 文档 {#api}

所有方法均为同步调用。TypeScript/JS、Swift（`OTPX.*`）和 Kotlin（`OtpXtract.*`）使用小驼峰命名，Python 使用下划线命名。

## 核心函数 {#entry-points}

| 函数 | 返回值 |
| --- | --- |
| `extractCode` / `extract_code` | `accept` 时返回验证码字符串；否则返回 `null`（Swift 为 `nil`，Python 为 `None`）。 |
| `extract` | `accept` 时返回 `ExtractResult`；否则返回 `null`（`nil` / `None`）。 |
| `analyze` | 返回 `Analysis`，包含 `decision`、`result`、`reasons` 和 `candidates`。 |
| `extractHtml` / `extract_html`<br>`analyzeHtml` / `analyze_html` | 等价于 `extract` 和 `analyze`，默认启用 `format: "html"`。 |

在 JS/TS 中，如果只需要纯文本取码，可从 `otpxtract/code` 导入 `extractCode` 和 `createCodeExtractor` 以减小包体积；需要 HTML 或结构化结果时从 `otpxtract` 导入。

## ExtractResult {#extractresult}

| 字段 | 说明 |
| --- | --- |
| `code` | 标准化后的验证码字符串（如 `"051732"`），去除了分隔符并保留前导零。 |
| `rawCode` / `raw_code` | 原文中的匹配片段（如 `"482 910"`）。 |
| `span` | `{ start, end }` Unicode 码点区间（左闭右开）。HTML 模式下对应提取后的纯文本位置；JS 纯文本可用 `Array.from(text).slice(start, end)` 截取。 |
| `provider` | 识别出的服务商名称（如 `"GitHub"`），无则为 `null`。 |
| `domain` | WebOTP 行（如 `@github.com #482917`）中的绑定域名，无则为 `null`。 |
| `expiresIn` / `expires_in` | 相对有效期，单位为秒（如 `600` 表示 10 分钟），无则为 `null`。 |
| `intent` | 识别出的场景用途（如 `"login"`、`"payment"`、`"verify"`），无则为 `null`。 |
| `confidence` | `0..1` 置信度分值，仅用于展示；业务分支请判断 `decision`。 |

## Options {#options}

作为第二个可选参数传入，用于覆盖默认值：

| 选项 | 默认值 | 行为 |
| --- | --- | --- |
| `allowBareCode` / `allow_bare_code` | `false` | 允许整条消息仅包含 4–8 位数字。仅在输入通道确定只收验证码时开启。 |
| `alphanumeric` | `true` | 允许 5–8 位同时包含字母和数字的 ASCII 码（如 `4F8B-2C1A`）。 |
| `format` | `"text"` | 可选 `"text"`、`"html"` 或 `"auto"`。已知是邮件源码时直接传 `"html"`。 |
| `maxLength` / `max_length` | `4096`（HTML: `262144`） | 最大 Unicode 码点长度。超长时返回 `reject`，原因为 `input_too_long`。 |

## 判定结果与脱敏复核 {#analysis}

`analyze()` 始终返回三种判定之一：

- `accept`：`result` 非空，可直接用于自动填充。
- `uncertain`：存在候选但上下文不足。`result` 为 `null`，`bestGuess` 保留最高分候选供排查。
- `reject`：不是有效验证码（`result` 为 `null`），`reasons` 给出具体原因（如 `order_ref`、`card_number`、`multi_code_conflict`）。

`candidates` 中每一项包含 `logit`（按 `1024` 缩放的 Q10 定点分数）和 `vetoes`（排除规则位掩码，`0` 表示通过）。

### 安全脱敏流程（`uncertain`）

1. 调用 `const esc = analysis.escalation()`，若无合格候选则返回 `null`。
2. 将 `esc.maskedText` 交给人工确认或外部模型复核：合格候选已替换为 `⟦C1⟧`、`⟦C2⟧`，其余十进制数字全部替换为 `0`。`candidateMap` 和 `candidateResults` 保持在本地，不对外发送。
3. 本地还原标签：`esc.resolve("C1")` 返回验证码字符串，`esc.resolveResult("C1")` 返回完整 `ExtractResult`。未知标签返回 `null`。

使用 `analysis.metadata(code)` 可按候选码查询对应的 `ExtractResult`。

| TypeScript / Kotlin | Swift | Python |
| --- | --- | --- |
| `maskedText` | `maskedText` | `masked_text` |
| `resolveResult(label)` | `resolveResult(label)` | `resolve_result(label)` |
| `metadata(code)` | `metadata(forCode:)` | `metadata(code)` |

## 加载自定义 `.otpx` 模型 {#extractor}

如需加载外部模型字节而非默认内置模型，可使用各语言的构造入口（[查看模型格式](./architecture#model)）：

| SDK | 构造方法 |
| --- | --- |
| TypeScript | `createExtractor(bytes)` |
| Swift | `try Extractor(modelBytes: bytes)` |
| Python | `create_extractor(data)` |
| Kotlin | `Extractor.fromBytes(bytes)` |
