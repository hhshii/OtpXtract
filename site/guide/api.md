# API Reference

Every runtime implements the exact same three-tier API contract.

## Three API Levels

| Level | Function (TS / Swift / Kotlin / Python) | Returns | When to Use |
| :--- | :--- | :--- | :--- |
| **Simple** | `extractCode` / `extract_code` | `string \| null` | One-line OTP lookup (`accept` only). |
| **Standard** | `extract` | `ExtractResult \| null` | Code + `provider`, `domain`, `expiresIn`, `intent`, `span`, `confidence` (`accept` only). |
| **Full** | `analyze` | `Analysis` | Full 3-state `decision` (`accept` / `uncertain` / `reject`), scored candidates, reasons, and `escalation()`. |
| **HTML** | `extractHtml` / `analyzeHtml` | Same as above | Raw HTML email extraction via single-pass streaming tokenizer. |
| **Custom Model** | `createExtractor(bytes)` / `Extractor(modelBytes:)` | `Extractor` | Load a custom or updated `.otpx` binary synchronously without filesystem I/O. |

## `ExtractResult`

```ts
interface ExtractResult {
  code: string            // Normalized compact code (e.g. "482917" or "4F8B2C1A")
  rawCode: string         // Original slice from input (e.g. "482 917" or "4F8B-2C1A")
  span: { start: number; end: number } // Source codepoint offsets
  provider: string | null // Structural sender/service name (e.g. "GitHub", "招商银行")
  domain: string | null   // WebOTP domain when present (e.g. "github.com")
  expiresIn: number | null // Relative validity duration in seconds (e.g. 300)
  intent: string | null   // "login" | "register" | "payment" | "reset_password" | "bind" | "verify" | null
  confidence: number      // Display-only sigmoid(logit / 1024)
}
```

## `Options`

- `allowBareCode` (`boolean`, default `false`): Accept inputs containing only a valid 4–8 digit code.
- `alphanumeric` (`boolean`, default `true`): Enable strict 5–8 char ASCII mixed letter+digit OTPs (hyphen-only grouping, independent higher logit bar).
- `format` (`"text" | "html" | "auto"`, default `"text"`): Select plain-text or streaming HTML extraction.
- `maxLength` (`number`, default `4096` for text / `262144` for HTML): Hard upper bound to guarantee linear time.

## Safe LLM Escalation (`escalation()`)

When `analysis.decision === "uncertain"`, calling `analysis.escalation()` returns a masked payload designed for Apple Intelligence or external LLMs:

1. Literal `⟦C...⟧` and `[C...]` sequences in the message are escaped so untrusted SMS text cannot spoof candidate placeholders.
2. Eligible candidates are replaced with `⟦C1⟧`..`⟦Cn⟧`.
3. All other digits in the message are replaced with `'0'`.
4. The message is wrapped in `<untrusted_message>...</untrusted_message>` delimiters.
5. `escalation.resolve(label)` only resolves labels inside `candidateMap`, preventing an LLM from ever hallucinating or seeing the real OTP code.
