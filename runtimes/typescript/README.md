# otpxtract (TypeScript / JavaScript)

Zero-dependency, synchronous, no-regex OTP extraction for browsers, Cloudflare Workers, Node.js, Bun, Deno, and React Native (Hermes). Ships a single embedded 12.3 KB (gzip) integer GBDT model covering 30+ languages and raw HTML emails.

Docs & live playground: https://otpxtract.pages.dev

## Requirements

- Node.js 18+, Bun, Deno, modern browsers, or Edge Workers
- Dual ESM (`import`) and CommonJS (`require`) with matching `.d.ts` and `.d.cts` type declarations
- Zero runtime dependencies, `sideEffects: false`

## Installation

```bash
npm install otpxtract
```

Or install directly from a GitHub Release tarball:

```bash
npm install https://github.com/hhshii/OtpXtract/releases/download/v0.0.2/otpxtract-0.0.2.tgz
```

## Quick start

```ts
import { extractCode, extract, analyze, extractHtml } from "otpxtract";

// 1. Bare code only (returns null unless it clears the accept threshold)
extractCode("Your GitHub verification code is 482917. Expires in 10 minutes.");
// -> "482917"

// 2. Code + provider, expiry (seconds), WebOTP domain, intent, span
extract("【招商银行】您的登录验证码为 605281，5分钟内有效，请勿泄露。");
// -> { code: "605281", rawCode: "605281", provider: "招商银行", expiresIn: 300, intent: "login", ... }

// 3. Raw HTML emails (strips styles/scripts/hidden blocks, keeps font-size/bold cues)
extractHtml("<html><body><p>Code:</p><b style='font-size:28px'>739205</b></body></html>");
// -> { code: "739205", ... }

// 4. 3-state triage + masked escalation() for optional LLM fallback
const analysis = analyze(rawMessage, { format: "auto" });
if (analysis.decision === "uncertain") {
  const esc = analysis.escalation();
  // esc.maskedText replaces candidates with ⟦C1⟧..⟦Cn⟧ and zeroes all remaining Unicode decimal digits
  const chosen = esc?.resolve("C1");
  const full = esc?.resolveResult("C1"); // ExtractResult with provider, domain, expiresIn, intent
  // Or look up metadata by code: analysis.metadata(chosen)
}
```

CommonJS works out of the box too:

```js
const { extractCode, extract } = require("otpxtract");
const { extractCode: extractCodeLite } = require("otpxtract/code");
```

## Entrypoints & bundle size

| Import | What's included | Consumer bundle (min / gzip) |
| :--- | :--- | ---: |
| `otpxtract/code` | Plain-text `extractCode` & `createCodeExtractor` (no HTML tokenizer or metadata extractors) | 51.0 KB / 26.0 KB |
| `otpxtract` | Full API (`extractCode`, `extract`, `analyze`, `extractHtml`, `analyzeHtml`, `createExtractor`) | 73.6 KB / 36.1 KB |

Both sizes include the embedded 30-language `.otpx` model.

## API overview

| Function | Returns | Purpose |
| :--- | :--- | :--- |
| `extractCode(text, options?)` | `string \| null` | Fast path returning only the code on `accept`. |
| `extract(text, options?)` | `ExtractResult \| null` | Code plus `rawCode`, `span`, `provider`, `domain`, `expiresIn`, `intent`, `confidence`. |
| `analyze(text, options?)` | `Analysis` | Full `decision` (`"accept" \| "uncertain" \| "reject"`), scored `candidates`, `reasons`, `escalation()`. |
| `extractHtml(html, options?)` | `ExtractResult \| null` | Shorthand for `extract(html, { ...options, format: "html" })`. |
| `analyzeHtml(html, options?)` | `Analysis` | Shorthand for `analyze(html, { ...options, format: "html" })`. |
| `createExtractor(modelBytes?)` | `Extractor` | Load a custom `.otpx` `Uint8Array` synchronously with zero filesystem I/O. |

### `Options`

```ts
interface Options {
  allowBareCode?: boolean;           // Default: false
  alphanumeric?: boolean;            // Default: true (strict 5-8 char ASCII alnum)
  maxLength?: number;                // Default: 4096 (text) / 262144 (HTML)
  format?: "text" | "html" | "auto"; // Default: "text"
}
```

## CLI

```bash
npx otpxtract "Your GitHub verification code is 482917."
cat email.html | npx otpxtract --html
cat messages.jsonl | npx otpxtract --jsonl
```

Pass `--model path/to/custom.otpx` to override the embedded model.

## Build from source

Requires Bun:

```sh
cd runtimes/typescript
bun run build
npm pack --dry-run
```

## License

MIT. See [LICENSE](LICENSE).
