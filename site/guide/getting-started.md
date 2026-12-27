<script setup>
import SdkTabs from '@theme/components/SdkTabs.vue'
</script>

# Getting started {#getting-started}

Pass a message to OtpXtract and get a code you can offer for autofill. It runs locally, even offline. Your app supplies the text and controls when to fill the field.

## Install and run {#install}

<SdkTabs guide>

<!-- @include: @/.vitepress/snippets/sdks.md -->

<template #typescriptGuide>

In a browser project, use the example in your Vite or webpack entry file. For Node.js, save it as `demo.mjs` and run `node demo.mjs`.

</template>

<template #swiftGuide>

To use a local Swift package, unpack the source into `OtpXtract` next to your `Package.swift`. Add `.package(path: "OtpXtract")` to the package dependencies and the following product to your target.

```swift
.product(name: "OtpXtract", package: "OtpXtract")
```

Run the example in `main.swift` of an executable target.

</template>

<template #pythonGuide>

Save the example as `demo.py` and run `python demo.py`.

</template>

<template #kotlinGuide>

Put `includeBuild` in the root settings file and `implementation` in the app module’s dependencies. Sync Gradle, then run `Main.kt` on the JVM or call `extractCode` from your Android app.

</template>

</SdkTabs>

## Handle the result {#result}

The result is `"482910"`. Spaces disappear and leading zeros survive. Keep the code as a string when offering it to the user.

An order ID such as `Your order #918273 has shipped.` returns `null` (`nil` in Swift, `None` in Python). Leave the field available for manual entry. Only `accept` returns a code.

## Choose an API {#choose}

| You need | Call |
| --- | --- |
| A code string for autofill | `extractCode` / `extract_code` |
| The service, domain or expiry in seconds | `extract` |
| A code from an HTML email | `extractHtml` / `extract_html` |
| A decision and reasons for review | `analyze` |

[Try the examples](./examples) or check the [API reference](./api) for options and return types.

## Where it fits {#integration}

For a browser extension or Worker that only reads text, import `extractCode` from `otpxtract/code`. For HTML email and structured results, import from `otpxtract`. Both entries include the model and work offline.

The Swift, Kotlin and Python SDKs use that same model. If you ship across platforms, you can reuse your message fixtures and expect the same decisions for the same version and options. [Compare accuracy and latency](../benchmark).
