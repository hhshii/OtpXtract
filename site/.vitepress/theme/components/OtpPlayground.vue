<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref, watch } from "vue";
import { useData } from "vitepress";
import { analyze } from "@otpxtract";
import { examples, messages } from "../playground";
import type { data as languageSamples } from "../samples.data";
import { useLocale } from "../useLocale";

const props = defineProps<{ detailed?: boolean; samples?: typeof languageSamples }>();
const t = useLocale(messages);
const { lang } = useData();
type Preset = "sms" | keyof typeof examples;
const presets = computed(() => {
  const rows = Object.entries(examples).map(([id, message]) => ({
    id, message, label: id === "WebOTP" ? id : t.value[id as keyof typeof t.value],
  }));
  return [{ id: "sms", label: "SMS", message: t.value.sms }, ...rows];
});
const preset = ref("sms");
const current = computed(() => props.samples?.find(item => item.language === preset.value)
  ?? presets.value.find(item => item.id === preset.value)
  ?? presets.value[0]);
const message = ref(t.value.sms);
const html = ref(false);
const alphanumeric = ref(true);
const allowBareCode = ref(false);
const editing = ref(false);
const chooser = ref<HTMLSelectElement>();
const editor = ref<HTMLTextAreaElement>();
const modified = computed(() => message.value !== current.value.message ||
  html.value !== (preset.value === "html") || allowBareCode.value || !alphanumeric.value);

function reset() {
  message.value = current.value.message;
  html.value = preset.value === "html";
  alphanumeric.value = true;
  allowBareCode.value = false;
  editing.value = false;
}

watch(lang, reset);

