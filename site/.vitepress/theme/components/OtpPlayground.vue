<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { analyze } from "@otpxtract";

const props = defineProps<{ lang?: "en" | "zh" }>();
const isZh = computed(() => props.lang === "zh");

interface Preset {
  id: string;
  labelEn: string;
  labelZh: string;
  channelEn: string;
  channelZh: string;
  format: "text" | "html";
  text: string;
}

const presets: Preset[] = [
  {
    id: "cn-bank",
    labelEn: "Bank SMS",
    labelZh: "银行短信",
    channelEn: "SMS · zh-CN",
    channelZh: "短信 · 中文",
    format: "text",
    text: "【招商银行】您的登录验证码为 605281，5分钟内有效，请勿泄露。",
  },
  {
    id: "card-decoy",
    labelEn: "Card + OTP",
    labelZh: "尾号干扰",
    channelEn: "SMS · Decoy Filter",
    channelZh: "短信 · 尾号防误判",
    format: "text",
    text: "Verification code for your card ending in 4321: 904812. Valid for 3 minutes.",
  },
  {
    id: "html-email",
    labelEn: "HTML Email",
    labelZh: "HTML 邮件",
    channelEn: "Raw HTML · CSS/Order Decoys",
    channelZh: "原始 HTML · 过滤色值与订单号",
    format: "html",
    text: "<html><head><style>body{color:#1A2B3C}</style></head><body><p>Welcome to Northstar!</p><p>Your verification code is:</p><div style='font-size:28px;font-weight:bold;text-align:center'>739205</div><p>Valid for 10 minutes. Order #918273.</p><a href='https://demo.example/track/554433'>Unsubscribe</a></body></html>",
  },
  {
    id: "alpha-otp",
    labelEn: "Alphanumeric",
    labelZh: "字母+数字",
    channelEn: "SMS · Mixed Code",
    channelZh: "短信 · 字母数字混合码",
    format: "text",
    text: "Use security code 4F8B-2C1A to sign in to CloudVault. Expires in 5 minutes.",
  },
  {
    id: "webotp",
    labelEn: "WebOTP",
    labelZh: "WebOTP",
    channelEn: "SMS · Origin-Bound",
    channelZh: "短信 · 域名绑定",
    format: "text",
    text: "Your GitHub verification code is 482917. Valid for 10 minutes.\n@github.com #482917",
  },
  {
    id: "zero-fa",
    labelEn: "Door Code (Trap)",
    labelZh: "门禁码（负样本）",
    channelEn: "Non-OTP · Should Stay Quiet",
    channelZh: "非验证码 · 应保持静默",
    format: "text",
    text: "Building lobby door code is 1389 for deliveries today. Call 555-0199 if locked.",
  },
];

const activeIndex = ref(0);
const inputText = ref(presets[0].text);
const inputFormat = ref<"text" | "html">(presets[0].format);
const alphanumeric = ref(true);
const allowBareCode = ref(false);
const isEditing = ref(false);
const isHovered = ref(false);
const autoPlay = ref(true);
const prefersReducedMotion = ref(false);
const cycleEpoch = ref(0);
const scanPulse = ref(0);
const copied = ref(false);

// Sliding tab pill via GPU-composited clip-path (zero width/layout animation)
const tabInnerRef = ref<HTMLElement | null>(null);
const tabRefs = ref<HTMLElement[]>([]);
const pillStyle = ref<{ clipPath: string; opacity: number }>({
  clipPath: "inset(0px 100% 0px 0px round 7px)",
  opacity: 0,
});

const CYCLE_MS = 4800;
let timer: ReturnType<typeof setInterval> | null = null;
let copyTimer: ReturnType<typeof setTimeout> | null = null;
let resizeObserver: ResizeObserver | null = null;

function setTabRef(el: unknown, idx: number) {
  if (el instanceof HTMLElement) {
    tabRefs.value[idx] = el;
  }
}

function updatePill() {
  const inner = tabInnerRef.value;
  const btn = tabRefs.value[activeIndex.value];
  if (!inner || !btn || isEditing.value) {
    pillStyle.value = { ...pillStyle.value, opacity: 0 };
    return;
  }
  const totalW = inner.offsetWidth;
  const left = btn.offsetLeft;
  const right = Math.max(0, totalW - (left + btn.offsetWidth));
  pillStyle.value = {
    clipPath: `inset(0px ${right.toFixed(1)}px 0px ${left.toFixed(1)}px round 7px)`,
    opacity: 1,
  };
}

