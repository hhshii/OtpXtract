# API 参考

四端运行时严格对齐同一套分层 API 契约。

## 三级分层接口

| 层级 | 函数名（TS / Swift / Kotlin / Python） | 返回值 | 适用场景 |
| :--- | :--- | :--- | :--- |
| **最简** | `extractCode` / `extract_code` | `string \| null` | 一行直接取码（仅高置信 `accept` 返回）。 |
| **标准** | `extract` | `ExtractResult \| null` | 取码同时拿到 `provider`、`domain`、`expiresIn`（秒）、`intent`、`span`、`confidence`。 |
| **完整** | `analyze` | `Analysis` | 完整三态（`accept` / `uncertain` / `reject`）、候选整数分、否决原因与 `escalation()` 灰区协议。 |
| **HTML** | `extractHtml` / `analyzeHtml` | 同上 | 单遍流式 HTML 邮件解析，保留加粗/大字号/居中/链接等排版信号。 |
| **自定义模型** | `createExtractor(bytes)` / `Extractor(modelBytes:)` | `Extractor` | 零文件系统 I/O 同步加载自定义或热更新 `.otpx` 模型字节。 |

## `ExtractResult` 结构

```ts
interface ExtractResult {
  code: string            // 规范化验证码（如 "482917" / "4F8B2C1A"）
  rawCode: string         // 原文片段（如 "482 917" / "4F8B-2C1A"）
  span: { start: number; end: number } // 源文本码点区间
  provider: string | null // 结构化提取的服务商/发件方（如 "GitHub"、"招商银行"）
  domain: string | null   // WebOTP 绑定域名（如 "github.com"）
  expiresIn: number | null // 相对有效期，统一以秒表示（如 300）
  intent: string | null   // "login" | "register" | "payment" | "reset_password" | "bind" | "verify" | null
  confidence: number      // 展示用概率 sigmoid(logit / 1024)
}
```

## 配置项 `Options`

- `allowBareCode`（默认 `false`）：是否允许整条消息仅为 4–8 位纯数字裸码。
- `alphanumeric`（默认 `true`）：开启严格受限的 5–8 位 ASCII 字母+数字混合码提取（仅允许连字符分组、独立更高安全阈值）。
- `format`（`"text" | "html" | "auto"`，默认 `"text"`）：指定纯文本或原始 HTML 解析。
- `maxLength`（默认纯文本 `4096` / HTML `262144`）：硬长度上限，保证严格线性时间。

## 灰区 LLM 安全脱敏协议 `escalation()`

当 `analysis.decision === "uncertain"` 时，调用 `analysis.escalation()` 生成可直接交给端侧 Apple Intelligence 或云端 LLM 的脱敏负载：

1. 自动转义原文中已存在的 `⟦C...⟧` 与 `[C...]` 字面量，杜绝提示词注入与占位符碰撞；
2. 将合规候选替换为 `⟦C1⟧`..`⟦Cn⟧`；
3. 将消息中其余所有数字统一置 `'0'`；
4. 用 `<untrusted_message>...</untrusted_message>` 定界符包裹；
5. `escalation.resolve(label)` 仅接受 `candidateMap` 内的编号，LLM 既看不到真实验证码，也无法编造候选集之外的数字。
