<script setup lang="ts">
import { computed } from "vue";
import { useData } from "vitepress";
import report from "@benchmark-report";
import { useLocale } from "../useLocale";

defineProps<{ performance?: boolean; compact?: boolean }>();
const { lang } = useData();

const t = useLocale({
  root: {
    method: "Method",
    core: "Core (257)",
    negative: "5,159 Neg FA",
    mixed: "Alphanum (180)",
    html: "HTML (120)",
    messy: "Messy (200)",
    cellNote: "False accepts / Recall",
    keyword: "Keyword regex",
    digits: "Digit regex",
    runtime: "Runtime",
    artifact: "Artifact",
    raw: "Raw",
    gzip: "Gzip",
    negP50: "Negatives p50",
  },
  zh: {
    method: "方案",
    core: "核心 (257)",
    negative: "5,159 负样本误报",
    mixed: "字母数字 (180)",
    html: "HTML (120)",
    messy: "干扰消息 (200)",
    cellNote: "误报数 / 召回率",
    keyword: "关键词正则",
    digits: "纯数字正则",
    runtime: "运行时",
    artifact: "包 / 模型",
    raw: "原始大小",
    gzip: "Gzip",
    negP50: "负样本 p50",
  },
  "zh-tw": {
    method: "方案",
    core: "核心 (257)",
    negative: "5,159 負樣本誤報",
    mixed: "英數混合 (180)",
    html: "HTML (120)",
    messy: "干擾訊息 (200)",
    cellNote: "誤報數 / 召回率",
    keyword: "關鍵字正規表示式",
    digits: "數字正規表示式",
    runtime: "執行環境",
    artifact: "套件 / 模型",
    raw: "原始大小",
    gzip: "Gzip",
    negP50: "負樣本 p50",
  },
  ja: {
    method: "手法",
    core: "コア (257)",
    negative: "5,159 負例誤検出",
    mixed: "英数字 (180)",
    html: "HTML (120)",
    messy: "ノイズ (200)",
    cellNote: "誤検出数 / 再現率",
    keyword: "キーワード正規表現",
    digits: "数字正規表現",
    runtime: "ランタイム",
    artifact: "成果物",
    raw: "生サイズ",
    gzip: "Gzip",
    negP50: "負例 p50",
  },
  ko: {
    method: "방법",
    core: "핵심 (257)",
    negative: "5,159 음례 오탐",
    mixed: "영숫자 (180)",
    html: "HTML (120)",
    messy: "노이즈 (200)",
    cellNote: "오탐 수 / 재현율",
    keyword: "키워드 정규식",
    digits: "숫자 정규식",
    runtime: "런타임",
    artifact: "아티팩트",
    raw: "원본",
    gzip: "Gzip",
    negP50: "음례 p50",
  },
  es: {
    method: "Método",
    core: "Core (257)",
    negative: "5.159 neg. FA",
    mixed: "Alfanum. (180)",
    html: "HTML (120)",
    messy: "Ruido (200)",
    cellNote: "Falsas acept. / Exhaustividad",
    keyword: "Regex palabras clave",
    digits: "Regex dígitos",
    runtime: "Entorno",
    artifact: "Paquete",
    raw: "Sin compr.",
    gzip: "Gzip",
    negP50: "Negativos p50",
  },
  fr: {
    method: "Méthode",
    core: "Core (257)",
    negative: "5 159 nég. FA",
    mixed: "Alphanum. (180)",
    html: "HTML (120)",
    messy: "Bruit (200)",
    cellNote: "Fausses accept. / Rappel",
    keyword: "Regex mots-clés",
    digits: "Regex chiffres",
    runtime: "Runtime",
    artifact: "Artefact",
    raw: "Brut",
    gzip: "Gzip",
    negP50: "Négatifs p50",
  },
  "pt-br": {
    method: "Método",
    core: "Core (257)",
    negative: "5.159 neg. FA",
    mixed: "Alfanum. (180)",
    html: "HTML (120)",
    messy: "Ruído (200)",
    cellNote: "Falsas aceit. / Revocação",
    keyword: "Regex palavras-chave",
    digits: "Regex dígitos",
    runtime: "Runtime",
    artifact: "Artefato",
    raw: "Bruto",
    gzip: "Gzip",
    negP50: "Negativos p50",
  },
});

const baselineOrder = ["otpxtract_python", "parse_otp_message", "keyword_regex", "naive_regex"] as const;
const runtimeOrder = ["swift", "kotlin", "typescript", "python"] as const;

const methodNames = computed(() => ({
  otpxtract_python: "OtpXtract",
  parse_otp_message: "parse-otp-message",
  keyword_regex: t.value.keyword,
  naive_regex: t.value.digits,
}));

const runtimeNames = {
  swift: "Swift",
  kotlin: "Kotlin (JVM)",
  typescript: "TypeScript (Bun)",
  python: "Python 3",
};