async function selectExample(key: Preset) {
  preset.value = key;
  reset();
  await nextTick();
  chooser.value?.focus({ preventScroll: true });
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
const highlight = computed(() => {
  // HTML spans refer to the parsed text, not to the markup in the editor.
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
const decisionLabel = computed(() => {
  if (result.value) return t.value.accept;
  if (analysis.value.reasons.includes("input_too_long")) return t.value.tooLong;
  return analysis.value.decision === "uncertain" ? t.value.review : t.value.reject;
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
  const current = attempt;
  try {
    await navigator.clipboard.writeText(result.value.code);
    if (current === attempt) copyState.value = "copied";
  } catch {
    if (current === attempt) copyState.value = "failed";
  }
  if (current === attempt) copyTimeout = setTimeout(resetCopy, 1800);
}
</script>

<template>
  <div class="playground" :class="{ detailed }">
    <div class="toolbar">
      <label class="example-select">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <rect x="2" y="4" width="20" height="16" rx="3" />
          <path d="m3 6 9 7 9-7" />
        </svg>
        <span>{{ modified ? t.custom : current.label }}</span>
        <span class="vpi-chevron-down" aria-hidden="true"></span>
        <select ref="chooser" v-model="preset" :aria-label="t.select" @change="reset">
          <option v-for="item in presets" :key="item.id" :value="item.id">{{ item.label }}</option>
          <optgroup v-if="samples" :label="t.languages">
            <option v-for="item in samples" :key="item.language" :value="item.language" :lang="item.language">
              {{ item.label }}
            </option>
          </optgroup>
        </select>
      </label>
      <button v-if="modified" type="button" class="reset" :aria-label="t.reset" :title="t.reset" @click="reset">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 4v6h6M3 10a9 9 0 1 1 2 8" /></svg>
      </button>
      <button type="button" class="edit" :aria-expanded="editing" @click="edit">
        <svg v-if="!editing" viewBox="0 0 24 24" aria-hidden="true">
          <path d="m4 16 12.5-12.5a2.8 2.8 0 0 1 4 4L8 20l-5 1zM14 6l4 4" />
        </svg>
        <svg v-else viewBox="0 0 24 24" aria-hidden="true"><path d="m4 12 5 5L20 6" /></svg>
        {{ editing ? t.done : t.edit }}
      </button>
    </div>

    <div class="input">
      <textarea v-if="editing" ref="editor" v-model="message" dir="auto" rows="3"
        :aria-label="t.message" :placeholder="t.placeholder" spellcheck="false"
        @keydown.esc="edit" @keydown.ctrl.enter="edit" @keydown.meta.enter="edit" />
      <div v-else :key="preset" class="sample" :class="{ markup: html }"
        :lang="'language' in current ? current.language : undefined" dir="auto" @click="edit">
        <template v-if="highlight">{{ highlight.before }}<mark>{{ highlight.match }}</mark>{{ highlight.after }}</template>
        <template v-else>{{ message || t.placeholder }}</template>
      </div>
      <div v-if="editing || detailed || preset === 'bare'" class="controls">
        <select v-model="html" :aria-label="t.format">
          <option :value="false">{{ t.text }}</option>
          <option :value="true">HTML</option>
        </select>
        <label><input v-model="alphanumeric" type="checkbox" />{{ t.allowAlpha }}</label>
        <label><input v-model="allowBareCode" type="checkbox" />{{ t.allowBare }}</label>
      </div>
    </div>

    <div class="output">
      <div class="decision" role="status" aria-atomic="true">
        <svg v-if="result" viewBox="0 0 24 24" class="ok" aria-hidden="true"><path d="m6.5 12 3.6 3.6 7.4-7.4" /></svg>
        <svg v-else viewBox="0 0 24 24" class="neutral" aria-hidden="true"><circle cx="12" cy="12" r="10" /><path d="M8 12h8" /></svg>
        {{ decisionLabel }}
        <span v-if="result" class="visually-hidden">{{ result.code }}</span>
      </div>
      <template v-if="result">
        <div class="code-row">
          <div :key="result.code" class="digits" :class="{ long: result.code.length > 6 }" aria-hidden="true">
            <span v-for="(char, index) in result.code" :key="index" :style="{ '--i': index }">{{ char }}</span>
          </div>
          <button type="button" class="copy-result" :title="t[copyState]" :aria-label="t[copyState]" @click="copy">
            <svg v-if="copyState === 'copy'" viewBox="0 0 24 24" aria-hidden="true">
              <rect x="8" y="3" width="12" height="14" rx="2" /><path d="M15 17v2a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2h3" />
            </svg>
            <svg v-else-if="copyState === 'copied'" viewBox="0 0 24 24" aria-hidden="true"><path d="m4 12 5 5L20 6" /></svg>
            <svg v-else viewBox="0 0 24 24" aria-hidden="true"><path d="M5 5l14 14M5 19 19 5" /></svg>
            <span role="status" class="feedback">{{ copyState !== 'copy' ? t[copyState] : '' }}</span>
          </button>
        </div>
        <div class="meta">
          <span v-if="result.provider" :title="t.source">
            <svg v-if="result.provider === 'GitHub'" viewBox="0 0 24 24" aria-hidden="true" style="stroke: none">
              <path fill="currentColor" d="M12 .297c-6.63 0-12 5.373-12 12c0 5.303 3.438 9.8 8.205 11.385c.6.113.82-.258.82-.577c0-.285-.01-1.04-.015-2.04c-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729c1.205.084 1.838 1.236 1.838 1.236c1.07 1.835 2.809 1.305 3.495.998c.108-.776.417-1.305.76-1.605c-2.665-.3-5.466-1.332-5.466-5.93c0-1.31.465-2.38 1.235-3.22c-.135-.303-.54-1.523.105-3.176c0 0 1.005-.322 3.3 1.23c.96-.267 1.98-.399 3-.405c1.02.006 2.04.138 3 .405c2.28-1.552 3.285-1.23 3.285-1.23c.645 1.653.24 2.873.12 3.176c.765.84 1.23 1.91 1.23 3.22c0 4.61-2.805 5.625-5.475 5.92c.42.36.81 1.096.81 2.22c0 1.606-.015 2.896-.015 3.286c0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12"/>
            </svg>
            {{ result.provider }}
          </span>
          <span v-if="duration" :title="t.expiry">
            <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9.5" /><path d="M12 6v6l4 2" /></svg>
            {{ duration }}
          </span>
          <span v-if="result.domain">{{ result.domain }}</span>
        </div>
      </template>
      <div v-else class="empty">
        <code>null</code>
        {{ analysis.decision === 'uncertain' ? t.manual : t.skip }}
      </div>
    </div>
    <details v-if="detailed" class="analysis">
      <summary>{{ t.details }} <code>{{ analysis.decision }}</code></summary>
      <pre>{{ JSON.stringify({ decision: analysis.decision, reasons: analysis.reasons, result }, null, 2) }}</pre>
      <template v-if="analysis.candidates.length">
        <strong>{{ t.candidates }}</strong>
        <div v-for="(candidate, index) in analysis.candidates" :key="index" class="candidate">
          <code>{{ candidate.rawCode }}</code>
          <span>{{ candidate.vetoes ? t.vetoed : 'Q10 ' + candidate.logit }}</span>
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
  --inset: clamp(20px, 2vw, 32px);
  position: relative;
  border: 1px solid var(--ox-line);
  border-radius: 18px;
  padding: 0 var(--inset);
  color: var(--vp-c-text-1);
  background: var(--vp-c-bg);
  box-shadow: 0 14px 38px -12px rgb(20 62 166 / 14%), 0 3px 12px rgb(20 56 115 / 8%);
  font-size: clamp(15px, 1.1vw, 17px);
  line-height: 1.45;
  container-type: inline-size;
}
.detailed {
  margin: 22px 0;
  scroll-margin-top: calc(var(--vp-nav-height) + 64px);
  box-shadow: none;
  --inset: 24px;
}
.detailed .sample { min-height: 1.5em; }
.detailed .digits { max-width: 520px; }
.detailed .digits span { max-width: 76px; }
.detailed .code-row { gap: 16px; }
svg {
  height: 1.22em;
  width: 1.22em;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.95;
  stroke-linecap: round;
  stroke-linejoin: round;
  flex-shrink: 0;
}
.toolbar, .edit, .example-select, .meta, .meta span, .decision, .code-row, .digits, .controls, .controls label {
  display: flex;
  align-items: center;
}
.toolbar { padding: 14px 0; gap: 12px; border-bottom: 1px solid var(--vp-c-divider); }
.example-select {
  position: relative;
  margin-right: auto;
  min-width: 0;
  padding: 0 12px;
  border: 1px solid var(--ox-line);
  border-radius: 8px;
  gap: 14px;
  height: 42px;
  font-weight: 540;
  transition: border-color 160ms;
}
.example-select span:first-of-type { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.example-select .vpi-chevron-down { flex-shrink: 0; }
.example-select select {
  position: absolute;
  inset: 0;
  opacity: 0;
  height: 100%;
  width: 100%;
  cursor: pointer;
}
.playground select { color: var(--vp-c-text-1); background-color: var(--vp-c-bg); }
.example-select:focus-within { outline: 2px solid var(--vp-c-brand-1); outline-offset: 2px; }
.example-select:hover, .copy-result:hover { border-color: var(--vp-c-brand-1); }
button {
  font-weight: 530;
  font-size: inherit;
  color: var(--vp-c-text-2);
  min-height: 40px;
  transition: color 150ms, transform 130ms var(--ox-ease);
}
button:hover { color: var(--vp-c-brand-1); }
button:active { transform: scale(0.96); }
.edit { gap: 9px; flex-shrink: 0; }
.reset { padding: 0 6px; }
.input { padding: 16px 0; border-bottom: 1px dashed var(--ox-line); }
.sample, textarea {
  display: block;
  width: 100%;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-size: clamp(17px, 1.48vw, 23px);
  font-weight: 450;
  line-height: 1.48;
  min-height: 3em;
}
.sample {
  cursor: text;
  max-height: 6em;
  overflow-y: auto;
  animation: ox-enter 180ms var(--ox-ease);
}
.sample.markup { font-family: var(--vp-font-family-mono); font-size: 0.95em; }
.sample mark {
  color: inherit;
  border-radius: 4px;
  background: linear-gradient(var(--ox-selected) 0 0) left / 100% 100% no-repeat;
  padding-inline: 0.16em;
  box-decoration-break: clone;
  -webkit-box-decoration-break: clone;
  white-space: nowrap;
  animation: select-code 260ms var(--ox-ease);
}
textarea { resize: vertical; border-radius: 4px; padding: 4px; }
.controls { gap: 8px 16px; flex-wrap: wrap; margin-top: 12px; color: var(--vp-c-text-2); font-size: 14px; }
.controls label { gap: 6px; cursor: pointer; }
.controls input { accent-color: var(--vp-c-brand-1); }
.controls select { border: 1px solid var(--ox-line); border-radius: 6px; padding: 4px 8px; appearance: auto; }
.output { padding: 18px 0 22px; }
.decision { font-size: 1.12em; font-weight: 660; gap: 10px; letter-spacing: -0.02em; }
.ok { background: var(--ox-green); color: white; border-radius: 50%; stroke-width: 2.6; }
.neutral { color: var(--vp-c-text-2); }
.code-row { gap: 4%; margin: 16px 0 0; }
.digits { gap: 1.8%; flex: 1; min-width: 0; }
.digits span {
  flex: 1;
  max-width: 13.3cqw;
  aspect-ratio: 1;
  display: grid;
  place-items: center;
  border-radius: 14%;
  font: 680 min(8.4cqw, 50px)/1 var(--vp-font-family-mono);
  background: var(--ox-cell);
  color: var(--vp-c-brand-1);
  animation: digit-in 250ms var(--ox-ease) calc(55ms + 22ms * var(--i)) backwards;
}
.digits.long span { font-size: min(6.2cqw, 38px); }
.copy-result {
  position: relative;
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: clamp(38px, 8.5cqw, 48px);
  aspect-ratio: 1;
  border: 1px solid var(--ox-line);
  border-radius: 9px;
  box-shadow: 0 2px 3px rgb(20 39 85 / 6%);
}
.copy-result svg { width: 1.4em; height: 1.4em; }
.feedback:not(:empty) {
  position: absolute;
  bottom: calc(100% + 6px);
  right: 0;
  background: var(--vp-c-text-1);
  color: var(--vp-c-bg);
  padding: 5px 10px;
  border-radius: 6px;
  font-size: 13px;
  white-space: nowrap;
}
.meta {
  gap: 10px 20px;
  flex-wrap: wrap;
  margin-top: 26px;
  color: var(--vp-c-text-2);
  min-height: 1.45em;
}
.meta span { gap: 10px; overflow-wrap: anywhere; min-width: 0; }
.meta span + span { border-left: 1px solid var(--ox-line); padding-left: 20px; }
.empty {
  min-height: calc(min(13.3cqw, 76px) + 1.45em + 42px);
  display: flex;
  flex-direction: column;
  justify-content: center;
  color: var(--vp-c-text-2);
  gap: 8px;
}
.empty code { font: 600 1.8em/1.2 var(--vp-font-family-mono); color: var(--vp-c-text-1); }
.analysis { border-top: 1px solid var(--vp-c-divider); padding: 16px 0; font-size: 14px; }
.analysis summary { cursor: pointer; font-weight: 550; margin: 0; }
.analysis summary code { margin-left: 8px; }
.analysis pre { overflow-wrap: anywhere; white-space: pre-wrap; background: var(--vp-c-bg-soft); padding: 14px; border-radius: 8px; margin: 14px 0; }
.analysis strong { display: block; margin: 14px 0 8px; }
.candidate { display: flex; gap: 16px; justify-content: space-between; padding-block: 3px; }
.candidate code { overflow-wrap: anywhere; }
@keyframes select-code { from { background-size: 0% 100%; } }
@keyframes digit-in {
  from { transform: translateY(16%) scale(0.95); opacity: 0; }
  to { transform: translateY(0) scale(1); opacity: 1; }
}
@media (max-width: 640px) {
  .playground { --inset: 16px; border-radius: 14px; font-size: 14px; }
  .toolbar { padding-block: 8px; gap: 6px; }
  .example-select { height: 36px; gap: 9px; padding-inline: 9px; }
  .input { padding-block: 12px; }
  .sample, textarea { font-size: 16px; }
  .output { padding-block: 14px 16px; }
  .code-row { margin-top: 12px; }
  .meta { margin-top: 16px; gap: 8px 12px; }
  .meta span + span { padding-left: 12px; }
}
</style>
