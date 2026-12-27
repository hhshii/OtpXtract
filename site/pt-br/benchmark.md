<script setup>
import BenchmarkView from '@theme/components/BenchmarkView.vue'
</script>

# Desempenho {#benchmarks}

Nos 257 casos principais, o OtpXtract extraiu corretamente os 144 códigos esperados. Em outro conjunto com 5.159 mensagens sem código, houve 0 falsos positivos. Os números se referem aos casos do [relatório do repositório](https://github.com/hhshii/OtpXtract/blob/main/benchmark/reports/latest.json).

## Precisão por tipo de mensagem {#accuracy}

A revocação é a proporção de códigos corretos entre as mensagens com código. Falsas aceitações incluem códigos incorretos e detecções em mensagens sem código.

<BenchmarkView />

## Latência e tamanho {#performance}

Teste com as 257 mensagens principais em um Apple M2 Pro. Tempos em microssegundos (µs). p50 é a mediana e p99 é o percentil 99. O tamanho dos pacotes JavaScript inclui o modelo.

<BenchmarkView performance />

## Reproduzir os resultados {#reproduce}

Execute na raiz do repositório com Python 3.9+, Bun, Swift 6+, Kotlin 2+ e JDK 17+. O script mede os ambientes disponíveis.

<!-- @include: @/.vitepress/snippets/benchmark.md -->

[Mensagens de teste](https://github.com/hhshii/OtpXtract/tree/main/benchmark/corpus) · [Como funciona](./guide/architecture)
