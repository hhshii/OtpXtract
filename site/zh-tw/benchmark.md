<script setup>
import BenchmarkView from '@theme/components/BenchmarkView.vue'
</script>

# 效能測試 {#benchmarks}

在 257 則核心訊息中，OtpXtract 正確擷取了全部 144 則含驗證碼的訊息。在另一組 5,159 則無驗證碼訊息中，誤報為 0。這些數字僅適用於[儲存庫評測報告](https://github.com/hhshii/OtpXtract/blob/main/benchmark/reports/latest.json)中的樣本。

## 各訊息類型的準確度 {#accuracy}

召回率是正確擷取數除以含驗證碼的訊息數。誤報包含擷取到錯誤的驗證碼，以及從無驗證碼訊息擷取到代碼。

<BenchmarkView />

## 耗時與大小 {#performance}

在 Apple M2 Pro 測試 257 則核心訊息。單位為微秒（µs），p50 是中位數，p99 是第 99 百分位數。JavaScript 套件大小已包含模型。

<BenchmarkView performance />

## 重現結果 {#reproduce}

在儲存庫根目錄執行。需要 Python 3.9+、Bun、Swift 6+、Kotlin 2+ 和 JDK 17+。腳本會測試可用的執行環境。

<!-- @include: @/.vitepress/snippets/benchmark.md -->

[測試訊息](https://github.com/hhshii/OtpXtract/tree/main/benchmark/corpus) · [運作原理](./guide/architecture)
