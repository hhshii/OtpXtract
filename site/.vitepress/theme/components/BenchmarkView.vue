<script setup lang="ts">
import { computed } from "vue";
import report from "@benchmark-report";

const props = defineProps<{ lang?: "en" | "zh" }>();
const isZh = computed(() => props.lang === "zh");

const fmtPct = (v: number) => `${(v * 100).toFixed(1)}%`;
const fmtKb = (b: number) => `${(b / 1024).toFixed(1)} KB`;

const hasPom = computed(() => Boolean((report.baselines as Record<string, unknown>).parse_otp_message));
const runtimesPerf = computed(() => (report as unknown as { runtimes_perf?: Record<string, any> }).runtimes_perf ?? {});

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
</script>

<template>
  <div>
    <div class="ox-kpi-grid">
      <div class="ox-kpi">
        <div class="ox-kpi-val">{{ fmtKb(report.model.gzip_bytes) }}</div>
        <div class="ox-kpi-lbl">{{ isZh ? "模型体积 (gzip / 21.8 KB 原始)" : "Model Size (gzip / 21.8 KB raw)" }}</div>
      </div>
      <div class="ox-kpi">
        <div class="ox-kpi-val">{{ report.core_257.overall.fa }} / {{ report.extended_negatives.fa }}</div>
        <div class="ox-kpi-lbl">{{ isZh ? `核心 / ${report.extended_negatives.neg_total.toLocaleString()} 负样本误报` : `Core / ${report.extended_negatives.neg_total.toLocaleString()} Neg FA` }}</div>
      </div>
      <div class="ox-kpi">
        <div class="ox-kpi-val">{{ fmtPct(report.core_257.overall.recall) }}</div>
        <div class="ox-kpi-lbl">{{ isZh ? "30 语种直接召回" : "30-Lang Direct Recall" }}</div>
      </div>
      <div class="ox-kpi">
        <div class="ox-kpi-val">
          {{ runtimesPerf.typescript ? `${runtimesPerf.typescript.core_257.extractCode_us.p50.toFixed(1)} µs` : fmtPct(report.email_html.recall) }}
        </div>
        <div class="ox-kpi-lbl">{{ isZh ? "TS/Swift p50 延迟（比开源快 2.7×）" : "TS / Swift p50 (2.7× faster)" }}</div>
      </div>
    </div>

    <div class="ox-card">
      <div class="ox-sec-title">{{ isZh ? "主流方案头对头对比（同一零泄漏语料）" : "Head-to-Head Comparison (Identical Zero-Leakage Corpora)" }}</div>
      <div class="ox-table-wrap">
        <table class="ox-table">
          <thead>
            <tr>
              <th>{{ isZh ? "方案" : "Solution" }}</th>
              <th>{{ isZh ? "核心 257" : "Core 257" }}</th>
              <th>{{ isZh ? `${report.extended_negatives.neg_total.toLocaleString()} 负样本 FA` : `${report.extended_negatives.neg_total.toLocaleString()} Neg FA` }}</th>
              <th>{{ isZh ? `字母+数字 (${report.alphanumeric_otp.total})` : `Alphanum (${report.alphanumeric_otp.total})` }}</th>
              <th>{{ isZh ? `HTML (${report.email_html.total})` : `HTML (${report.email_html.total})` }}</th>
              <th>{{ isZh ? `复杂场景 (${report.realworld_messy.total})` : `Messy (${report.realworld_messy.total})` }}</th>
              <th>{{ isZh ? "服务商" : "Provider" }}</th>
              <th>{{ isZh ? "p50 延迟" : "p50 Latency" }}</th>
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

    <div v-if="runtimeRows.length" class="ox-card">
      <div class="ox-sec-title">{{ isZh ? "四端原生性能实测（Apple Silicon，微秒 µs）" : "4-Runtime Native Latency (Apple Silicon, µs)" }}</div>
      <div class="ox-table-wrap">
        <table class="ox-table">
          <thead>
            <tr>
              <th>{{ isZh ? "运行时" : "Runtime" }}</th>
              <th>{{ isZh ? "Core 257 extractCode (p50 / p99)" : "Core 257 extractCode (p50 / p99)" }}</th>
              <th>{{ isZh ? "Core 257 analyze (p50 / p99)" : "Core 257 analyze (p50 / p99)" }}</th>
              <th>{{ isZh ? `${report.extended_negatives.neg_total.toLocaleString()} 负样本 extractCode (p50 / p99)` : `${report.extended_negatives.neg_total.toLocaleString()} Neg extractCode (p50 / p99)` }}</th>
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
            ? `包体实测：model.otpx ${fmtKb(report.model.raw_bytes)} 原始 / ${fmtKb(report.model.gzip_bytes)} gzip · TypeScript 轻量入口 otpxtract/code ${fmtKb(runtimesPerf.typescript.sizes.ts_code_min_bytes)} min / ${fmtKb(runtimesPerf.typescript.sizes.ts_code_gzip_bytes)} gz · 全功能 otpxtract ${fmtKb(runtimesPerf.typescript.sizes.ts_index_min_bytes)} min / ${fmtKb(runtimesPerf.typescript.sizes.ts_index_gzip_bytes)} gz（内含 30 语种模型、零依赖）。`
            : `Footprint: model.otpx ${fmtKb(report.model.raw_bytes)} raw / ${fmtKb(report.model.gzip_bytes)} gzip · TypeScript otpxtract/code ${fmtKb(runtimesPerf.typescript.sizes.ts_code_min_bytes)} min / ${fmtKb(runtimesPerf.typescript.sizes.ts_code_gzip_bytes)} gz · full otpxtract ${fmtKb(runtimesPerf.typescript.sizes.ts_index_min_bytes)} min / ${fmtKb(runtimesPerf.typescript.sizes.ts_index_gzip_bytes)} gz (30-language model embedded, zero deps).`
        }}
      </p>
    </div>

    <div class="ox-card">
      <div class="ox-sec-title">{{ isZh ? "核心 257 多语种召回与误报对比" : "Core 257 Recall & False-Accept Comparison" }}</div>
      <div v-for="b in baselines" :key="b.key" class="ox-bar-row">
        <div class="ox-bar-label">{{ b.label }}</div>
        <div class="ox-bar-track">
          <div
            class="ox-bar-fill"
            :class="{ primary: b.primary }"
            :style="{ width: `${(getBaseline(b.key).core_257.recall * 100).toFixed(1)}%` }"
          />
        </div>
        <div class="ox-bar-num">
          {{ fmtPct(getBaseline(b.key).core_257.recall) }} (FA={{ getBaseline(b.key).core_257.fa }})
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
  color: var(--vp-c-text-1);
}
.ox-kpi-lbl {
  font-size: 12px;
  color: var(--vp-c-text-2);
  margin-top: 4px;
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
  color: var(--vp-c-text-2);
}
.ox-bar-row {
  display: grid;
  grid-template-columns: 180px 1fr 140px;
  align-items: center;
  gap: 12px;
  margin: 10px 0;
  font-size: 13px;
}
.ox-bar-track {
  height: 10px;
  border-radius: 999px;
  background: var(--vp-c-divider);
  overflow: hidden;
}
.ox-bar-fill {
  height: 100%;
  border-radius: 999px;
  background: #94a3b8;
}
.ox-bar-fill.primary {
  background: var(--vp-c-brand-1);
}
.ox-bar-num {
  font-family: var(--vp-font-family-mono);
  font-size: 12px;
  text-align: right;
}
</style>
