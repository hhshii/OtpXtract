# API 说明

四个运行时对外暴露同一套三层接口：只想一行拿码、要拿服务商和有效期，或者要看每条候选的整数分数，按需选就行。

## 接口分层

| 层级 | 函数名（TS / Swift / Kotlin / Python） | 返回值 | 什么时候用 |
| :--- | :--- | :--- | :--- |
| 最简 | `extractCode` / `extract_code` | `string \| null` | 一行直接取码，只有高置信 `accept` 才返回。 |
| 标准 | `extract` | `ExtractResult \| null` | 除了验证码，还要 `provider`、`domain`、`expiresIn`（秒）、`intent` 和原文区间。 |
| 完整 | `analyze` | `Analysis` | 需要三态结果（`accept` / `uncertain` / `reject`）、候选 Q10 分数、否决原因或 `escalation()` 兜底。 |
| HTML | `extractHtml` / `analyzeHtml` | 同上 | 直接传原始 HTML 邮件。单遍流式分词会去掉样式/脚本/隐藏文本，同时保留大字号、加粗和居中信号。 |
| 自定义模型 | `createExtractor(bytes)` / `Extractor(modelBytes:)` | `Extractor` | 直接传字节数组同步加载自定义或热更新的 `.otpx`，不读磁盘。 |

## `ExtractResult` 字段

```ts
interface ExtractResult {
  code: string            // 整理后的验证码（如 "482917" / "4F8B2C1A"）
  rawCode: string         // 原文里的原始片段（如 "482 917" / "4F8B-2C1A"）
  span: { start: number; end: number } // 原文码点起止位置
  provider: string | null // 提取出的服务商或发件方（如 "GitHub"、"招商银行"）
  domain: string | null   // WebOTP 绑定域名（如 "github.com"）
  expiresIn: number | null // 相对有效期，统一折算成秒（如 300）
  intent: string | null   // "login" | "register" | "payment" | "reset_password" | "bind" | "verify" | null
  confidence: number      // 仅用于展示的概率 sigmoid(logit / 1024)
}
```

## 常用配置 `Options`

- `allowBareCode`（默认 `false`）：整条消息只有 4–8 位纯数字时要不要认。默认关闭，避免随便收到一串数字就误触发自动填充。
- `alphanumeric`（默认 `true`）：开启 5–8 位 ASCII 字母+数字混合码提取（仅认连字符分组，且走更高的独立阈值）。
- `format`（`"text" | "html" | "auto"`，默认 `"text"`）：指定按纯文本还是 HTML 邮件处理。
- `maxLength`（默认纯文本 `4096` / HTML `262144`）：硬上限，保证最坏情况下也是线性耗时。

## 灰区脱敏兜底 `escalation()`

当 `analysis.decision === "uncertain"` 时，调用 `analysis.escalation()` 会生成一段脱敏后的文本，方便你再交给端侧 Apple Intelligence 或云端模型判断，同时不用担心把真码发出去：

1. 先转义原文里本来就带有的 `⟦C...⟧` 和 `[C...]`，防止恶意短信伪造候选占位符；
2. 把合格的候选替换成 `⟦C1⟧`..`⟦Cn⟧`；
3. 把其余所有数字统一替换成 `'0'`；
4. 用 `<untrusted_message>...</untrusted_message>` 包裹起来；
5. 模型选完编号后，`escalation.resolve(label)` 只认 `candidateMap` 里的 key，模型既看不到真码，也没法胡编一个不存在的数字。
