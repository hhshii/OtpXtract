<script setup>
import SdkTabs from '@theme/components/SdkTabs.vue'
</script>

# Getting started {#getting-started}

Pass a message to OtpXtract and get a code you can offer for autofill. It runs locally, even offline. Your app supplies the text and controls when to fill the field.

## Install and run {#install}

<SdkTabs guide>

<!-- @include: @/.vitepress/snippets/sdks.md -->

<template #typescriptGuide>

Save as `demo.mjs` and run `node demo.mjs`.

</template>

<template #swiftGuide>

In Xcode, add the repository URL under **Package Dependencies** and link the `OtpXtract` library to your app target. In SwiftPM, add the package above to `dependencies` and the following product to the target’s dependencies.

```swift
.product(name: "OtpXtract", package: "OtpXtract")
```

Run the example in `main.swift` of an executable target.

</template>

<template #pythonGuide>

Upgrade pip in a virtual environment with `python3 -m pip install -U pip` before installing. Save the example as `demo.py` and run `python3 demo.py`.

</template>

<template #kotlinGuide>

Save as `demo.kts` and run `kotlinc -classpath otpxtract.jar -script demo.kts`. For Android, place the JAR in `app/libs/` and add `implementation(files("libs/otpxtract.jar"))` inside `dependencies` in the app’s `build.gradle.kts`.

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

For a browser extension or Worker that only reads text, import `extractCode` from `otpxtract/code` (27.0 KiB gzip). For an inbox that also handles HTML, use `otpxtract` (36.4 KiB gzip). Both bundles include the model and run without a download at startup.

The Swift, Kotlin and Python SDKs use that same model. If you ship across platforms, you can reuse your message fixtures and expect the same decisions for the same version and options. [Compare accuracy and latency](../benchmark).
