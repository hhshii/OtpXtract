---
layout: home

hero:
  name: OtpXtract
  text: Local OTP extraction that knows when to stay quiet
  tagline: Pull verification codes out of SMS and raw HTML emails locally. One 12.6 KB gzipped model, no regex, no network calls, identical results in TypeScript, Swift, Python, and Kotlin.
  image:
    light: /logo.svg
    dark: /logo-dark.svg
    alt: OtpXtract
  actions:
    - theme: brand
      text: Get started
      link: /guide/getting-started
    - theme: alt
      text: API reference
      link: /guide/api
    - theme: alt
      text: Benchmarks
      link: /benchmark

features:
  - title: Quiet on non-OTP numbers
    details: Regex parsers love grabbing order IDs, lobby door codes, and 2FA backup lists. OtpXtract combines hard structural vetoes with integer tree thresholds calibrated to 0 false accepts across 5,159 tricky negative messages.
  - title: Same output in 4 languages
    details: Native TypeScript, Swift (no Foundation), Python, and Kotlin runtimes share one binary model with frozen Unicode 15.1 tables. Differential fuzzing checks that all four agree bit-for-bit.
  - title: 12.6 KB and synchronous
    details: No WASM boot step, no async init, no third-party dependencies. Load it in a browser, Cloudflare Worker, iOS extension, or Android app and call it inline. On an Apple M2 Pro, Core 257 median extractCode latency is 1.79 µs in Swift, 2.17 µs in Kotlin, and 2.71 µs in TypeScript (Bun).
  - title: More than the bare digits
    details: Returns the sender/provider, expiry in seconds, WebOTP domain, and intent alongside the code, and parses raw HTML emails directly. Ambiguous messages can mask all digits via escalation() before calling an LLM.
---

<ClientOnly>
  <OtpPlayground lang="en" />
</ClientOnly>