const sizes = report.runtimes_perf.typescript?.sizes;
const pct = computed(() => new Intl.NumberFormat(lang.value, { style: "percent", maximumFractionDigits: 1 }));
const intFmt = computed(() => new Intl.NumberFormat(lang.value, { maximumFractionDigits: 0 }));
const usFmt = computed(() => new Intl.NumberFormat(lang.value, { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
const kibFmt = computed(() => new Intl.NumberFormat(lang.value, { minimumFractionDigits: 1, maximumFractionDigits: 1 }));
const kib = (bytes: number) => `${kibFmt.value.format(bytes / 1024)} KiB`;
const pair = (d: { fa: number; recall: number }) => `${intFmt.value.format(d.fa)} / ${pct.value.format(d.recall)}`;
const us = (d: { p50: number; p99: number }) => `${usFmt.value.format(d.p50)} / ${usFmt.value.format(d.p99)} µs`;
</script>

<template>
  <section v-if="!performance" class="bench">
    <div class="table-wrap" tabindex="0">
      <table>
        <thead>
          <tr>
            <th>{{ t.method }}</th>
            <th>{{ t.core }}</th>
            <th>{{ t.negative }}</th>
            <th>{{ t.mixed }}</th>
            <th>{{ t.html }}</th>
            <th v-if="!compact">{{ t.messy }}</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="key in baselineOrder"
            :key="key"
            :class="{ primary: key === 'otpxtract_python' }"
          >
            <td>{{ methodNames[key] }}</td>
            <td>{{ pair(report.baselines[key].core_257) }}</td>
            <td>{{ intFmt.format(report.baselines[key].extended_negatives.fa) }}</td>
            <td>{{ pair(report.baselines[key].alphanumeric_otp) }}</td>
            <td>{{ pair(report.baselines[key].email_html) }}</td>
            <td v-if="!compact">{{ pair(report.baselines[key].realworld_messy) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <p class="caption">{{ t.cellNote }}</p>
  </section>

  <div v-else class="bench">
    <div class="table-wrap" tabindex="0">
      <table>
        <thead>
          <tr>
            <th>{{ t.runtime }}</th>
            <th>extractCode (p50 / p99)</th>
            <th>analyze (p50 / p99)</th>
            <th>{{ t.negP50 }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="key in runtimeOrder" :key="key">
            <td>{{ runtimeNames[key] }}</td>
            <td>{{ us(report.runtimes_perf[key].core_257.extractCode_us) }}</td>
            <td>{{ us(report.runtimes_perf[key].core_257.analyze_us) }}</td>
            <td>{{ usFmt.format(report.runtimes_perf[key].extended_negatives.extractCode_us.p50) }} µs</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="table-wrap sizes-wrap" tabindex="0">
      <table>
        <thead>
          <tr>
            <th>{{ t.artifact }}</th>
            <th>{{ t.raw }}</th>
            <th>{{ t.gzip }}</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><code>model.otpx</code></td>
            <td>{{ kib(report.model.raw_bytes) }}</td>
            <td>{{ kib(report.model.gzip_bytes) }}</td>
          </tr>
          <template v-if="sizes">
            <tr>
              <td><code>otpxtract/code</code></td>
              <td>{{ kib(sizes.ts_code_min_bytes) }}</td>
              <td>{{ kib(sizes.ts_code_gzip_bytes) }}</td>
            </tr>
            <tr>
              <td><code>otpxtract</code></td>
              <td>{{ kib(sizes.ts_index_min_bytes) }}</td>
              <td>{{ kib(sizes.ts_index_gzip_bytes) }}</td>
            </tr>
          </template>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
.bench {
  margin: 16px 0;
  font-variant-numeric: tabular-nums;
}
.table-wrap {
  overflow-x: auto;
  border: 1px solid var(--ox-border);
  border-radius: 10px;
  background: var(--vp-c-bg);
}
.sizes-wrap {
  margin-top: 16px;
}
.bench table {
  display: table;
  width: 100%;
  margin: 0;
  border: 0;
  border-radius: 0;
  border-collapse: collapse;
}
.bench th,
.bench td {
  padding: 10px 14px;
  font-size: 13.5px;
  line-height: 1.45;
  text-align: right;
  white-space: nowrap;
  border-bottom: 1px solid var(--ox-border);
}
.bench th {
  background: var(--vp-c-bg-soft);
  font-weight: 600;
  color: var(--vp-c-text-2);
}
.bench tr:last-child td {
  border-bottom: 0;
}
.bench th:first-child,
.bench td:first-child {
  text-align: left;
  font-weight: 550;
  color: var(--vp-c-text-1);
}
.bench tr.primary td {
  color: var(--vp-c-brand-1);
  background: var(--vp-c-brand-soft);
  font-weight: 650;
}
.caption {
  margin: 8px 2px 0;
  font-size: 12.5px;
  color: var(--vp-c-text-3);
}
@media (max-width: 640px) {
  .bench th,
  .bench td {
    padding: 8px 10px;
    font-size: 12.5px;
  }
}
</style>
