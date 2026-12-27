# API reference {#api}

All calls are synchronous. Use `OTPX` in Swift and `OtpXtract` in Kotlin. Python uses snake_case. [Run an example](./examples) with your SDK.

## Entry points {#entry-points}

| API | Return value |
| --- | --- |
| `extractCode` / `extract_code` | A string on `accept`, otherwise `null` (`nil` in Swift, `None` in Python). |
| `extract` | An `ExtractResult` on `accept`, otherwise empty. |
| `analyze` | An `Analysis` with `decision`, `result`, `reasons` and `candidates`. |
| `extractHtml` / `extract_html`<br>`analyzeHtml` / `analyze_html` | Like `extract` and `analyze`, with the HTML parser enabled. |

For plain text in JavaScript, `otpxtract/code` exports `extractCode` and `createCodeExtractor`. Use `otpxtract` for HTML or structured results.

## ExtractResult {#extractresult}

| Field | Meaning |
| --- | --- |
| `code` | Normalized string, such as `"051732"`. Keep leading zeros. |
| `rawCode` / `raw_code` | Original match with separators, such as `"482 910"`. |
| `span` | Unicode code point offsets, with `start` inclusive and `end` exclusive. For HTML, offsets refer to the parsed text. In JavaScript use `Array.from(text).slice(start, end)` for plain text. |
| `provider` | Service name inferred from the message, if present. |
| `domain` | Domain from a WebOTP line such as `@github.com #482917`. |
| `expiresIn` / `expires_in` | Relative duration in seconds. `600` means ten minutes. |
| `intent` | Detected purpose, such as `login`, `payment` or `verify`. |
| `confidence` | Display score from 0 to 1. Use `decision` for control flow. |

## Options {#options}

Pass options as the second argument. The defaults below apply to the embedded model.

- `allowBareCode` / `allow_bare_code` (`false`) — Accept standalone 4–8 digit codes. Enable only when the input is known to contain codes.
- `alphanumeric` (`true`) — Allow 5–8 ASCII characters with both letters and numbers, including `4F8B-2C1A`.
- `format` (`text`) — Choose `text`, `html` or `auto`. Use `html` for known email markup.
- `maxLength` / `max_length` (`4096` / HTML `262144`) — Limit in Unicode scalars. Longer messages yield `reject` with `input_too_long`.

## Decisions and review {#analysis}

`accept` supplies a result. `uncertain` calls for confirmation. `reject` leaves the field empty. `bestGuess` is diagnostic. Each candidate includes a Q10 `logit` and a `vetoes` bitmask.

For `uncertain`, `analysis.escalation()` can return a masked message or `null`. `maskedText` replaces eligible candidates with tags and other decimal digits with zero. Names and other text may remain. Keep `candidateMap` and `candidateResults` local.

`resolve("C1")` looks up a code by label. `resolveResult("C1")` returns the full result and `analysis.metadata(code)` looks up a candidate. Unknown labels return `null`.

The npm package supports `resolve(label)`. The source build also includes `candidateResults`, `resolveResult` and `metadata`.

| TypeScript / Kotlin | Swift | Python |
| --- | --- | --- |
| `maskedText` | `maskedText` | `masked_text` |
| `resolveResult(label)` | `resolveResult(label)` | `resolve_result(label)` |
| `metadata(code)` | `metadata(forCode:)` | `metadata(code)` |

## Extractor {#extractor}

Load a custom `.otpx` from bytes with the constructor for your runtime. [Model format](./architecture#model).

| SDK | API |
| --- | --- |
| TypeScript | `createExtractor(bytes)` |
| Swift | `try Extractor(modelBytes: bytes)` |
| Python | `create_extractor(data)` |
| Kotlin | `Extractor.fromBytes(bytes)` |
