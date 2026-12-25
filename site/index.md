---
layout: home

hero:
  name: OtpXtract
  text: Deterministic On-Device OTP Extraction
  tagline: 12.5 KB gzipped model. Zero dependencies. Zero regex. 5 µs on-device OTP extraction with zero false accepts across 30+ languages and HTML emails.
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
    details: Calibrated in integer logit space with monotonic GBDT constraints and structural vetoes. 0 false accepts across 5,159 adversarial negatives and 6,083 total benchmark messages.
  - title: Bit-Exact Across 4 Runtimes
    details: Native, zero-dependency TypeScript, Swift (Zero-Foundation SwiftPM), Python, and Kotlin runtimes verified bit-identical by differential fuzzing.
  - title: Tiny & Synchronous
    details: 12.5 KB gzipped .otpx model (Unicode 15.1 Canon tables, 1,591-entry lexicon, 72 integer trees). Runs synchronously in ~5 µs across browsers, Workers, iOS, and Android.
  - title: Structured Output & HTML
    details: Extracts code, provider, domain, expiresIn (seconds), intent, and raw HTML emails—plus a safe masked escalation() protocol for optional LLM fallback.
---

<ClientOnly>
  <OtpPlayground lang="en" />
</ClientOnly>
