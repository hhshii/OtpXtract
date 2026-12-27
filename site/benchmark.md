<script setup>
import BenchmarkView from '@theme/components/BenchmarkView.vue'
</script>

# Benchmarks {#benchmarks}

On the Core 257 set, OtpXtract returned the right code for all 144 positive messages. It returned no code for all 5,159 messages in the extended negative set. These figures describe the test cases in the [repository report](https://github.com/hhshii/OtpXtract/blob/main/benchmark/reports/latest.json).

## Accuracy by message type {#accuracy}

Recall counts correct codes out of messages containing a code. False accepts include wrong codes and any code returned on a negative message.

<BenchmarkView />

## Runtime and size {#performance}

Apple M2 Pro, Core 257. Times below are in microseconds (µs). p50 is the median and p99 is the 99th percentile. The JavaScript sizes include the model.

<BenchmarkView performance />

## Reproduce the results {#reproduce}

From the repository root, use Python 3.9+, Bun, Swift 6+, Kotlin 2+ and JDK 17+. The runner includes the runtimes it finds.

<!-- @include: @/.vitepress/snippets/benchmark.md -->

[Test messages](https://github.com/hhshii/OtpXtract/tree/main/benchmark/corpus) · [How it works](./guide/architecture)
