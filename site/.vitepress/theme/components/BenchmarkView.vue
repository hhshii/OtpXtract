<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import report from "@benchmark-report";

const props = defineProps<{ lang?: "en" | "zh" }>();
const isZh = computed(() => props.lang === "zh");

const fmtPct = (v: number) => `${(v * 100).toFixed(1)}%`;
const fmtKb = (b: number) => `${(b / 1024).toFixed(1)} KB`;

const hasPom = computed(() => Boolean((report.baselines as Record<string, unknown>).parse_otp_message));
const runtimesPerf = computed(() => (report as unknown as { runtimes_perf?: Record<string, any> }).runtimes_perf ?? {});

const activeTab = ref<"stress" | "oss" | "runtimes">("stress");
const barsVisible = ref(false);
const barsContainerRef = ref<HTMLElement | null>(null);
let observer: IntersectionObserver | null = null;

onMounted(() => {
  if (typeof window === "undefined" || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    barsVisible.value = true;
    return;
  }
  if (typeof IntersectionObserver !== "undefined" && barsContainerRef.value) {
    observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          barsVisible.value = true;
          observer?.disconnect();
        }
      },
      { threshold: 0.15 }
    );
    observer.observe(barsContainerRef.value);
  } else {
    barsVisible.value = true;
  }
});

onBeforeUnmount(() => observer?.disconnect());

const baselines = computed(() => {
  const list: Array<{ key: string; label: string; primary: boolean; prov: string; p50: string }> = [
    {
      key: "otpxtract_python",
      label: "OtpXtract v1.0",
      primary: true,
      prov: fmtPct(report.codedrop_compat.provider.accuracy),
      p50: runtimesPerf.value.typescript
        ? `${runtimesPerf.value.typescript.core_257.extractCode_us.p50.toFixed(2)} µs (TS)`
        : `${report.baselines.otpxtract_python.core_257.p50_us.toFixed(1)} µs (Py)`,
    },
  ];
  if (hasPom.value) {
    const pom = (report.baselines as Record<string, any>).parse_otp_message;
    list.push({
      key: "parse_otp_message",
      label: "parse-otp-message (npm)",
      primary: false,
      prov: fmtPct(pom.codedrop_provider.accuracy),
      p50: `${pom.core_257.p50_us.toFixed(2)} µs (JS)`,
    });
  }
  list.push(
    {
      key: "keyword_regex",
      label: "Keyword Regex",
      primary: false,
      prov: "—",
      p50: `${report.baselines.keyword_regex.core_257.p50_us.toFixed(2)} µs (Py)`,
    },
    {
      key: "naive_regex",
      label: "Naive Digit Regex",
      primary: false,
      prov: "—",
      p50: `${report.baselines.naive_regex.core_257.p50_us.toFixed(2)} µs (Py)`,
    },
  );
  return list;
});

// Verified cross-library results on 7 upstream OSS test suites (274 cases, excluding each engine's own suite for OOD-F1)
const externalOssRows = [
  { name: "OtpXtract v1.0", tag: "GBDT", primary: true, oodF1: 87.1, recall: "78.2%", wrong: 0, negFa: "3/63 (1*)", p50: "3.71 µs", size: "51 KB" },
  { name: "otp-message-extractor", tag: "Regex", primary: false, oodF1: 84.9, recall: "82.8%", wrong: 5, negFa: "20/52", p50: "3.13 µs", size: "3.4 KB" },
  { name: "raycast/imessage-2fa", tag: "Regex", primary: false, oodF1: 82.9, recall: "85.5%", wrong: 11, negFa: "25/63", p50: "0.58 µs", size: "7.3 KB" },
  { name: "parse-otp-message", tag: "Regex", primary: false, oodF1: 79.8, recall: "85.5%", wrong: 12, negFa: "32/56", p50: "8.92 µs", size: "24 KB" },
  { name: "postalsys/otp-detect", tag: "GBDT", primary: false, oodF1: 68.2, recall: "52.2%", wrong: 0, negFa: "2/57", p50: "16.21 µs", size: "72 KB" },
  { name: "thunderbird-vericode", tag: "Rules", primary: false, oodF1: 66.7, recall: "50.6%", wrong: 1, negFa: "1/45", p50: "4.88 µs", size: "17 KB" },
];

