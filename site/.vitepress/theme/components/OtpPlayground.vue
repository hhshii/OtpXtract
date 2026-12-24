<script setup lang="ts">
import { computed, ref } from "vue";
import { analyze } from "@otpxtract";

const props = defineProps<{ lang?: "en" | "zh" }>();
const isZh = computed(() => props.lang === "zh");

interface Preset {
  label: string;
  format: "text" | "html";
  text: string;
}

const presets: Preset[] = [
  {
    label: "中文银行短信",
    format: "text",
    text: "【招商银行】您的登录验证码为 605281，5分钟内有效，请勿泄露。",
  },
  {
    label: "WebOTP",
    format: "text",
    text: "Your GitHub verification code is 482917. Valid for 10 minutes.\n@github.com #482917",
  },
  {
    label: "Alphanumeric",
    format: "text",
    text: "Use security code 4F8B-2C1A to sign in to CloudVault. Expires in 5 minutes.",
  },
  {
    label: "HTML Email",
    format: "html",
    text: "<html><head><style>body{color:#1A2B3C}</style></head><body><p>Welcome to Northstar!</p><p>Your verification code is:</p><div style='font-size:28px;font-weight:bold;text-align:center'>739205</div><p>Valid for 10 minutes. Order #918273.</p><a href='https://demo.example/track/554433'>Unsubscribe</a></body></html>",
  },
  {
    label: "Card Ending + OTP",
    format: "text",
    text: "Verification code for your card ending in 4321: 904812. Valid for 3 minutes.",
  },
  {
    label: "Zero-FA: Door Code",
    format: "text",
    text: "Building lobby door code is 1389 for deliveries today.",
  },
  {
    label: "Zero-FA: Backup List",
    format: "text",
    text: "Your 2FA backup recovery codes: 547491, 648200, 189887. Store safely.",
  },
];

const inputText = ref(presets[0].text);
const inputFormat = ref<"text" | "html">("text");
const alphanumeric = ref(true);
const allowBareCode = ref(false);

function pickPreset(p: Preset) {
  inputText.value = p.text;
  inputFormat.value = p.format;
}

const runResult = computed(() => {
  const t0 = typeof performance !== "undefined" ? performance.now() : 0;
  const a = analyze(inputText.value, {
    format: inputFormat.value,
    alphanumeric: alphanumeric.value,
    allowBareCode: allowBareCode.value,
  });
  const elapsedMs = typeof performance !== "undefined" ? performance.now() - t0 : 0;
  return {
    analysis: a,
    escalation: a.escalation(),
    elapsedUs: Math.max(1, Math.round(elapsedMs * 1000)),
  };
});
</script>

<template>
  <div class="ox-card">
    <div class="ox-pg-header">
      <div class="ox-pg-title">
        {{ isZh ? "浏览器端实时体验（纯本地 CPU，零网络请求）" : "Live Browser Playground (100% Local CPU, Zero Network)" }}
      </div>
      <div class="ox-pg-latency">
        {{ runResult.elapsedUs }} µs
      </div>
    </div>

    <div class="ox-pg-presets">
      <button
        v-for="p in presets"
        :key="p.label"
        type="button"
        class="ox-preset-btn"
        :class="{ active: inputText === p.text }"
        @click="pickPreset(p)"
      >
        {{ p.label }}
      </button>
    </div>

    <textarea
      v-model="inputText"
      rows="4"
      class="ox-textarea"
      :placeholder="isZh ? '粘贴短信、通知或原始 HTML 邮件...' : 'Paste an SMS, notification, or raw HTML email...'"
    />

    <div class="ox-controls">
      <label class="ox-toggle">
        <input type="checkbox" :checked="inputFormat === 'html'" @change="inputFormat = ($event.target as HTMLInputElement).checked ? 'html' : 'text'" />
        <span>HTML</span>
      </label>
      <label class="ox-toggle">
        <input v-model="alphanumeric" type="checkbox" />
        <span>{{ isZh ? "支持字母+数字混合码" : "Alphanumeric OTP" }}</span>
      </label>
      <label class="ox-toggle">
        <input v-model="allowBareCode" type="checkbox" />
        <span>{{ isZh ? "允许纯数字裸码" : "Allow bare code" }}</span>
      </label>
    </div>

    <div class="ox-output">
      <div class="ox-output-top">
        <span class="ox-pill" :class="`ox-pill-${runResult.analysis.decision}`">
          {{ runResult.analysis.decision.toUpperCase() }}
        </span>
        <span v-if="runResult.analysis.result" class="ox-code-display">
          {{ runResult.analysis.result.code }}
        </span>
        <span v-else class="ox-code-empty">
          {{ isZh ? "无输出（已安全拦截）" : "null (safely rejected)" }}
        </span>
      </div>

      <div v-if="runResult.analysis.result" class="ox-kv-grid">
        <div class="ox-kv">
          <span class="ox-k">provider</span>
          <span class="ox-v">{{ runResult.analysis.result.provider ?? "null" }}</span>
        </div>
        <div class="ox-kv">
          <span class="ox-k">expiresIn</span>
          <span class="ox-v">{{ runResult.analysis.result.expiresIn !== null ? `${runResult.analysis.result.expiresIn}s` : "null" }}</span>
        </div>
        <div class="ox-kv">
          <span class="ox-k">domain</span>
          <span class="ox-v">{{ runResult.analysis.result.domain ?? "null" }}</span>
        </div>
        <div class="ox-kv">
          <span class="ox-k">intent</span>
          <span class="ox-v">{{ runResult.analysis.result.intent ?? "null" }}</span>
        </div>
        <div class="ox-kv">
          <span class="ox-k">span</span>
          <span class="ox-v">[{{ runResult.analysis.result.span.start }}, {{ runResult.analysis.result.span.end }}]</span>
        </div>
        <div class="ox-kv">
          <span class="ox-k">confidence</span>
          <span class="ox-v">{{ (runResult.analysis.result.confidence * 100).toFixed(1) }}%</span>
        </div>
      </div>

      <div v-if="runResult.analysis.candidates.length > 0" class="ox-cands">
        <div class="ox-sub">{{ isZh ? "候选打分明细（整数 Q10 Logit）" : "Scored Candidates (Integer Q10 Logit)" }}</div>
        <div v-for="(c, idx) in runResult.analysis.candidates" :key="idx" class="ox-cand-row">
          <code>{{ c.code }}</code>
          <span>{{ c.vetoes !== 0 ? `vetoed (0x${c.vetoes.toString(16)})` : `logit=${c.logit}` }}</span>
          <span class="ox-muted">[{{ c.span.start }}..{{ c.span.end }}]{{ c.isAlphanumeric ? " · alpha" : "" }}</span>
        </div>
      </div>

      <div v-if="runResult.escalation" class="ox-esc">
        <div class="ox-sub">{{ isZh ? "灰区安全脱敏协议 escalation()" : "Safe LLM Escalation Payload" }}</div>
        <pre class="ox-pre">{{ runResult.escalation.maskedText }}</pre>
      </div>
    </div>
  </div>
