<script setup>
import BenchmarkView from '@theme/components/BenchmarkView.vue'
</script>

# Performances {#benchmarks}

Sur les 257 messages du jeu principal, OtpXtract a retrouvé les 144 codes attendus. Sur un jeu distinct de 5 159 messages sans code, il y a eu 0 fausse acceptation. Ces chiffres portent sur les cas du [rapport du dépôt](https://github.com/hhshii/OtpXtract/blob/main/benchmark/reports/latest.json).

## Précision par type de message {#accuracy}

Le rappel mesure la proportion de codes corrects parmi les messages contenant un code. Les fausses acceptations comprennent les codes erronés et les détections dans les messages sans code.

<BenchmarkView />

## Latence et taille {#performance}

Mesures sur les 257 messages principaux avec un Apple M2 Pro, en microsecondes (µs). p50 est la médiane et p99 le 99ᵉ centile. Les tailles JavaScript incluent le modèle.

<BenchmarkView performance />

## Reproduire les mesures {#reproduce}

À la racine du dépôt, utilisez Python 3.9+, Bun, Swift 6+, Kotlin 2+ et JDK 17+. Le script mesure les environnements disponibles.

<!-- @include: @/.vitepress/snippets/benchmark.md -->

[Jeux de test](https://github.com/hhshii/OtpXtract/tree/main/benchmark/corpus) · [Fonctionnement](./guide/architecture)