function stopTimer() {
  if (timer) {
    clearInterval(timer);
    timer = null;
  }
}

function startTimer() {
  stopTimer();
  if (!autoPlay.value || prefersReducedMotion.value || isEditing.value || isHovered.value) return;
  timer = setInterval(() => {
    selectPreset((activeIndex.value + 1) % presets.length, false);
  }, CYCLE_MS);
}

function onPointerEnter() {
  isHovered.value = true;
  stopTimer();
}

function onPointerLeave() {
  isHovered.value = false;
  if (autoPlay.value && !isEditing.value && !prefersReducedMotion.value) {
    cycleEpoch.value++;
    startTimer();
  }
}

function selectPreset(idx: number, userTriggered = true) {
  if (userTriggered) {
    autoPlay.value = false;
    stopTimer();
  }
  activeIndex.value = idx;
  isEditing.value = false;
  inputText.value = presets[idx].text;
  inputFormat.value = presets[idx].format;
  cycleEpoch.value++;
  scanPulse.value++;
  copied.value = false;
  nextTick(updatePill);
}

function toggleAutoPlay() {
  autoPlay.value = !autoPlay.value;
  if (autoPlay.value) {
    isEditing.value = false;
    inputText.value = presets[activeIndex.value].text;
    inputFormat.value = presets[activeIndex.value].format;
    cycleEpoch.value++;
    startTimer();
    nextTick(updatePill);
  } else {
    stopTimer();
  }
}

function enterCustomEdit() {
  autoPlay.value = false;
  stopTimer();
  isEditing.value = true;
  nextTick(updatePill);
}

function onTextareaInput() {
  if (!isEditing.value) {
    autoPlay.value = false;
    stopTimer();
    isEditing.value = true;
    nextTick(updatePill);
  }
}

async function copyCode(code: string) {
  try {
    await navigator.clipboard.writeText(code);
    copied.value = true;
    if (copyTimer) clearTimeout(copyTimer);
    copyTimer = setTimeout(() => {
      copied.value = false;
    }, 1500);
  } catch {
    // Ignore clipboard failure in restricted contexts
  }
}

onMounted(() => {
  if (typeof window !== "undefined") {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    prefersReducedMotion.value = mq.matches;
    if (mq.matches) autoPlay.value = false;
    mq.addEventListener?.("change", (e) => {
      prefersReducedMotion.value = e.matches;
      if (e.matches) {
        autoPlay.value = false;
        stopTimer();
      }
    });
  }
  nextTick(() => {
    updatePill();
    startTimer();
  });
  if (typeof document !== "undefined" && "fonts" in document) {
    document.fonts.ready.then(updatePill).catch(() => {});
  }
  if (typeof ResizeObserver !== "undefined" && tabInnerRef.value) {
    resizeObserver = new ResizeObserver(updatePill);
    resizeObserver.observe(tabInnerRef.value);
  }
});

onBeforeUnmount(() => {
  stopTimer();
  if (copyTimer) clearTimeout(copyTimer);
  resizeObserver?.disconnect();
});

watch(isZh, () => nextTick(updatePill));

// Real synchronous local extraction (no fake data)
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

// Build inline highlighted segments for plain-text messages using real candidate spans
interface TextSegment {
  text: string;
  kind: "plain" | "accepted" | "vetoed" | "rejected";
}

const highlightedSegments = computed<TextSegment[]>(() => {
  const raw = inputText.value;
  const a = runResult.value.analysis;
  if (inputFormat.value === "html" || !raw) {
    return [{ text: raw, kind: "plain" }];
  }

  // Convert codepoint offsets to UTF-16 indices cleanly
  const cps = Array.from(raw);
  const cpToU16: number[] = new Array(cps.length + 1);
  let u16 = 0;
  for (let i = 0; i < cps.length; i++) {
    cpToU16[i] = u16;
    u16 += cps[i].length;
  }
  cpToU16[cps.length] = u16;

  type Mark = { start: number; end: number; kind: "accepted" | "vetoed" | "rejected" };
  const marks: Mark[] = [];

  if (a.result && a.result.span.end > a.result.span.start) {
    marks.push({
      start: cpToU16[Math.min(a.result.span.start, cps.length)],
      end: cpToU16[Math.min(a.result.span.end, cps.length)],
      kind: "accepted",
    });
  }

  for (const c of a.candidates) {
    const s = cpToU16[Math.min(c.span.start, cps.length)];
    const e = cpToU16[Math.min(c.span.end, cps.length)];
    if (e <= s) continue;
    const overlapsAccepted = marks.some((m) => s < m.end && e > m.start);
    if (overlapsAccepted) continue;
    const isDuplicateAccepted = a.result && c.code === a.result.code && c.vetoes === 0;
    marks.push({
      start: s,
      end: e,
      kind: isDuplicateAccepted ? "accepted" : (c.vetoes !== 0 ? "vetoed" : "rejected"),
    });
  }

  marks.sort((x, y) => x.start - y.start);
  const segs: TextSegment[] = [];
  let cursor = 0;
  for (const m of marks) {
    if (m.start < cursor) continue;
    if (m.start > cursor) {
      segs.push({ text: raw.slice(cursor, m.start), kind: "plain" });
    }
    segs.push({ text: raw.slice(m.start, m.end), kind: m.kind });
    cursor = m.end;
  }
  if (cursor < raw.length) {
    segs.push({ text: raw.slice(cursor), kind: "plain" });
  }
  return segs.length ? segs : [{ text: raw, kind: "plain" }];
});