const runtimeRows = computed(() => {
  const rp = runtimesPerf.value;
  const defs = [
    { key: "typescript", label: "TypeScript (Bun)" },
    { key: "swift", label: "Swift (Zero-Foundation)" },
    { key: "kotlin", label: "Kotlin (JVM)" },
    { key: "python", label: "Python (Pure Stdlib)" },
  ];
  return defs.filter((d) => rp[d.key]).map((d) => ({ label: d.label, data: rp[d.key] }));
});

const getBaseline = (key: string) => (report.baselines as Record<string, any>)[key];

function rowDelay(idx: number): string {
  const d = [0, 45, 80, 105, 125, 140];
  return `${d[Math.min(idx, d.length - 1)]}ms`;
}
</script>

<template>
  <div>
    <!-- Top KPI strip -->
    <div class="ox-kpi-grid">
      <div class="ox-kpi">
        <div class="ox-kpi-val">{{ fmtKb(report.model.gzip_bytes) }}</div>
        <div class="ox-kpi-lbl">{{ isZh ? `模型体积 (gzip · 原始 ${fmtKb(report.model.raw_bytes)})` : `Model size (gzip · ${fmtKb(report.model.raw_bytes)} raw)` }}</div>
      </div>
      <div class="ox-kpi">
        <div class="ox-kpi-val">{{ report.core_257.overall.fa }} / {{ report.extended_negatives.fa }}</div>
        <div class="ox-kpi-lbl">{{ isZh ? `核心集 / ${report.extended_negatives.neg_total.toLocaleString()} 条负样本误报` : `Core / ${report.extended_negatives.neg_total.toLocaleString()} negative false accepts` }}</div>
      </div>
      <div class="ox-kpi">
        <div class="ox-kpi-val">{{ fmtPct(report.core_257.overall.recall) }}</div>
        <div class="ox-kpi-lbl">{{ isZh ? "30 语种直接召回" : "30-language direct recall" }}</div>
      </div>
      <div class="ox-kpi">
        <div class="ox-kpi-val">
          {{ runtimesPerf.typescript ? `${runtimesPerf.typescript.core_257.extractCode_us.p50.toFixed(1)} µs` : fmtPct(report.email_html.recall) }}
        </div>
        <div class="ox-kpi-lbl">{{ isZh ? "TS / Swift 中位耗时" : "TS / Swift p50 latency" }}</div>
      </div>
    </div>

    <!-- Switchable views -->
    <div class="ox-view-tabs" role="tablist">
      <button type="button" role="tab" :aria-selected="activeTab === 'stress'" class="ox-vtab" :class="{ active: activeTab === 'stress' }" @click="activeTab = 'stress'">
        {{ isZh ? "6,083 条全量评测" : "6,083-case benchmark" }}
      </button>
      <button type="button" role="tab" :aria-selected="activeTab === 'oss'" class="ox-vtab" :class="{ active: activeTab === 'oss' }" @click="activeTab = 'oss'">
        {{ isZh ? "7 个开源库自家测试集（274 条）" : "7 upstream OSS test suites (274)" }}
      </button>
      <button v-if="runtimeRows.length" type="button" role="tab" :aria-selected="activeTab === 'runtimes'" class="ox-vtab" :class="{ active: activeTab === 'runtimes' }" @click="activeTab = 'runtimes'">
        {{ isZh ? "四端原生耗时与体积" : "4-runtime speed & size" }}
      </button>
    </div>

    <!-- Tab 1: 6,083-case corpus -->
    <div v-if="activeTab === 'stress'" class="ox-card">
      <div class="ox-sec-title">
        {{ isZh ? "6,083 条零泄漏语料头对头对比" : "Head-to-head on 6,083 zero-leakage messages" }}
      </div>
      <div class="ox-table-wrap">
        <table class="ox-table">
          <thead>
            <tr>
              <th>{{ isZh ? "方案" : "Library" }}</th>
              <th>{{ isZh ? "核心 257 (FA / 召回)" : "Core 257 (FA / Recall)" }}</th>
              <th>{{ isZh ? `${report.extended_negatives.neg_total.toLocaleString()} 负样本 FA` : `${report.extended_negatives.neg_total.toLocaleString()} Neg FA` }}</th>
              <th>{{ isZh ? `字母+数字 (${report.alphanumeric_otp.total})` : `Alphanum (${report.alphanumeric_otp.total})` }}</th>
              <th>{{ isZh ? `HTML (${report.email_html.total})` : `HTML (${report.email_html.total})` }}</th>
              <th>{{ isZh ? `复杂噪声 (${report.realworld_messy.total})` : `Messy (${report.realworld_messy.total})` }}</th>
              <th>{{ isZh ? "来源识别" : "Provider" }}</th>
              <th>{{ isZh ? "p50 耗时" : "p50" }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="b in baselines" :key="b.key" :class="{ 'ox-primary-row': b.primary }">
              <td><strong>{{ b.label }}</strong></td>
              <td>{{ getBaseline(b.key).core_257.fa }} / {{ fmtPct(getBaseline(b.key).core_257.recall) }}</td>
              <td>{{ getBaseline(b.key).extended_negatives.fa }}</td>
              <td>{{ getBaseline(b.key).alphanumeric_otp.fa }} / {{ fmtPct(getBaseline(b.key).alphanumeric_otp.recall) }}</td>
              <td>{{ getBaseline(b.key).email_html.fa }} / {{ fmtPct(getBaseline(b.key).email_html.recall) }}</td>
              <td>{{ getBaseline(b.key).realworld_messy.fa }} / {{ fmtPct(getBaseline(b.key).realworld_messy.recall) }}</td>
              <td>{{ b.prov }}</td>
              <td>{{ b.p50 }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Tab 2: 7 upstream OSS test suites -->
    <div v-else-if="activeTab === 'oss'" class="ox-card">
      <div class="ox-sec-title">
        {{
          isZh
            ? "在别人家的测试集上跑（7 个开源库 274 条用例，剔除各库自家测试集算 OOD-F1）"
            : "Running on other libraries' test suites (274 cases across 7 repos, out-of-domain F1)"
        }}
      </div>
      <div class="ox-table-wrap">
        <table class="ox-table">
          <thead>
            <tr>
              <th>{{ isZh ? "引擎" : "Engine" }}</th>
              <th>{{ isZh ? "类型" : "Type" }}</th>
              <th>OOD-F1</th>
              <th>{{ isZh ? "外部召回" : "OOD Recall" }}</th>
              <th>{{ isZh ? "抽错码" : "Wrong Code" }}</th>
              <th>{{ isZh ? "负样本误报" : "Neg FA" }}</th>
              <th>{{ isZh ? "p50 (Bun)" : "p50 (Bun)" }}</th>
              <th>{{ isZh ? "JS 体积" : "JS min" }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in externalOssRows" :key="r.name" :class="{ 'ox-primary-row': r.primary }">
              <td><strong>{{ r.name }}</strong></td>
              <td>{{ r.tag }}</td>
              <td><strong>{{ r.oodF1.toFixed(1) }}%</strong></td>
              <td>{{ r.recall }}</td>
              <td>{{ r.wrong }}</td>
              <td>{{ r.negFa }}</td>
              <td>{{ r.p50 }}</td>
              <td>{{ r.size }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="ox-note">
        {{
          isZh
            ? "测试集来自 parse-otp-message、postalsys/otp-detect、raycast/imessage-2fa、SoFriendly/2fhey、LeeeSe/MessAuto、thunderbird-vericode 和 otp-message-extractor。* OtpXtract 的 3 条负样本误报中有 2 条依赖外部发件人手机号过滤（2fhey 专属参数，postalsys 同样为 2/19），纯文本误报仅 1 条。"
            : "Suites taken verbatim from parse-otp-message, postalsys/otp-detect, raycast/imessage-2fa, SoFriendly/2fhey, LeeeSe/MessAuto, thunderbird-vericode, and otp-message-extractor. * Two of OtpXtract's 3 negative FAs rely on 2fhey's out-of-band sender-number filter (postalsys hits the same 2); only 1 is a plain-text FA."
        }}
      </p>
    </div>

    <!-- Tab 3: 4 Runtimes -->
    <div v-else-if="activeTab === 'runtimes' && runtimeRows.length" class="ox-card">
      <div class="ox-sec-title">{{ isZh ? "四端原生耗时实测（Apple Silicon，微秒 µs）" : "Native latency across all 4 runtimes (Apple Silicon, µs)" }}</div>
      <div class="ox-table-wrap">
        <table class="ox-table">
          <thead>
            <tr>
              <th>{{ isZh ? "运行时" : "Runtime" }}</th>
              <th>Core 257 extractCode (p50 / p99)</th>
              <th>Core 257 analyze (p50 / p99)</th>
              <th>{{ isZh ? `${report.extended_negatives.neg_total.toLocaleString()} 负样本 extractCode` : `${report.extended_negatives.neg_total.toLocaleString()} Neg extractCode` }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in runtimeRows" :key="r.label">
              <td><strong>{{ r.label }}</strong></td>
              <td>{{ r.data.core_257.extractCode_us.p50.toFixed(2) }} / {{ r.data.core_257.extractCode_us.p99.toFixed(2) }} µs</td>
              <td>{{ r.data.core_257.analyze_us.p50.toFixed(2) }} / {{ r.data.core_257.analyze_us.p99.toFixed(2) }} µs</td>
              <td>{{ r.data.extended_negatives.extractCode_us.p50.toFixed(2) }} / {{ r.data.extended_negatives.extractCode_us.p99.toFixed(2) }} µs</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-if="runtimesPerf.typescript?.sizes" class="ox-note">
        {{
          isZh
            ? `体积极简：model.otpx ${fmtKb(report.model.raw_bytes)} 原始 / ${fmtKb(report.model.gzip_bytes)} gzip；轻量入口 otpxtract/code ${fmtKb(runtimesPerf.typescript.sizes.ts_code_min_bytes)} min / ${fmtKb(runtimesPerf.typescript.sizes.ts_code_gzip_bytes)} gz；完整入口 otpxtract ${fmtKb(runtimesPerf.typescript.sizes.ts_index_min_bytes)} min / ${fmtKb(runtimesPerf.typescript.sizes.ts_index_gzip_bytes)} gz（均已内置模型，零外部依赖）。`
            : `Footprint: model.otpx is ${fmtKb(report.model.raw_bytes)} raw / ${fmtKb(report.model.gzip_bytes)} gzip. TypeScript otpxtract/code is ${fmtKb(runtimesPerf.typescript.sizes.ts_code_min_bytes)} min / ${fmtKb(runtimesPerf.typescript.sizes.ts_code_gzip_bytes)} gz; full otpxtract is ${fmtKb(runtimesPerf.typescript.sizes.ts_index_min_bytes)} min / ${fmtKb(runtimesPerf.typescript.sizes.ts_index_gzip_bytes)} gz (model embedded, zero deps).`
        }}
      </p>
    </div>

    <!-- Scroll-revealed GPU scaleX recall bars -->
    <div ref="barsContainerRef" class="ox-card">
      <div class="ox-sec-title">{{ isZh ? "核心 257 多语种召回与误报对比" : "Core 257 recall vs false accepts" }}</div>
      <div v-for="(b, idx) in baselines" :key="b.key" class="ox-bar-row">
        <div class="ox-bar-label">{{ b.label }}</div>
        <div class="ox-bar-track">
          <div
            class="ox-bar-fill"
            :class="{ primary: b.primary }"
            :style="{
              transform: `scaleX(${barsVisible ? getBaseline(b.key).core_257.recall.toFixed(4) : 0})`,
              transitionDelay: rowDelay(idx),
            }"
          />
        </div>
        <div class="ox-bar-num">
          {{ fmtPct(getBaseline(b.key).core_257.recall) }} · FA={{ getBaseline(b.key).core_257.fa }}
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.ox-kpi-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 12px;
  margin: 18px 0;
}
.ox-kpi {
  border: 1px solid var(--vp-c-divider);
  border-radius: 12px;
  padding: 16px;
  background: var(--vp-c-bg-soft);
}
.ox-kpi-val {
  font-size: 24px;
  font-weight: 700;
  font-family: var(--vp-font-family-mono);
  font-variant-numeric: tabular-nums;
  color: var(--vp-c-text-1);
}
.ox-kpi-lbl {
  font-size: 12px;
  color: var(--vp-c-text-2);
  margin-top: 4px;
}

.ox-view-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 16px 0 4px;
}
.ox-vtab {
  padding: 6px 12px;
  border-radius: 9px;
  border: 1px solid var(--vp-c-divider);
  background: var(--vp-c-bg);
  color: var(--vp-c-text-2);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition:
    transform 140ms var(--ox-ease-out),
    border-color 150ms ease,
    background-color 150ms ease,
    color 150ms ease;
}
.ox-vtab:active {
  transform: scale(0.97);
}
.ox-vtab.active {
  border-color: var(--vp-c-brand-1);
  background: var(--vp-c-brand-soft);
  color: var(--vp-c-brand-1);
  font-weight: 600;
}
@media (hover: hover) and (pointer: fine) {
  .ox-vtab:hover:not(.active) {
    border-color: var(--vp-c-brand-1);
    color: var(--vp-c-text-1);
  }
}

.ox-sec-title {
  font-weight: 600;
  font-size: 14px;
  margin-bottom: 12px;
}
.ox-table-wrap {
  overflow-x: auto;
}
.ox-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}
.ox-table th,
.ox-table td {
  padding: 8px 10px;
  border-bottom: 1px solid var(--vp-c-divider);
  text-align: left;
  white-space: nowrap;
}
.ox-primary-row td {
  background: var(--vp-c-brand-soft);
}
.ox-note {
  margin-top: 10px;
  font-size: 12px;
  line-height: 1.55;
  color: var(--vp-c-text-2);
}
.ox-bar-row {
  display: grid;
  grid-template-columns: 180px 1fr 136px;
  align-items: center;
  gap: 12px;
  margin: 10px 0;
  font-size: 13px;
}
@media (max-width: 600px) {
  .ox-bar-row {
    grid-template-columns: 126px 1fr 112px;
    gap: 8px;
    font-size: 12px;
  }
}
.ox-bar-track {
  height: 10px;
  border-radius: 999px;
  background: var(--vp-c-divider);
  overflow: hidden;
}
.ox-bar-fill {
  height: 100%;
  width: 100%;
  border-radius: 999px;
  background: #94a3b8;
  transform-origin: left center;
  transition: transform 480ms var(--ox-ease-out);
}
.ox-bar-fill.primary {
  background: var(--vp-c-brand-1);
}
.ox-bar-num {
  font-family: var(--vp-font-family-mono);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  text-align: right;
}

@media (prefers-reduced-motion: reduce) {
  .ox-bar-fill {
    transition-duration: 0ms;
    transition-delay: 0ms !important;
  }
}
</style>
