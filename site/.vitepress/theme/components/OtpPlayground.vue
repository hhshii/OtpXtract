<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref, watch } from "vue";
import { useData } from "vitepress";
import { analyze } from "@otpxtract";
import { examples, messages, quickPresets } from "../playground";
import type { data as languageSamples } from "../samples.data";
import { useLocale } from "../useLocale";

const props = defineProps<{ detailed?: boolean; samples?: typeof languageSamples }>();
const t = useLocale(messages);
const { lang } = useData();
type Preset = "sms" | keyof typeof examples;

const presets = computed(() => {
  const rows = Object.entries(examples).map(([id, message]) => ({
    id,
    message,
    label: id === "WebOTP" ? id : t.value[id as keyof typeof t.value],
  }));
  return [{ id: "sms", label: "SMS", message: t.value.sms }, ...rows];
});

const quickItems = computed(() =>
  quickPresets.map(id => presets.value.find(p => p.id === id)!).filter(Boolean),
);
const extraItems = computed(() =>
  presets.value.filter(p => !(quickPresets as readonly string[]).includes(p.id)),
);

const preset = ref("sms");
const current = computed(() =>
  props.samples?.find(item => item.language === preset.value)
  ?? presets.value.find(item => item.id === preset.value)
  ?? presets.value[0],
);
const isExtraSelected = computed(() =>
  !(quickPresets as readonly string[]).includes(preset.value),
);

const message = ref(t.value.sms);
const html = ref(false);
const alphanumeric = ref(true);
const allowBareCode = ref(false);
const editing = ref(false);
const showJson = ref(false);
const chooser = ref<HTMLSelectElement>();
const editor = ref<HTMLTextAreaElement>();

const modified = computed(() =>
  message.value !== current.value.message
  || html.value !== (preset.value === "html")
  || allowBareCode.value
  || !alphanumeric.value,
);

function reset() {
  message.value = current.value.message;
  html.value = preset.value === "html";
  alphanumeric.value = true;
  allowBareCode.value = false;
  editing.value = false;
}

watch(lang, reset);

function pick(id: string) {
  preset.value = id;
  reset();
}

async function selectExample(key: Preset) {
  preset.value = key;
  reset();
  await nextTick();
  chooser.value?.closest(".playground")?.scrollIntoView({ block: "start" });
}
defineExpose({ selectExample });

async function edit() {
  editing.value = !editing.value;
  if (editing.value) {
    await nextTick();
    editor.value?.focus();
    editor.value?.select();
  }
}

const analysis = computed(() => analyze(message.value, {
  format: html.value ? "html" : "text",
  alphanumeric: alphanumeric.value,
  allowBareCode: allowBareCode.value,
}));
const result = computed(() => analysis.value.result);
const maskedText = computed(() => analysis.value.escalation()?.maskedText);

const jsonPreview = computed(() => JSON.stringify({
  decision: analysis.value.decision,
  result: result.value,
  reasons: analysis.value.reasons,
}, null, 2));

const highlight = computed(() => {
  if (html.value || !result.value) return;
  const { start, end } = result.value.span;
  const chars = Array.from(message.value);
  return {
    before: chars.slice(0, start).join(""),
    match: chars.slice(start, end).join(""),
    after: chars.slice(end).join(""),
  };
});

const duration = computed(() => {
  const seconds = result.value?.expiresIn;
  if (seconds == null) return;
  const minutes = seconds % 60 === 0;
  return new Intl.NumberFormat(lang.value, {
    style: "unit", unit: minutes ? "minute" : "second", unitDisplay: "short",
  }).format(minutes ? seconds / 60 : seconds);
});

const decisionState = computed(() => {
  if (result.value) return "accept";
  if (analysis.value.decision === "uncertain") return "uncertain";
  return "reject";
});

const copyState = ref<"copy" | "copied" | "failed">("copy");
let copyTimeout: ReturnType<typeof setTimeout> | undefined;
let attempt = 0;

function resetCopy() {
  attempt++;
  clearTimeout(copyTimeout);
  copyState.value = "copy";
}
watch(analysis, resetCopy);
onUnmounted(resetCopy);

async function copy() {
  if (!result.value) return;
  resetCopy();
  const currentAttempt = attempt;
  try {
    await navigator.clipboard.writeText(result.value.code);
    if (currentAttempt === attempt) copyState.value = "copied";
  } catch {
    if (currentAttempt === attempt) copyState.value = "failed";
  }
  if (currentAttempt === attempt) copyTimeout = setTimeout(resetCopy, 1600);
}
</script>