const codeChars = computed(() => {
  const code = runResult.value.analysis.result?.code ?? "";
  return Array.from(code);
});

const metaChips = computed(() => {
  const r = runResult.value.analysis.result;
  if (!r) return [];
  const chips: Array<{ key: string; val: string }> = [];
  if (r.provider) chips.push({ key: isZh.value ? "来源" : "provider", val: r.provider });
  if (r.expiresIn !== null) {
    const mins = r.expiresIn >= 60 && r.expiresIn % 60 === 0
      ? (isZh.value ? `${r.expiresIn / 60} 分钟` : `${r.expiresIn / 60}m`)
      : `${r.expiresIn}s`;
    chips.push({ key: isZh.value ? "有效期" : "expiresIn", val: mins });
  }
  if (r.domain) chips.push({ key: isZh.value ? "域名" : "domain", val: r.domain });
  if (r.intent) chips.push({ key: isZh.value ? "场景" : "intent", val: r.intent });
  chips.push({ key: isZh.value ? "置信度" : "confidence", val: `${(r.confidence * 100).toFixed(1)}%` });
  return chips;
});

function logitScale(logit: number): number {
  // Map [-2500, +8500] Q10 logit to [0.08, 1] so real GBDT margins are legible
  const clamped = Math.max(-2500, Math.min(8500, logit));
  return Math.max(0.08, (clamped + 2500) / 11000);
}

function charDelay(idx: number): string {
  // Shrinking-gap stagger (organic wave, never uniform metronome)
  const delays = [0, 28, 52, 72, 88, 100, 110, 118];
  return `${delays[Math.min(idx, delays.length - 1)]}ms`;
}

const currentPreset = computed(() => presets[activeIndex.value]);
const vetoedCount = computed(() => runResult.value.analysis.candidates.filter((c) => c.vetoes !== 0).length);
</script>

