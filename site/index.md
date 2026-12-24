---
layout: home

hero:
  name: OtpXtract
  text: Deterministic On-Device OTP Extraction
  tagline: 16 KB gzipped model. Zero dependencies. Zero regex. Zero false accepts across 30+ languages and raw HTML emails.
  image:
    light: /logo.svg
    dark: /logo-dark.svg
    alt: OtpXtract
  actions:
    - theme: brand
      text: Get Started
      link: /guide/getting-started
    - theme: alt
      text: API Reference
      link: /guide/api
    - theme: alt
      text: Benchmark
      link: /benchmark

features:
  - title: Zero-FA Safety First
    details: Calibrated in integer logit space with monotonic GBDT constraints and structural vetoes. 0 false accepts across 3,359 adversarial negatives.
  - title: Bit-Exact Across 4 Runtimes
    details: Native, zero-dependency TypeScript, Swift (Zero-Foundation SwiftPM), Python, and Kotlin runtimes verified bit-identical by differential fuzzing.
  - title: Tiny & Synchronous
    details: 16.3 KB gzipped .otpx model (Unicode 15.1 Canon tables, 1,591-entry lexicon, 72 integer trees). Runs synchronously in browsers, Workers, iOS extensions, and Android.
  - title: Structured Output & HTML
    details: Extracts code, provider, domain, expiresIn (seconds), intent, and raw HTML emails—plus a safe masked escalation() protocol for optional LLM fallback.
---

<ClientOnly>
  <OtpPlayground lang="en" />
</ClientOnly>
