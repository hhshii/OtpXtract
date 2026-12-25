# otpxtract

Local, zero-dependency, no-regex OTP extraction for SMS, notifications, and raw HTML emails. Runs synchronously in browsers, Cloudflare Workers, Node.js, Bun, Deno, and React Native with a single embedded 12.3 KB (gzip) integer GBDT model covering 30+ languages.

Docs & live playground: https://otpxtract.pages.dev

## Install

```bash
npm install otpxtract
```

## Quick start

```ts
import { extractCode, extract, analyze, extractHtml } from "otpxtract";

// 1. Just the code (returns null unless high-confidence accept)
extractCode("Your GitHub verification code is 482917. Expires in 10 minutes.");
// -> "482917"

// 2. Code + provider, expiry (seconds), WebOTP domain, intent, span
extract("【招商银行】您的登录验证码为 605281，5分钟内有效，请勿泄露。");
// -> { code: "605281", provider: "招商银行", expiresIn: 300, intent: "login", ... }

// 3. Raw HTML emails (strips styles/scripts/hidden blocks, keeps font-size/bold cues)
extractHtml("<html><body><p>Code:</p><b style='font-size:28px'>739205</b></body></html>");
// -> { code: "739205", ... }

// 4. Full 3-state analysis + safe masked escalation() for optional LLM fallback
const analysis = analyze(rawMessage);
if (analysis.decision === "uncertain") {
  const esc = analysis.escalation();
  // esc.maskedText replaces digits with '0' and candidates with ⟦C1⟧..⟦Cn⟧
}
```

## Entrypoints

| Import | Use case | Bundled size (min / gzip) |
| :--- | :--- | ---: |
| `otpxtract/code` | Plain-text `extractCode` only | ~51 KB / ~26 KB |
| `otpxtract` | Full API (`extract`, `analyze`, HTML emails, `provider`, `expiresIn`, `escalation`) | ~74 KB / ~36 KB |

Both ESM (`import`) and CommonJS (`require`) are supported out of the box with matching `.d.ts` and `.d.cts` type definitions.

## CLI

```bash
npx otpxtract "Your verification code is 482917."
```

## License

MIT