<template>
  <section class="ox-stage" @pointerenter="onPointerEnter" @pointerleave="onPointerLeave">
    <!-- Auto-cycle hairline progress (linear scaleX on GPU, only when playing and not hovered) -->
    <div class="ox-progress-rail" aria-hidden="true">
      <div
        v-if="autoPlay && !isEditing && !isHovered && !prefersReducedMotion"
        :key="cycleEpoch"
        class="ox-progress-fill"
        :style="{ animationDuration: `${CYCLE_MS}ms` }"
      />
    </div>

    <!-- Header -->
    <div class="ox-stage-head">
      <div class="ox-head-left">
        <span class="ox-live-dot" :class="{ paused: !autoPlay || isEditing }" />
        <span class="ox-stage-title">
          {{ isZh ? "本地实时拆解（浏览器直接跑，不发请求）" : "Live on-device pass (runs locally in your browser)" }}
        </span>
      </div>

      <div class="ox-head-right">
        <span class="ox-latency-chip">{{ runResult.elapsedUs }} µs</span>
        <button
          type="button"
          class="ox-icon-btn"
          :aria-label="autoPlay ? (isZh ? '暂停自动轮播' : 'Pause auto-play') : (isZh ? '继续自动轮播' : 'Resume auto-play')"
          @click="toggleAutoPlay"
        >
          {{ autoPlay && !isEditing ? (isZh ? "暂停" : "Pause") : (isZh ? "演示" : "Play") }}
        </button>
        <button
          type="button"
          class="ox-icon-btn"
          :class="{ active: isEditing }"
          @click="isEditing ? selectPreset(activeIndex, true) : enterCustomEdit()"
        >
          {{ isEditing ? (isZh ? "返回示例" : "Presets") : (isZh ? "贴入自己的文本" : "Paste your own") }}
        </button>
      </div>
    </div>

    <!-- Preset tabs with GPU clip-path sliding pill -->
    <div class="ox-tabs" role="tablist">
      <div ref="tabInnerRef" class="ox-tabs-inner">
        <div
          class="ox-tab-pill"
          aria-hidden="true"
          :style="{
            clipPath: pillStyle.clipPath,
            opacity: pillStyle.opacity,
          }"
        />
        <button
          v-for="(p, idx) in presets"
          :key="p.id"
          :ref="(el) => setTabRef(el, idx)"
          type="button"
          role="tab"
          :aria-selected="!isEditing && activeIndex === idx"
          class="ox-tab"
          :class="{ active: !isEditing && activeIndex === idx }"
          @click="selectPreset(idx, true)"
        >
          {{ isZh ? p.labelZh : p.labelEn }}
        </button>
      </div>
    </div>

    <!-- Main two-column extraction surface -->
    <div class="ox-grid">
      <!-- Left: Message inspection or live editor -->
      <div class="ox-pane ox-pane-in">
        <div class="ox-pane-label">
          <span>
            {{
              isEditing
                ? (isZh ? "自定义输入" : "Custom input")
                : (isZh ? currentPreset.channelZh : currentPreset.channelEn)
            }}
          </span>
          <span class="ox-format-tag">{{ inputFormat.toUpperCase() }}</span>
        </div>

        <div v-if="!isEditing" class="ox-msg-view" @click="enterCustomEdit" :title="isZh ? '点击即可编辑' : 'Click to edit'">
          <div
            v-if="!prefersReducedMotion"
            :key="scanPulse"
            class="ox-scan-beam"
            aria-hidden="true"
          />
          <div v-if="inputFormat === 'html'" class="ox-html-preview">
            <code class="ox-html-code">{{ inputText }}</code>
          </div>
          <p v-else class="ox-msg-text">
            <template v-for="(seg, sIdx) in highlightedSegments" :key="sIdx">
              <mark v-if="seg.kind === 'accepted'" :key="`a-${scanPulse}-${sIdx}`" class="ox-hl ox-hl-accept">{{ seg.text }}</mark>
              <span v-else-if="seg.kind === 'vetoed'" :key="`v-${scanPulse}-${sIdx}`" class="ox-hl ox-hl-veto">{{ seg.text }}</span>
              <span v-else-if="seg.kind === 'rejected'" :key="`r-${scanPulse}-${sIdx}`" class="ox-hl ox-hl-reject">{{ seg.text }}</span>
              <template v-else>{{ seg.text }}</template>
            </template>
          </p>
        </div>

        <textarea
          v-else
          v-model="inputText"
          rows="4"
          class="ox-textarea"
          :placeholder="isZh ? '把真实短信、通知或原始 HTML 邮件粘进来试试…' : 'Paste an SMS, notification, or raw HTML email…'"
          @input="onTextareaInput"
        />

        <!-- Compact pipeline telemetry -->
        <div class="ox-pipeline-strip">
          <span class="ox-pipe-step">
            <span class="ox-pipe-k">01</span> {{ isZh ? "Unicode 归一化" : "Canon" }}
          </span>
          <span class="ox-pipe-sep" aria-hidden="true">→</span>
          <span class="ox-pipe-step">
            <span class="ox-pipe-k">02</span>
            {{
              isZh
                ? `${runResult.analysis.candidates.length} 候选 · ${vetoedCount} 否决`
                : `${runResult.analysis.candidates.length} cand · ${vetoedCount} vetoed`
            }}
          </span>
          <span class="ox-pipe-sep" aria-hidden="true">→</span>
          <span class="ox-pipe-step">
            <span class="ox-pipe-k">03</span> {{ isZh ? "72 棵整数树" : "72 int trees" }}
          </span>
        </div>

        <!-- Inline options when editing -->
        <div v-if="isEditing" class="ox-controls">
          <label class="ox-toggle">
            <input
              type="checkbox"
              :checked="inputFormat === 'html'"
              @change="inputFormat = ($event.target as HTMLInputElement).checked ? 'html' : 'text'"
            />
            <span>HTML</span>
          </label>
          <label class="ox-toggle">
            <input v-model="alphanumeric" type="checkbox" />
            <span>{{ isZh ? "字母+数字码" : "Alphanumeric" }}</span>
          </label>
          <label class="ox-toggle">
            <input v-model="allowBareCode" type="checkbox" />
            <span>{{ isZh ? "允许纯数字裸码" : "Allow bare code" }}</span>
          </label>
        </div>
      </div>

      <!-- Right: Decision & Output -->
      <div class="ox-pane ox-pane-out">
        <div class="ox-pane-label">
          <span>{{ isZh ? "判定结果" : "Decision" }}</span>
          <span class="ox-pill" :class="`ox-pill-${runResult.analysis.decision}`">
            {{ runResult.analysis.decision.toUpperCase() }}
          </span>
        </div>

        <!-- Accepted code tiles -->
        <div v-if="runResult.analysis.result" class="ox-result-body">
          <div class="ox-code-row">
            <div class="ox-code-tiles" :aria-label="runResult.analysis.result.code">
              <span
                v-for="(ch, idx) in codeChars"
                :key="isEditing ? `e-${idx}-${ch}` : `p-${scanPulse}-${idx}-${ch}`"
                class="ox-tile"
                :class="{ 'ox-tile-animate': !isEditing && !prefersReducedMotion }"
                :style="!isEditing && !prefersReducedMotion ? { animationDelay: charDelay(idx) } : undefined"
              >
                {{ ch }}
              </span>
            </div>
            <button
              type="button"
              class="ox-copy-btn"
              @click="copyCode(runResult.analysis.result.code)"
            >
              {{ copied ? (isZh ? "已复制" : "Copied") : (isZh ? "复制" : "Copy") }}
            </button>
          </div>

          <div
            :key="isEditing ? 'meta-edit' : `meta-${scanPulse}`"
            class="ox-meta-chips"
            :class="{ 'ox-meta-animate': !isEditing && !prefersReducedMotion }"
          >
            <span v-for="chip in metaChips" :key="chip.key" class="ox-meta-chip">
              <span class="ox-meta-k">{{ chip.key }}</span>
              <span class="ox-meta-v">{{ chip.val }}</span>
            </span>
          </div>
        </div>

        <!-- Safely rejected / uncertain state -->
        <div
          v-else
          :key="isEditing ? 'rej-edit' : `rej-${scanPulse}`"
          class="ox-reject-box"
          :class="{ 'ox-meta-animate': !isEditing && !prefersReducedMotion }"
        >
          <div class="ox-reject-title">
            {{
              runResult.analysis.decision === "uncertain"
                ? (isZh ? "落入灰区，不自动填充" : "Uncertain — held back")
                : (isZh ? "返回 null，未误填" : "Returned null — stayed quiet")
            }}
          </div>
          <div class="ox-reject-sub">
            {{
              runResult.analysis.decision === "uncertain"
                ? (isZh ? "可调用 escalation() 脱敏后再交给 LLM，不会泄露真实数字。" : "Call escalation() to mask digits before asking an LLM.")
                : (isZh ? "命中结构否决或未过安全阈值，避免把门禁码、订单号或电话当成验证码。" : "Vetoed or below the calibrated logit bar, so non-OTP numbers never trigger autofill.")
            }}
          </div>
        </div>

        <!-- Candidate integer Q10 logit meter -->
        <div v-if="runResult.analysis.candidates.length > 0" class="ox-cands">
          <div class="ox-cands-head">
            <span>{{ isZh ? "候选打分（整数 Q10 logit）" : "Candidates (integer Q10 logit)" }}</span>
          </div>
          <div v-for="(c, idx) in runResult.analysis.candidates" :key="`${c.code}-${idx}`" class="ox-cand-row">
            <code class="ox-cand-code" :class="{ vetoed: c.vetoes !== 0 }">{{ c.code }}</code>
            <div class="ox-cand-bar-track">
              <div
                class="ox-cand-bar-fill"
                :class="{
                  accepted: runResult.analysis.result?.code === c.code && c.vetoes === 0,
                  vetoed: c.vetoes !== 0,
                }"
                :style="{ transform: `scaleX(${c.vetoes !== 0 ? 0.08 : logitScale(c.logit)})` }"
              />
            </div>
            <span class="ox-cand-score">
              {{ c.vetoes !== 0 ? (isZh ? "硬否决" : "vetoed") : (c.logit >= 0 ? `+${c.logit}` : `${c.logit}`) }}
            </span>
          </div>
        </div>

        <!-- Escalation preview if uncertain -->
        <div v-if="runResult.escalation" class="ox-esc">
          <div class="ox-cands-head">{{ isZh ? "escalation() 脱敏负载" : "escalation() masked payload" }}</div>
          <pre class="ox-pre">{{ runResult.escalation.maskedText }}</pre>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.ox-stage {
  position: relative;
  border: 1px solid var(--vp-c-divider);
  border-radius: 16px;
  background: var(--vp-c-bg-soft);
  padding: 18px 20px 20px;
  margin: 28px 0 12px;
  overflow: hidden;
}