<template>
  <div class="playground" :class="{ detailed }">
    <div class="bar">
      <div class="presets" role="tablist" :aria-label="t.select">
        <button
          v-for="item in quickItems"
          :key="item.id"
          type="button"
          role="tab"
          :aria-selected="preset === item.id && !modified"
          :class="{ active: preset === item.id && !modified }"
          @click="pick(item.id)"
        >
          {{ item.label }}
        </button>
        <label class="more-select" :class="{ active: isExtraSelected || modified }">
          <span>{{ modified ? t.custom : (isExtraSelected ? current.label : t.more) }}</span>
          <span class="vpi-chevron-down" aria-hidden="true" />
          <select ref="chooser" v-model="preset" :aria-label="t.select" @change="reset">
            <option v-for="item in quickItems" :key="item.id" :value="item.id">{{ item.label }}</option>
            <optgroup :label="t.more">
              <option v-for="item in extraItems" :key="item.id" :value="item.id">{{ item.label }}</option>
            </optgroup>
            <optgroup v-if="samples" :label="t.languages">
              <option v-for="item in samples" :key="item.language" :value="item.language" :lang="item.language">
                {{ item.label }}
              </option>
            </optgroup>
          </select>
        </label>
      </div>
      <div class="bar-actions">
        <button v-if="modified" type="button" class="icon-btn" :title="t.reset" :aria-label="t.reset" @click="reset">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 4v6h6M3 10a9 9 0 1 1 2 8" /></svg>
        </button>
        <button type="button" class="text-btn" :aria-expanded="editing" @click="edit">
          {{ editing ? t.done : t.edit }}
        </button>
      </div>
    </div>

    <div class="input-area">
      <textarea
        v-if="editing"
        ref="editor"
        v-model="message"
        dir="auto"
        rows="3"
        :aria-label="t.message"
        :placeholder="t.placeholder"
        spellcheck="false"
        @keydown.esc="edit"
        @keydown.ctrl.enter="edit"
        @keydown.meta.enter="edit"
      />
      <div
        v-else
        :key="preset"
        class="sample"
        :class="{ markup: html }"
        :lang="'language' in current ? current.language : undefined"
        :title="t.clickToEdit"
        dir="auto"
        @click="edit"
      >
        <template v-if="highlight">{{ highlight.before }}<mark>{{ highlight.match }}</mark>{{ highlight.after }}</template>
        <template v-else>{{ message || t.placeholder }}</template>
      </div>
      <div v-if="editing || detailed || preset === 'bare'" class="controls">
        <label class="select-opt">
          <span>{{ t.format }}</span>
          <select v-model="html" :aria-label="t.format">
            <option :value="false">{{ t.text }}</option>
            <option :value="true">html</option>
          </select>
        </label>
        <label><input v-model="alphanumeric" type="checkbox" /><code>{{ t.allowAlpha }}</code></label>
        <label><input v-model="allowBareCode" type="checkbox" /><code>{{ t.allowBare }}</code></label>
      </div>
    </div>

    <div class="output-area">
      <div class="output-head">
        <div class="decision" :class="decisionState" role="status" aria-atomic="true">
          <span class="dot" aria-hidden="true" />
          <code>{{ analysis.reasons.includes("input_too_long") ? "input_too_long" : decisionState }}</code>
          <span v-if="result" class="visually-hidden">{{ result.code }}</span>
        </div>
        <button
          type="button"
          class="json-toggle"
          :class="{ active: showJson }"
          :aria-pressed="showJson"
          @click="showJson = !showJson"
        >
          {{ t.json }}
        </button>
      </div>

      <pre v-if="showJson" class="json-out">{{ jsonPreview }}</pre>

      <template v-else-if="result">
        <div class="result-row">
          <div :key="result.code" class="digits" :class="{ long: result.code.length > 6 }" aria-hidden="true">
            <span v-for="(char, index) in result.code" :key="index">{{ char }}</span>
          </div>
          <button type="button" class="copy-btn" :title="t[copyState]" :aria-label="t[copyState]" @click="copy">
            <svg v-if="copyState === 'copy'" viewBox="0 0 24 24" aria-hidden="true">
              <rect x="8" y="3" width="12" height="14" rx="2" /><path d="M15 17v2a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2h3" />
            </svg>
            <svg v-else-if="copyState === 'copied'" viewBox="0 0 24 24" aria-hidden="true"><path d="m4 12 5 5L20 6" /></svg>
            <svg v-else viewBox="0 0 24 24" aria-hidden="true"><path d="M5 5l14 14M5 19 19 5" /></svg>
            <span>{{ t[copyState] }}</span>
          </button>
        </div>
        <div v-if="result.provider || duration || result.domain || result.intent" class="meta">
          <span v-if="result.provider"><small>{{ t.source }}</small>{{ result.provider }}</span>
          <span v-if="result.domain"><small>domain</small>{{ result.domain }}</span>
          <span v-if="duration"><small>{{ t.expiry }}</small>{{ duration }}</span>
          <span v-if="result.intent"><small>intent</small>{{ result.intent }}</span>
        </div>
      </template>

      <div v-else class="empty">
        <code>null</code>
        <span>{{ analysis.reasons.includes("input_too_long") ? t.tooLong : (analysis.decision === "uncertain" ? t.manual : t.skip) }}</span>
      </div>
    </div>

    <details v-if="detailed" class="analysis">
      <summary>{{ t.details }} <code>{{ analysis.decision }}</code></summary>
      <pre>{{ jsonPreview }}</pre>
      <template v-if="analysis.candidates.length">
        <strong>{{ t.candidates }}</strong>
        <div v-for="(candidate, index) in analysis.candidates" :key="index" class="candidate">
          <code>{{ candidate.rawCode }}</code>
          <span>{{ candidate.vetoes ? t.vetoed : `logit ${candidate.logit}` }}</span>
        </div>
      </template>
      <template v-if="maskedText">
        <strong>{{ t.masked }}</strong>
        <pre>{{ maskedText }}</pre>
      </template>
    </details>
  </div>
