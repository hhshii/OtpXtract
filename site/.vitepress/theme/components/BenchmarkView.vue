<script setup lang="ts">
import { computed } from "vue";
import report from "@benchmark-report";

const props = defineProps<{ lang?: "en" | "zh" }>();
const isZh = computed(() => props.lang === "zh");

const baselines = [
  { key: "otpxtract_python", label: "OtpXtract v1.0", primary: true },
  { key: "keyword_regex", label: "Keyword Regex", primary: false },
  { key: "naive_regex", label: "Naive Digit Regex", primary: false },
] as const;

const fmtPct = (v: number) => `${(v * 100).toFixed(1)}%`;
</script>

<template>
  <div>
    <div class="ox-kpi-grid">
      <div class="ox-kpi">
        <div class="ox-kpi-val">{{ (report.model.gzip_bytes / 1024).toFixed(1) }} KB</div>
        <div class="ox-kpi-lbl">{{ isZh ? "模型体积 (gzip)" : "Model Size (gzip)" }}</div>
      </div>
      <div class="ox-kpi">
        <div class="ox-kpi-val">{{ report.core_257.overall.fa }} / {{ report.extended_negatives.fa }}</div>
        <div class="ox-kpi-lbl">{{ isZh ? "核心 / 3,359 负样本误报" : "Core / 3,359 Neg FA" }}</div>
      </div>
      <div class="ox-kpi">
        <div class="ox-kpi-val">{{ fmtPct(report.core_257.overall.recall) }}</div>
        <div class="ox-kpi-lbl">{{ isZh ? "30 语种直接召回" : "30-Lang Direct Recall" }}</div>
      </div>
      <div class="ox-kpi">
        <div class="ox-kpi-val">{{ fmtPct(report.email_html.recall) }}</div>
        <div class="ox-kpi-lbl">{{ isZh ? "HTML 邮件召回 (FA=0)" : "HTML Email Recall (FA=0)" }}</div>
      </div>
    </div>

    <div class="ox-card">
      <div class="ox-sec-title">{{ isZh ? "跨方案对比（30 语种 + 3,359 负样本 + 混合码 + HTML）" : "Cross-Solution Comparison" }}</div>
      <div class="ox-table-wrap">
        <table class="ox-table">
          <thead>
            <tr>
              <th>{{ isZh ? "方案" : "Solution" }}</th>
              <th>{{ isZh ? "核心 257 误报" : "Core 257 FA" }}</th>
              <th>{{ isZh ? "核心 257 召回" : "Core 257 Recall" }}</th>
              <th>{{ isZh ? "3,359 负样本误报" : "3,359 Neg FA" }}</th>
              <th>{{ isZh ? "字母+数字 (FA / 召回)" : "Alphanum (FA / Recall)" }}</th>
              <th>{{ isZh ? "HTML 邮件 (FA / 召回)" : "HTML Email (FA / Recall)" }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="b in baselines" :key="b.key" :class="{ 'ox-primary-row': b.primary }">
              <td><strong>{{ b.label }}</strong></td>
              <td>{{ report.baselines[b.key].core_257.fa }}</td>
              <td>{{ fmtPct(report.baselines[b.key].core_257.recall) }}</td>
              <td>{{ report.baselines[b.key].extended_negatives.fa }}</td>
              <td>{{ report.baselines[b.key].alphanumeric_otp.fa }} / {{ fmtPct(report.baselines[b.key].alphanumeric_otp.recall) }}</td>
              <td>{{ report.baselines[b.key].email_html.fa }} / {{ fmtPct(report.baselines[b.key].email_html.recall) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="ox-card">
      <div class="ox-sec-title">{{ isZh ? "核心 257 多语种召回对比" : "Core 257 Recall Visual Comparison" }}</div>
      <div v-for="b in baselines" :key="b.key" class="ox-bar-row">
        <div class="ox-bar-label">{{ b.label }}</div>
        <div class="ox-bar-track">
          <div
            class="ox-bar-fill"
            :class="{ primary: b.primary }"
            :style="{ width: `${(report.baselines[b.key].core_257.recall * 100).toFixed(1)}%` }"
          />
        </div>
        <div class="ox-bar-num">
          {{ fmtPct(report.baselines[b.key].core_257.recall) }} (FA={{ report.baselines[b.key].core_257.fa }})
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
.ox-bar-row {
  display: grid;
  grid-template-columns: 150px 1fr 140px;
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