.ox-progress-rail {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 2px;
  background: transparent;
  overflow: hidden;
}

.ox-progress-fill {
  height: 100%;
  width: 100%;
  background: var(--vp-c-brand-1);
  transform-origin: left center;
  animation: ox-progress linear forwards;
}

@keyframes ox-progress {
  from { transform: scaleX(0); }
  to { transform: scaleX(1); }
}

.ox-stage-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}

.ox-head-left {
  display: flex;
  align-items: center;
  gap: 8px;
}

.ox-live-dot {
  width: 8px;
  height: 8px;
  border-radius: 999px;
  background: var(--ox-ok-fg);
  flex-shrink: 0;
}

.ox-live-dot.paused {
  background: var(--ox-muted-fg);
  opacity: 0.65;
}

.ox-stage-title {
  font-size: 13.5px;
  font-weight: 600;
  color: var(--vp-c-text-1);
}

.ox-head-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.ox-latency-chip {
  font-family: var(--vp-font-family-mono);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  padding: 3px 8px;
  border-radius: 6px;
  background: var(--vp-c-bg);
  border: 1px solid var(--vp-c-divider);
  color: var(--vp-c-text-2);
}

.ox-icon-btn {
  font-size: 12px;
  font-weight: 500;
  padding: 4px 10px;
  border-radius: 8px;
  border: 1px solid var(--vp-c-divider);
  background: var(--vp-c-bg);
  color: var(--vp-c-text-2);
  cursor: pointer;
  transition:
    transform 140ms var(--ox-ease-out),
    border-color 150ms ease,
    color 150ms ease;
}