</template>

<style scoped>
.playground {
  border: 1px solid var(--ox-border);
  border-radius: 12px;
  background: var(--vp-c-bg);
  color: var(--vp-c-text-1);
  overflow: hidden;
  font-size: 14px;
  line-height: 1.5;
  box-shadow: 0 1px 2px rgb(15 23 42 / 4%), 0 8px 24px -12px rgb(15 23 42 / 10%);
}
.detailed {
  margin: 20px 0;
  scroll-margin-top: calc(var(--vp-nav-height) + 24px);
  box-shadow: none;
}
svg {
  width: 15px;
  height: 15px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.9;
  stroke-linecap: round;
  stroke-linejoin: round;
  flex-shrink: 0;
}

.bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 10px 14px;
  background: var(--vp-c-bg-soft);
  border-bottom: 1px solid var(--ox-border);
}
.presets {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
  min-width: 0;
}
.presets button,
.more-select {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 28px;
  padding: 0 10px;
  border-radius: 6px;
  font-size: 12.5px;
  font-weight: 500;
  color: var(--vp-c-text-2);
  border: 1px solid transparent;
  background: transparent;
  cursor: pointer;
  transition: color 140ms, background-color 140ms, border-color 140ms;
}
.presets button:hover,
.more-select:hover {
  color: var(--vp-c-text-1);
  background: var(--vp-c-bg);
}
.presets button.active,
.more-select.active {
  color: var(--vp-c-brand-1);
  background: var(--vp-c-bg);
  border-color: var(--ox-border);
  font-weight: 600;
}
.more-select {
  position: relative;
  max-width: 140px;
}
.more-select span:first-child {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.more-select select {
  position: absolute;
  inset: 0;
  opacity: 0;
  width: 100%;
  height: 100%;
  cursor: pointer;
  color: var(--vp-c-text-1);
  background: var(--vp-c-bg);
}
.bar-actions {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}
.icon-btn,
.text-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 28px;
  padding: 0 9px;
  border-radius: 6px;
  font-size: 12.5px;
  font-weight: 550;
  color: var(--vp-c-text-2);
  border: 1px solid var(--ox-border);
  background: var(--vp-c-bg);
  cursor: pointer;
  transition: color 140ms, border-color 140ms;
}
.icon-btn { padding: 0 7px; }
.icon-btn:hover,
.text-btn:hover {
  color: var(--vp-c-brand-1);
  border-color: var(--vp-c-brand-1);
}

.input-area {
  padding: 16px 18px;
  border-bottom: 1px solid var(--ox-border);
}
.sample,
textarea {
  display: block;
  width: 100%;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-size: 15px;
  line-height: 1.6;
  min-height: 3.2em;
}
.sample {
  cursor: text;
  max-height: 7em;
  overflow-y: auto;
  animation: ox-enter 160ms var(--ox-ease);
}
.sample.markup {
  font-family: var(--vp-font-family-mono);
  font-size: 13px;
}
.sample mark {
  color: var(--vp-c-brand-1);
  font-weight: 600;
  border-radius: 4px;
  background: var(--ox-selected);
  padding: 1px 4px;
  box-decoration-break: clone;
  -webkit-box-decoration-break: clone;
}
textarea {
  resize: vertical;
  border: 1px solid var(--ox-border);
  border-radius: 6px;
  padding: 8px 10px;
  background: var(--vp-c-bg-soft);
  color: var(--vp-c-text-1);
  font-family: var(--vp-font-family-mono);
  font-size: 13.5px;
}
.controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 16px;
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px dashed var(--ox-border);
  font-size: 12.5px;
  color: var(--vp-c-text-2);
}
.controls label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
}
.controls code {
  font-family: var(--vp-font-family-mono);
  font-size: 12px;
  color: var(--vp-c-text-1);
}
.controls input { accent-color: var(--vp-c-brand-1); }
.controls select {
  border: 1px solid var(--ox-border);
  border-radius: 5px;
  padding: 2px 6px;
  background: var(--vp-c-bg);
  color: var(--vp-c-text-1);
  font-family: var(--vp-font-family-mono);
  font-size: 12px;
  appearance: auto;
}

