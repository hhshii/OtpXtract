<script setup>
import BenchmarkView from '@theme/components/BenchmarkView.vue'
</script>

# 基准测试 {#benchmarks}

在核心集的 257 条消息中，OtpXtract 正确提取了全部 144 条正样本的验证码。在另一个包含 5,159 条无验证码消息的测试集中，误报为 0。这些数字仅描述[仓库评测报告](https://github.com/hhshii/OtpXtract/blob/main/benchmark/reports/latest.json)中的样本。

## 按消息类型查看准确性 {#accuracy}

召回率为正确提取数除以含验证码的消息数。误报包括提取到错误验证码，以及从没有验证码的消息里提取出数字或字母串。

<BenchmarkView />

## 耗时与体积 {#performance}

测试环境为 Apple M2 Pro，使用 257 条核心消息。单位为微秒（µs），p50 是中位数，p99 是第 99 百分位。JavaScript 包体积已包含模型。

<BenchmarkView performance />

## 本地复现 {#reproduce}

在仓库根目录执行。需要 Python 3.9+、Bun、Swift 6+、Kotlin 2+ 和 JDK 17+。脚本会测试本机可用的运行时。

<!-- @include: @/.vitepress/snippets/benchmark.md -->

[测试消息](https://github.com/hhshii/OtpXtract/tree/main/benchmark/corpus) · [工作原理](./guide/architecture)
