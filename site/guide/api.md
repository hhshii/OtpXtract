# API reference {#api}

All functions are synchronous. Names use `camelCase` in TypeScript/JS, Swift (`OTPX.*`), and Kotlin (`OtpXtract.*`), and `snake_case` in Python.

## Functions {#entry-points}

| Function | Returns |
| --- | --- |
| `extractCode` / `extract_code` | Code `string` on `accept`; otherwise `null` (`nil` in Swift, `None` in Python). |
| `extract` | `ExtractResult` on `accept`; otherwise `null` (`nil` / `None`). |
| `analyze` | `Analysis` object with `decision`, `result`, `reasons`, and `candidates`. |
| `extractHtml` / `extract_html`<br>`analyzeHtml` / `analyze_html` | Same as `extract` and `analyze`, with `format: "html"` preset. |

In JavaScript/TypeScript, `otpxtract/code` exports only `extractCode` and `createCodeExtractor` for smaller plain-text bundles. Import from `otpxtract` for HTML and full analysis.

## ExtractResult {#extractresult}

| Field | Type / description |
| --- | --- |
| `code` | Normalized string (`"051732"`). Leading zeros preserved, separators removed. |
| `rawCode` / `raw_code` | Original matched substring (`"482 910"`). |
| `span` | `{ start, end }` Unicode code point offsets (`start` inclusive, `end` exclusive). For HTML, offsets apply to extracted plain text. In JS plain text, slice with `Array.from(text).slice(start, end)`. |
| `provider` | Inferred sender/service name (e.g. `"GitHub"`), or `null`. |
| `domain` | Bound WebOTP domain (e.g. `"github.com"`), or `null`. |
| `expiresIn` / `expires_in` | Relative lifetime in seconds (e.g. `600` for 10 minutes), or `null`. |
| `intent` | Detected action (`"login"`, `"payment"`, `"verify"`, etc.), or `null`. |
| `confidence` | `0..1` score for display. Branch application logic on `decision`, not `confidence`. |

## Options {#options}

Pass an optional second argument to override defaults:

| Option | Default | Behavior |
| --- | --- | --- |
| `allowBareCode` / `allow_bare_code` | `false` | Accept a message that contains only a 4–8 digit code. Enable only when the channel is OTP-only. |
| `alphanumeric` | `true` | Allow 5–8 ASCII alphanumeric codes with both letters and digits (e.g. `4F8B-2C1A`). |
| `format` | `"text"` | `"text"`, `"html"`, or `"auto"`. Pass `"html"` when you know the input is email markup. |
| `maxLength` / `max_length` | `4096` (HTML: `262144`) | Max Unicode code points. Longer inputs return `reject` with reason `input_too_long`. |

## Analysis & escalation {#analysis}

`analyze()` always returns one of three decisions:

- `accept` — `result` is populated. Safe to offer for autofill.
- `uncertain` — candidate found, context is weak. `result` is `null`; `bestGuess` holds the top candidate for diagnostics.
- `reject` — no valid OTP (`result` is `null`). `reasons` lists why (e.g. `order_ref`, `card_number`, `multi_code_conflict`).

Each item in `candidates` includes `logit` (fixed-point score scaled by `1024`) and `vetoes` (bitmask of exclusion rules; `0` means passed).

### Safe masking workflow (`uncertain`)

1. Call `const esc = analysis.escalation()`. Returns `null` if no eligible candidates exist.
2. Send `esc.maskedText` to a human reviewer or external LLM. Eligible candidates are replaced with `⟦C1⟧`, `⟦C2⟧`, and all other decimal digits are replaced with `0`. Keep `candidateMap` and `candidateResults` on device.
3. Map the chosen label back locally: `esc.resolve("C1")` returns the code string; `esc.resolveResult("C1")` returns the full `ExtractResult`. Unknown labels return `null`.

Use `analysis.metadata(code)` to look up an `ExtractResult` for any candidate code.

| TypeScript / Kotlin | Swift | Python |
| --- | --- | --- |
| `maskedText` | `maskedText` | `masked_text` |
| `resolveResult(label)` | `resolveResult(label)` | `resolve_result(label)` |
| `metadata(code)` | `metadata(forCode:)` | `metadata(code)` |

## Custom `.otpx` model {#extractor}

Load a custom binary model from bytes instead of the embedded default ([model format](./architecture#model)):

| SDK | Constructor |
| --- | --- |
| TypeScript | `createExtractor(bytes)` |
| Swift | `try Extractor(modelBytes: bytes)` |
| Python | `create_extractor(data)` |
| Kotlin | `Extractor.fromBytes(bytes)` |
