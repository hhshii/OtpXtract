# API reference

All four runtimes expose the same three layers, from a one-liner that returns a string to a full diagnostic view.

## Choosing an entry point

| Layer | Function (TS / Swift / Kotlin / Python) | Returns | When to reach for it |
| :--- | :--- | :--- | :--- |
| Simple | `extractCode` / `extract_code` | `string \| null` | You just want the code (only returns on `accept`). |
| Standard | `extract` | `ExtractResult \| null` | You also want `provider`, `domain`, `expiresIn`, `intent`, and `span`. |
| Full | `analyze` | `Analysis` | You need the 3-state `decision` (`accept` / `uncertain` / `reject`), raw Q10 logits, veto reasons, or `escalation()`. |
| HTML | `extractHtml` / `analyzeHtml` | Same as above | Raw HTML emails. Runs a single-pass streaming tokenizer that preserves bold/font-size/centered layout cues while dropping scripts, styles, and hidden blocks. |
| Custom model | `createExtractor(bytes)` / `Extractor(modelBytes:)` | `Extractor` | Load a custom or updated `.otpx` byte array synchronously without touching the filesystem. |

## `ExtractResult`

```ts
interface ExtractResult {
  code: string            // Compact normalized code (e.g. "482917" or "4F8B2C1A")
  rawCode: string         // Exact slice from the source text (e.g. "482 917" or "4F8B-2C1A")
  span: { start: number; end: number } // Codepoint offsets in the source text
  provider: string | null // Sender or service name (e.g. "GitHub", "招商银行")
  domain: string | null   // WebOTP domain when present (e.g. "github.com")
  expiresIn: number | null // Validity duration in seconds (e.g. 300)
  intent: string | null   // "login" | "register" | "payment" | "reset_password" | "bind" | "verify" | null
  confidence: number      // Display probability sigmoid(logit / 1024)
}
```

## `Options`

- `allowBareCode` (`boolean`, default `false`): Allow messages that contain nothing except a 4–8 digit number. Left off by default so a stray numeric message never triggers autofill.
- `alphanumeric` (`boolean`, default `true`): Allow 5–8 char ASCII mixed letter+digit codes (hyphen-only grouping, checked against a stricter logit bar).
- `format` (`"text" | "html" | "auto"`, default `"text"`): Pick plain-text or streaming HTML extraction.
- `maxLength` (`number`, default `4096` for text / `262144` for HTML): Hard input cap to keep runtime strictly linear.

## Safe LLM fallback (`escalation()`)

When `analysis.decision === "uncertain"`, `analysis.escalation()` builds a redacted prompt payload you can hand to Apple Intelligence or a cloud LLM without exposing the actual OTP:

1. Any literal `⟦C...⟧` or `[C...]` already in the SMS is escaped so untrusted text cannot forge candidate markers.
2. Eligible candidates are swapped out for `⟦C1⟧`..`⟦Cn⟧`.
3. Every remaining digit in the message becomes `'0'`.
4. The body is wrapped in `<untrusted_message>...</untrusted_message>`.
5. `escalation.resolve(label)` only looks up keys inside `candidateMap`, so the LLM never sees the real digits and cannot invent a code that wasn't there.
