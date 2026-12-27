<script setup>
import BenchmarkView from '@theme/components/BenchmarkView.vue'
</script>

# ベンチマーク {#benchmarks}

コア 257 件のうち認証コードを含む 144 件すべてで正しいコードを抽出しました。別のコードなし 5,159 件での誤検出は 0 件です。[リポジトリの測定結果](https://github.com/hhshii/OtpXtract/blob/main/benchmark/reports/latest.json)に含まれるテストデータでの値です。

## メッセージ別の精度 {#accuracy}

再現率はコードを含むメッセージのうち正しく抽出した割合です。誤検出数は誤ったコードを返した件数とコードのないメッセージで抽出した件数の合計です。

<BenchmarkView />

## 処理時間とサイズ {#performance}

Apple M2 Pro でコア 257 件を測定。単位はマイクロ秒（µs）、p50 は中央値、p99 は 99 パーセンタイルです。JavaScript のサイズにはモデルを含みます。

<BenchmarkView performance />

## 結果を再現する {#reproduce}

リポジトリのルートで実行します。Python 3.9+、Bun、Swift 6+、Kotlin 2+、JDK 17+ を用意してください。利用できる実行環境だけを測定します。

<!-- @include: @/.vitepress/snippets/benchmark.md -->

[テストデータ](https://github.com/hhshii/OtpXtract/tree/main/benchmark/corpus) · [仕組み](./guide/architecture)
