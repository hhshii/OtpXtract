<script setup>
import BenchmarkView from '@theme/components/BenchmarkView.vue'
</script>

# Rendimiento {#benchmarks}

En la prueba principal de 257 mensajes, OtpXtract acertó los 144 códigos. En otra prueba de 5159 mensajes sin código hubo 0 falsos positivos. Las cifras corresponden a los casos del [informe del repositorio](https://github.com/hhshii/OtpXtract/blob/main/benchmark/reports/latest.json).

## Precisión por tipo de mensaje {#accuracy}

La exhaustividad mide la proporción de códigos correctos entre los mensajes que contienen uno. Las falsas aceptaciones incluyen códigos erróneos y coincidencias en mensajes sin código.

<BenchmarkView />

## Latencia y tamaño {#performance}

Prueba principal de 257 mensajes en un Apple M2 Pro. Los tiempos se expresan en microsegundos (µs). p50 es la mediana y p99 el percentil 99. Los tamaños de JavaScript incluyen el modelo.

<BenchmarkView performance />

## Reproducir las pruebas {#reproduce}

Ejecuta estos comandos desde la raíz del repositorio con Python 3.9+, Bun, Swift 6+, Kotlin 2+ y JDK 17+. Se miden los entornos disponibles.

<!-- @include: @/.vitepress/snippets/benchmark.md -->

[Mensajes de prueba](https://github.com/hhshii/OtpXtract/tree/main/benchmark/corpus) · [Cómo funciona](./guide/architecture)