.ox-icon-btn:active {
  transform: scale(0.97);
}

.ox-icon-btn.active {
  border-color: var(--vp-c-brand-1);
  color: var(--vp-c-brand-1);
}

@media (hover: hover) and (pointer: fine) {
  .ox-icon-btn:hover {
    border-color: var(--vp-c-brand-1);
    color: var(--vp-c-text-1);
  }
}

/* Sliding-pill preset tabs (pure clip-path on GPU) */
.ox-tabs {
  overflow-x: auto;
  padding: 4px;
  margin-bottom: 14px;
  border-radius: 10px;
  background: var(--vp-c-bg);
  border: 1px solid var(--vp-c-divider);
  scrollbar-width: none;
}

.ox-tabs::-webkit-scrollbar {
  display: none;
}

.ox-tabs-inner {
  position: relative;
  display: inline-flex;
  gap: 4px;
  min-width: max-content;
}

.ox-tab-pill {
  position: absolute;
  inset: 0;
  background: var(--vp-c-brand-soft);
  box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--vp-c-brand-1) 28%, transparent);
  border-radius: 7px;
  pointer-events: none;
  transition:
    clip-path 240ms var(--ox-ease-in-out),
    opacity 160ms ease;
}

.ox-tab {
  position: relative;
  z-index: 1;
  padding: 5px 11px;
  border-radius: 7px;
  border: none;
  background: transparent;
  color: var(--vp-c-text-2);
  font-size: 12.5px;
  font-weight: 500;
  white-space: nowrap;
  cursor: pointer;
  transition:
    color 160ms ease,
    transform 140ms var(--ox-ease-out);
}

.ox-tab:active {
  transform: scale(0.97);
}

.ox-tab.active {
  color: var(--vp-c-brand-1);
  font-weight: 600;
}

@media (hover: hover) and (pointer: fine) {
  .ox-tab:hover:not(.active) {
    color: var(--vp-c-text-1);
  }
}

/* Two-column main surface */
.ox-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr);
  gap: 14px;
}

@media (max-width: 760px) {
  .ox-grid {
    grid-template-columns: 1fr;
  }
}