</template>

<style scoped>
.ox-pg-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}
.ox-pg-title {
  font-weight: 600;
  font-size: 14px;
}
.ox-pg-latency {
  font-family: var(--vp-font-family-mono);
  font-size: 12px;
  color: var(--vp-c-text-2);
}
.ox-pg-presets {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}
.ox-preset-btn {
  padding: 5px 10px;
  border-radius: 8px;
  border: 1px solid var(--vp-c-divider);
  background: var(--vp-c-bg);
  font-size: 12px;
  cursor: pointer;
  color: var(--vp-c-text-2);
  transition: border-color 0.15s, color 0.15s;
}
.ox-preset-btn:hover,
.ox-preset-btn.active {
  border-color: var(--vp-c-brand-1);
  color: var(--vp-c-brand-1);
}
.ox-textarea {
  width: 100%;
  border: 1px solid var(--vp-c-divider);
  border-radius: 10px;
  background: var(--vp-c-bg);
  color: var(--vp-c-text-1);
  padding: 12px;
  font-family: var(--vp-font-family-mono);
  font-size: 13px;
  line-height: 1.5;
  resize: vertical;
}
.ox-controls {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  margin: 10px 0 14px;
  font-size: 13px;
}
.ox-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
}
.ox-output {
  border-top: 1px solid var(--vp-c-divider);
  padding-top: 14px;
}
.ox-output-top {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}
.ox-code-display {
  font-family: var(--vp-font-family-mono);
  font-size: 22px;
  font-weight: 700;
  letter-spacing: 0.06em;
  color: var(--vp-c-text-1);
}
.ox-code-empty {
  font-size: 13px;
  color: var(--vp-c-text-2);
}
.ox-kv-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 10px;
  margin-bottom: 12px;
}
.ox-kv {
  background: var(--vp-c-bg);
  border: 1px solid var(--vp-c-divider);
  border-radius: 8px;
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.ox-k {
  font-size: 11px;
  color: var(--vp-c-text-3);
  font-family: var(--vp-font-family-mono);
}
.ox-v {
  font-size: 13px;
  font-weight: 600;
  font-family: var(--vp-font-family-mono);
}
.ox-sub {
  font-size: 12px;
  font-weight: 600;
  color: var(--vp-c-text-2);
  margin: 8px 0 6px;
}
.ox-cand-row {
  display: flex;
  gap: 12px;
  font-size: 12px;
  font-family: var(--vp-font-family-mono);
  padding: 3px 0;
}
.ox-muted {
  color: var(--vp-c-text-3);
}
.ox-pre {
  background: var(--vp-c-bg);
  border: 1px solid var(--vp-c-divider);
  border-radius: 8px;
  padding: 10px;
  font-size: 12px;
  overflow-x: auto;
}
</style>
