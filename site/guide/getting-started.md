<script setup>
import SdkTabs from '@theme/components/SdkTabs.vue'
</script>

# Getting started {#getting-started}

Pass an SMS, notification, or HTML email string to OtpXtract and get the verification code synchronously. Runs locally in memory with zero network calls and zero dependencies.

## Install and run {#install}

<SdkTabs guide>

<!-- @include: @/.vitepress/snippets/sdks.md -->

<template #typescriptGuide>

Works in Node.js 18+, Bun, Deno, browsers, and edge runtimes. For Node.js, save the snippet as `demo.mjs` and run `node demo.mjs`.

</template>

<template #swiftGuide>

For a local package, extract the source into `OtpXtract` next to `Package.swift`, add `.package(path: "OtpXtract")` to `dependencies`, and link the product to your target:

```swift
.product(name: "OtpXtract", package: "OtpXtract")
```

</template>

<template #pythonGuide>

Pure standard library (Python 3.9+). Save the snippet as `demo.py` and run `python demo.py`.

</template>

<template #kotlinGuide>

Add `includeBuild` in `settings.gradle.kts` and `implementation` in your module's `build.gradle.kts`, then sync Gradle. Works on JVM 17+ and Android.

</template>

</SdkTabs>

## Return values {#result}

`extractCode("Your code is 482 910.")` returns `"482910"`. Separators are stripped and leading zeros are preserved — always keep the result as a `string`, never parse it as an integer.

Non-OTP messages such as `Your order #918273 has shipped.` return `null` (`nil` in Swift, `None` in Python). Only messages with an `accept` decision return a code.

## Pick an API {#choose}

| Goal | Function |
| --- | --- |
| Code string only | `extractCode` / `extract_code` |
| Code + provider, domain, expiry, intent | `extract` |
| Raw HTML email input | `extractHtml` / `extract_html` |
| Full 3-state triage (`accept` / `uncertain` / `reject`) + masking | `analyze` / `analyzeHtml` |

Next: [Try interactive examples](./examples) · [Read the API reference](./api)

## Bundle size & cross-platform parity {#integration}

For plain-text-only JS bundles (browser extensions, Workers), import from `otpxtract/code` (27.0 KiB gzip). For HTML email and structured metadata, import from `otpxtract` (36.4 KiB gzip). Both bundle the model and work offline.

TypeScript, Swift, Python, and Kotlin embed the same `.otpx` model and produce bit-exact identical results for the same version and options. [See benchmarks](../benchmark).
