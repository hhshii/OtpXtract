<script setup>
import BenchmarkView from '@theme/components/BenchmarkView.vue'
</script>

# Benchmarks {#benchmarks}

Evaluated on 6,083 zero-leakage holdout messages across SMS, notifications, and raw HTML emails. All numbers below are loaded directly from [latest.json](https://github.com/hhshii/OtpXtract/blob/main/benchmark/reports/latest.json).

## Accuracy comparison {#accuracy}

Each cell shows **false accepts / recall**. False accepts count both wrong codes extracted from OTP messages and any code extracted from negative messages.

<BenchmarkView />

## Runtime latency & bundle size {#performance}

Measured on Apple M2 Pro (Core 257 and 5,159 Extended Negatives). Latency is in microseconds (`µs`); JS bundle sizes include the embedded 30-language model.

<BenchmarkView performance />

## Reproduce locally {#reproduce}

Run from the repository root with Python 3.9+, Bun, Swift 6+, Kotlin 2+, and JDK 17+ (any missing runtime is skipped):

<!-- @include: @/.vitepress/snippets/benchmark.md -->

[Evaluation corpus](https://github.com/hhshii/OtpXtract/tree/main/benchmark/corpus) · [How it works](./guide/architecture)
