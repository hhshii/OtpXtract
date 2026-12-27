<script setup lang="ts">
import { computed, ref } from "vue";
import { useData } from "vitepress";
import report from "@benchmark-report";
import { useLocale } from "../useLocale";

defineProps<{ performance?: boolean }>();
const { lang } = useData();
const t = useLocale({
  root: {
    suite: "Test set",
    core: "Core",
    negative: "Negative messages",
    mixed: "Letters and digits",
    messy: "Noisy messages",
    system: "Method",
    recall: "Recall",
    errors: "False accepts",
    keyword: "Keyword regex",
    digits: "Digit regex",
    runtime: "Runtime",
    size: "Size (gzip)",
  },
  zh: {
    suite: "测试集",
    core: "核心消息",
    negative: "无验证码消息",
    mixed: "字母数字混合码",
    messy: "含干扰项的消息",
    system: "方案",
    recall: "召回率",
    errors: "误报数",
    keyword: "关键词正则",
    digits: "数字正则",
    runtime: "运行时",
    size: "体积（gzip）",
  },
  "zh-tw": {
    suite: "測試集",
    core: "核心訊息",
    negative: "無驗證碼訊息",
    mixed: "英數混合碼",
    messy: "含干擾項的訊息",
    system: "方法",
    recall: "召回率",
    errors: "誤報數",
    keyword: "關鍵字正規表示式",
    digits: "數字正規表示式",
    runtime: "執行環境",
    size: "大小（gzip）",
  },
  ja: {
    suite: "テストセット",
    core: "コア",
    negative: "コードなし",
    mixed: "英数字",
    messy: "ノイズあり",
    system: "手法",
    recall: "再現率",
    errors: "誤検出数",
    keyword: "キーワード正規表現",
    digits: "数字の正規表現",
    runtime: "実行環境",
    size: "サイズ（gzip）",
  },
  ko: {
    suite: "테스트 세트",
    core: "핵심 메시지",
    negative: "코드 없음",
    mixed: "영문과 숫자",
    messy: "잡음이 있는 메시지",
    system: "방법",
    recall: "재현율",
    errors: "오탐 수",
    keyword: "키워드 정규식",
    digits: "숫자 정규식",
    runtime: "런타임",
    size: "크기(gzip)",
  },
  es: {
    suite: "Conjunto",
    core: "Principal",
    negative: "Sin código",
    mixed: "Alfanuméricos",
    messy: "Con ruido",
    system: "Método",
    recall: "Exhaustividad",
    errors: "Falsas aceptaciones",
    keyword: "Regex con palabras clave",
    digits: "Regex de dígitos",
    runtime: "Entorno",
    size: "Tamaño (gzip)",
  },
  fr: {
    suite: "Jeu de test",
    core: "Principal",
    negative: "Sans code",
    mixed: "Alphanumérique",
    messy: "Avec bruit",
    system: "Méthode",
    recall: "Rappel",
    errors: "Fausses acceptations",
    keyword: "Regex par mots-clés",
    digits: "Regex numérique",
    runtime: "Environnement",
    size: "Taille (gzip)",
  },
  "pt-br": {
    suite: "Conjunto",
    core: "Principal",
    negative: "Sem código",
    mixed: "Alfanumérico",
    messy: "Com ruído",
    system: "Método",
    recall: "Revocação",
    errors: "Falsas aceitações",
    keyword: "Regex de palavras-chave",
    digits: "Regex de dígitos",
    runtime: "Ambiente",
    size: "Tamanho (gzip)",
  },
});

const suites = computed(() => ({
  core_257: t.value.core,
  extended_negatives: t.value.negative,
  alphanumeric_otp: t.value.mixed,
  email_html: "HTML",
  realworld_messy: t.value.messy,
}));
const selected = ref<keyof typeof suites.value>("core_257");

const methods = computed(() => ({
  otpxtract_python: "OtpXtract",
  parse_otp_message: "parse-otp-message",
  keyword_regex: t.value.keyword,
  naive_regex: t.value.digits,
}));
const names = {
  swift: "Swift",
  kotlin: "Kotlin (JVM)",
  typescript: "TypeScript (Bun)",
  python: "Python",
};

