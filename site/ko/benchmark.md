<script setup>
import BenchmarkView from '@theme/components/BenchmarkView.vue'
</script>

# 벤치마크 {#benchmarks}

핵심 메시지 257개 중 인증 코드가 포함된 144개 모두에서 올바른 코드를 추출했습니다. 별도의 인증 코드가 없는 메시지 5,159개에서 오탐은 0건이었습니다. 이 수치는 [저장소 보고서](https://github.com/hhshii/OtpXtract/blob/main/benchmark/reports/latest.json)의 테스트 데이터 기준입니다.

## 메시지 유형별 정확도 {#accuracy}

재현율은 코드가 포함된 메시지 중 올바른 코드를 추출한 비율입니다. 오탐에는 틀린 코드를 반환한 경우와 코드가 없는 메시지에서 코드를 반환한 경우가 포함됩니다.

<BenchmarkView />

## 실행 시간과 크기 {#performance}

Apple M2 Pro에서 핵심 메시지 257개로 측정했습니다. 단위는 마이크로초(µs)이며 p50은 중앙값, p99는 99백분위수입니다. JavaScript 크기는 모델을 포함합니다.

<BenchmarkView performance />

## 결과 재현 {#reproduce}

저장소 루트에서 실행하세요. Python 3.9+, Bun, Swift 6+, Kotlin 2+, JDK 17+가 필요합니다. 사용 가능한 런타임을 측정합니다.

<!-- @include: @/.vitepress/snippets/benchmark.md -->

[테스트 메시지](https://github.com/hhshii/OtpXtract/tree/main/benchmark/corpus) · [작동 원리](./guide/architecture)