.output-area {
  padding: 14px 18px 18px;
}
.output-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 12px;
}
.decision {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 3px 9px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
}
.decision code {
  font-family: var(--vp-font-family-mono);
  background: transparent;
  padding: 0;
  color: inherit;
}
.decision .dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: currentColor;
}
.decision.accept {
  color: var(--ox-green);
  background: var(--ox-green-soft);
}
.decision.uncertain {
  color: var(--ox-amber);
  background: var(--ox-amber-soft);
}
.decision.reject {
  color: var(--vp-c-text-2);
  background: var(--vp-c-bg-soft);
}
.json-toggle {
  height: 26px;
  padding: 0 8px;
  border-radius: 6px;
  font-family: var(--vp-font-family-mono);
  font-size: 11.5px;
  font-weight: 600;
  color: var(--vp-c-text-2);
  border: 1px solid var(--ox-border);
  background: var(--vp-c-bg);
  cursor: pointer;
}
.json-toggle:hover,
.json-toggle.active {
  color: var(--vp-c-brand-1);
  border-color: var(--vp-c-brand-1);
  background: var(--vp-c-brand-soft);
}
.json-out {
  margin: 0;
  padding: 12px;
  border-radius: 8px;
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--ox-border);
  font-family: var(--vp-font-family-mono);
  font-size: 12.5px;
  line-height: 1.55;
  overflow-x: auto;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.result-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.digits {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}
.digits span {
  width: 38px;
  height: 44px;
  display: grid;
  place-items: center;
  border-radius: 8px;
  border: 1px solid var(--ox-border);
  background: var(--ox-cell-bg);
  color: var(--vp-c-brand-1);
  font: 700 22px/1 var(--vp-font-family-mono);
}
.digits.long span {
  width: 32px;
  height: 40px;
  font-size: 18px;
}
.copy-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 34px;
  padding: 0 11px;
  border-radius: 7px;
  border: 1px solid var(--ox-border);
  background: var(--vp-c-bg);
  color: var(--vp-c-text-2);
  font-size: 12.5px;
  font-weight: 550;
  cursor: pointer;
  flex-shrink: 0;
  transition: color 140ms, border-color 140ms;
}
.copy-btn:hover {
  color: var(--vp-c-brand-1);
  border-color: var(--vp-c-brand-1);
}

.meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 14px;
}
.meta span {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 9px;
  border-radius: 6px;
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--ox-border);
  font-size: 12.5px;
  color: var(--vp-c-text-1);
}
.meta small {
  font-family: var(--vp-font-family-mono);
  font-size: 11px;
  color: var(--vp-c-text-3);
}

.empty {
  min-height: 58px;
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 10px;
  color: var(--vp-c-text-2);
  font-size: 13.5px;
}
.empty code {
  font: 650 18px/1 var(--vp-font-family-mono);
  color: var(--vp-c-text-1);
  padding: 3px 8px;
  border-radius: 6px;
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--ox-border);
}

.analysis {
  border-top: 1px solid var(--ox-border);
  padding: 12px 18px;
  font-size: 13px;
  background: var(--vp-c-bg-soft);
}
.analysis summary {
  cursor: pointer;
  font-weight: 600;
  color: var(--vp-c-text-1);
}
.analysis summary code { margin-left: 6px; }
.analysis pre {
  margin: 10px 0;
  padding: 10px 12px;
  border-radius: 6px;
  border: 1px solid var(--ox-border);
  background: var(--vp-c-bg);
  font-family: var(--vp-font-family-mono);
  font-size: 12px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.analysis strong {
  display: block;
  margin: 12px 0 6px;
  font-size: 12.5px;
  color: var(--vp-c-text-2);
}
.candidate {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 3px 0;
  font-family: var(--vp-font-family-mono);
  font-size: 12.5px;
}

@media (max-width: 520px) {
  .bar { padding: 8px 10px; }
  .input-area, .output-area { padding: 12px 14px; }
  .digits span { width: 32px; height: 38px; font-size: 18px; }
  .digits.long span { width: 27px; height: 34px; font-size: 15px; }
  .copy-btn span { display: none; }
}
</style>