.ox-pane {
  background: var(--vp-c-bg);
  border: 1px solid var(--vp-c-divider);
  border-radius: 12px;
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.ox-pane-label {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 12px;
  font-weight: 600;
  color: var(--vp-c-text-2);
}

.ox-format-tag {
  font-family: var(--vp-font-family-mono);
  font-size: 10.5px;
  padding: 2px 6px;
  border-radius: 5px;
  background: var(--vp-c-bg-soft);
  color: var(--vp-c-text-3);
}

/* Message stage with optical scan beam + inline span highlights */
.ox-msg-view {
  position: relative;
  min-height: 98px;
  padding: 12px 14px;
  border-radius: 9px;
  background: var(--vp-c-bg-soft);
  border: 1px dashed var(--vp-c-divider);
  cursor: text;
  overflow: hidden;
  transition: border-color 160ms ease;
}

@media (hover: hover) and (pointer: fine) {
  .ox-msg-view:hover {
    border-color: var(--vp-c-brand-1);
  }
}

.ox-scan-beam {
  position: absolute;
  inset: 0;
  width: 42%;
  background: linear-gradient(
    90deg,
    transparent 0%,
    color-mix(in srgb, var(--vp-c-brand-1) 14%, transparent) 50%,
    transparent 100%
  );
  pointer-events: none;
  animation: ox-sweep 380ms var(--ox-ease-out) forwards;
}

@keyframes ox-sweep {
  from {
    transform: translateX(-100%);
    opacity: 0.9;
  }
  to {
    transform: translateX(260%);
    opacity: 0;
  }
}

.ox-msg-text {
  margin: 0;
  font-size: 14px;
  line-height: 1.7;
  color: var(--vp-c-text-1);
  white-space: pre-wrap;
  word-break: break-word;
}

.ox-html-preview {
  max-height: 112px;
  overflow: auto;
}

.ox-html-code {
  font-family: var(--vp-font-family-mono);
  font-size: 12px;
  line-height: 1.55;
  color: var(--vp-c-text-2);
  word-break: break-all;
  background: transparent;
  padding: 0;
}

.ox-hl {
  display: inline-block;
  padding: 0 5px;
  border-radius: 5px;
  font-family: var(--vp-font-family-mono);
  font-weight: 600;
}

.ox-hl-accept {
  background: var(--ox-ok-bg);
  color: var(--ox-ok-fg);
  box-shadow: inset 0 0 0 1px var(--ox-ok-border);
  animation: ox-hl-in 240ms var(--ox-ease-out) 70ms both;
}

.ox-hl-veto,
.ox-hl-reject {
  position: relative;
  background: var(--ox-muted-bg);
  color: var(--ox-muted-fg);
  font-weight: 500;
}

.ox-hl-veto::after,
.ox-hl-reject::after {
  content: "";
  position: absolute;
  left: 3px;
  right: 3px;
  top: 52%;
  height: 1.5px;
  background: currentColor;
  transform-origin: left center;
  animation: ox-strike 220ms var(--ox-ease-out) 80ms both;
}

@keyframes ox-hl-in {
  from {
    opacity: 0.35;
    transform: scale(0.95);
  }
  to {
    opacity: 1;
    transform: scale(1);
  }
}

@keyframes ox-strike {
  from { transform: scaleX(0); }
  to { transform: scaleX(1); }
}

.ox-textarea {
  width: 100%;
  min-height: 98px;
  border: 1px solid var(--vp-c-brand-1);
  border-radius: 9px;
  background: var(--vp-c-bg-soft);
  color: var(--vp-c-text-1);
  padding: 10px 12px;
  font-family: var(--vp-font-family-mono);
  font-size: 13px;
  line-height: 1.55;
  resize: vertical;
  outline: none;
}

.ox-pipeline-strip {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  font-size: 11.5px;
  color: var(--vp-c-text-2);
  padding-top: 2px;
}

.ox-pipe-step {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 7px;
  border-radius: 6px;
  background: var(--vp-c-bg-soft);
  font-variant-numeric: tabular-nums;
}

.ox-pipe-k {
  font-family: var(--vp-font-family-mono);
  font-size: 10px;
  font-weight: 700;
  color: var(--vp-c-brand-1);
}

.ox-pipe-sep {
  color: var(--vp-c-text-3);
  font-size: 11px;
}

.ox-controls {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  font-size: 12.5px;
  color: var(--vp-c-text-2);
}

.ox-toggle {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  cursor: pointer;
}

/* Result digit tiles */
.ox-result-body {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.ox-code-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.ox-code-tiles {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.ox-tile {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 30px;
  height: 38px;
  padding: 0 6px;
  border-radius: 8px;
  border: 1px solid var(--ox-ok-border);
  background: var(--ox-ok-bg);
  color: var(--vp-c-text-1);
  font-family: var(--vp-font-family-mono);
  font-size: 19px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.ox-tile-animate {
  animation: ox-tile-in 240ms var(--ox-ease-out) both;
}

@keyframes ox-tile-in {
  from {
    opacity: 0;
    transform: translateY(7px) scale(0.95);
  }
  to {
    opacity: 1;
    transform: translateY(0) scale(1);
  }
}

.ox-copy-btn {
  padding: 5px 11px;
  border-radius: 8px;
  border: 1px solid var(--vp-c-divider);
  background: var(--vp-c-bg-soft);
  color: var(--vp-c-text-2);
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition:
    transform 140ms var(--ox-ease-out),
    border-color 150ms ease,
    color 150ms ease;
}

.ox-copy-btn:active {
  transform: scale(0.96);
}

@media (hover: hover) and (pointer: fine) {
  .ox-copy-btn:hover {
    border-color: var(--vp-c-brand-1);
    color: var(--vp-c-text-1);
  }
}

.ox-meta-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
}

.ox-meta-animate {
  animation: ox-meta-in 220ms var(--ox-ease-out) 110ms both;
}

@keyframes ox-meta-in {
  from {
    opacity: 0;
    transform: translateY(5px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.ox-meta-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 9px;
  border-radius: 7px;
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--vp-c-divider);
  font-size: 12px;
}

.ox-meta-k {
  font-family: var(--vp-font-family-mono);
  font-size: 11px;
  color: var(--vp-c-text-3);
}

.ox-meta-v {
  font-family: var(--vp-font-family-mono);
  font-weight: 600;
  color: var(--vp-c-text-1);
}

/* Reject / uncertain surface */
.ox-reject-box {
  padding: 12px 14px;
  border-radius: 9px;
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--vp-c-divider);
}

.ox-reject-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--vp-c-text-1);
  margin-bottom: 4px;
}

.ox-reject-sub {
  font-size: 12.5px;
  line-height: 1.5;
  color: var(--vp-c-text-2);
}

/* Candidate Q10 logit meter */
.ox-cands {
  border-top: 1px solid var(--vp-c-divider);
  padding-top: 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.ox-cands-head {
  font-size: 11.5px;
  font-weight: 600;
  color: var(--vp-c-text-2);
}

.ox-cand-row {
  display: grid;
  grid-template-columns: 84px 1fr 56px;
  align-items: center;
  gap: 10px;
  font-family: var(--vp-font-family-mono);
  font-size: 12px;
}

.ox-cand-code {
  background: transparent;
  padding: 0;
  color: var(--vp-c-text-1);
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
}

.ox-cand-code.vetoed {
  color: var(--vp-c-text-3);
  text-decoration: line-through;
}

.ox-cand-bar-track {
  height: 7px;
  border-radius: 999px;
  background: var(--vp-c-bg-soft);
  overflow: hidden;
}

.ox-cand-bar-fill {
  height: 100%;
  width: 100%;
  border-radius: 999px;
  background: var(--ox-muted-fg);
  transform-origin: left center;
  transition: transform 280ms var(--ox-ease-out);
}

.ox-cand-bar-fill.accepted {
  background: var(--ox-ok-fg);
}

.ox-cand-bar-fill.vetoed {
  background: var(--ox-danger-fg);
  opacity: 0.6;
}

.ox-cand-score {
  text-align: right;
  font-size: 11.5px;
  font-variant-numeric: tabular-nums;
  color: var(--vp-c-text-2);
}

.ox-esc {
  border-top: 1px solid var(--vp-c-divider);
  padding-top: 10px;
}

.ox-pre {
  margin: 6px 0 0;
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--vp-c-divider);
  border-radius: 8px;
  padding: 10px;
  font-size: 12px;
  overflow-x: auto;
}

@media (prefers-reduced-motion: reduce) {
  .ox-scan-beam,
  .ox-progress-fill {
    display: none;
  }
  .ox-tile-animate,
  .ox-meta-animate,
  .ox-hl-accept {
    animation: ox-fade 150ms ease both;
    animation-delay: 0ms !important;
  }
  .ox-hl-veto::after,
  .ox-hl-reject::after {
    animation: none;
  }
  .ox-tab-pill,
  .ox-cand-bar-fill {
    transition-duration: 0ms;
  }
}
</style>
