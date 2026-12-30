<script setup>
import BenchmarkView from '@theme/components/BenchmarkView.vue'
</script>

# 基准测试 {#benchmarks}

基于 6,083 条无泄漏留出测试消息评测，覆盖短信、通知与原始 HTML 邮件。以下数据直接读取自仓库报告 [latest.json](https://github.com/hhshii/OtpXtract/blob/main/benchmark/reports/latest.json)。

## 准确性对比 {#accuracy}

单元格格式为**误报数 / 召回率**。误报包含：在含验证码消息中提取出错误码，以及在无验证码消息中误提取出任意内容。

<BenchmarkView />

## 耗时与包体积 {#performance}

测试环境为 Apple M2 Pro（Core 257 与 5,159 条负样本集），延迟单位为微秒（`µs`）。JS 包体积已包含内置的 30 语种模型。

<BenchmarkView performance />

## 本地复现 {#reproduce}

在仓库根目录执行（需 Python 3.9+、Bun、Swift 6+、Kotlin 2+、JDK 17+，缺失的运行时会自动跳过）：

<!-- @include: @/.vitepress/snippets/benchmark.md -->

[测试语料](https://github.com/hhshii/OtpXtract/tree/main/benchmark/corpus) · [工作原理](./guide/architecture)