const sizes = report.runtimes_perf.typescript?.sizes;
const percent = computed(() => new Intl.NumberFormat(lang.value, {
  style: "percent", maximumFractionDigits: 1,
}));
const number = computed(() => new Intl.NumberFormat(lang.value, { maximumFractionDigits: 2 }));
const kib = (bytes: number) => number.value.format(Math.round(bytes / 102.4) / 10) + " KiB";
const latency = (data: { p50: number; p99: number }) =>
  `${number.value.format(data.p50)} / ${number.value.format(data.p99)}`;
</script>

<template>
  <section v-if="!performance" class="bench" :aria-label="t.suite">
    <label>
      {{ t.suite }}
      <select v-model="selected">
        <option v-for="(label, id) in suites" :key="id" :value="id">
          {{ label }} ({{ number.format(report.baselines.otpxtract_python[id].pos_total + report.baselines.otpxtract_python[id].neg_total) }})
        </option>
      </select>
    </label>
    <div class="table-wrap" aria-live="polite">
      <table>
        <thead>
          <tr>
            <th>{{ t.system }}</th>
            <th v-if="selected !== 'extended_negatives'">{{ t.recall }}</th>
            <th>{{ t.errors }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(baseline, key) in report.baselines" :key="key" :class="{ primary: key === 'otpxtract_python' }">
            <td>{{ methods[key] }}</td>
            <td v-if="baseline[selected].pos_total">
              <div class="rate">
                <div class="track" aria-hidden="true"><div :style="{ transform: `scaleX(${baseline[selected].recall})` }" /></div>
                {{ percent.format(baseline[selected].recall) }}
              </div>
            </td>
            <td>{{ number.format(baseline[selected].fa) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
  <div v-else class="bench">
    <div class="table-wrap" tabindex="0">
      <table>
        <thead>
          <tr>
            <th>{{ t.runtime }}</th>
            <th>extractCode<br>p50 / p99</th>
            <th>analyze<br>p50 / p99</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(runtime, key) in report.runtimes_perf" :key="key">
            <td>{{ names[key] }}</td>
            <td>{{ latency(runtime.core_257.extractCode_us) }}</td>
            <td>{{ latency(runtime.core_257.analyze_us) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <table>
      <thead><tr><th>{{ t.system }}</th><th>{{ t.size }}</th></tr></thead>
      <tbody>
        <tr><td>model.otpx</td><td>{{ kib(report.model.gzip_bytes) }}</td></tr>
        <template v-if="sizes">
          <tr><td>otpxtract/code</td><td>{{ kib(sizes.ts_code_gzip_bytes) }}</td></tr>
          <tr><td>otpxtract</td><td>{{ kib(sizes.ts_index_gzip_bytes) }}</td></tr>
        </template>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.bench {
  margin: 18px 0;
  font-variant-numeric: tabular-nums;
}
label {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 16px;
  font-size: 14px;
  color: var(--vp-c-text-2);
}
select {
  appearance: auto;
  padding: 8px 12px;
  border-radius: 8px;
  border: 1px solid var(--ox-line);
  background: var(--vp-c-bg);
  color: var(--vp-c-text-1);
  font-size: 15px;
  cursor: pointer;
  max-width: 100%;
}
.table-wrap { overflow: auto; }
.bench table { display: table; margin: 14px 0 0; overflow: hidden; }
.bench table tr :is(th, td) {
  vertical-align: middle;
  width: auto;
  padding: 11px 14px;
  text-align: right;
}
.bench table tr > :first-child { text-align: left; }
.bench table tr > :last-child { width: 28%; }
.bench .primary { color: var(--vp-c-brand-1); background: var(--vp-c-brand-soft); font-weight: 600; }
.rate { display: flex; align-items: center; justify-content: flex-end; gap: 12px; }
.track { height: 6px; width: clamp(64px, 12vw, 150px); background: var(--vp-c-divider); border-radius: 6px; overflow: hidden; }
.track div { height: 100%; background: var(--vp-c-text-3); transform-origin: left; transition: transform 260ms var(--ox-ease); }
.primary .track div { background: var(--vp-c-brand-1); }
@media (max-width: 700px) {
  .bench table { table-layout: fixed; }
  .bench table tr :is(th, td) { padding: 8px 6px; font-size: 13px; overflow-wrap: anywhere; }
  .bench table tr > :last-child { width: auto; }
  .track { display: none; }
}
</style>
