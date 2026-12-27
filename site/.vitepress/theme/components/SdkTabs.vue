<script lang="ts">
import { ref } from "vue";

const sdks = {
  typescript: { name: "TypeScript", tools: "Node.js 18+ · ESM / CommonJS" },
  swift: { name: "Swift", tools: "Swift 6+ · Package.swift → dependencies" },
  python: { name: "Python", tools: "Python 3.9+ · pip · Git" },
  kotlin: { name: "Kotlin", tools: "Kotlin 2+ · JDK 17+ · Git" },
};
type Sdk = keyof typeof sdks;
const selected = ref<Sdk>("typescript");
</script>

<script setup lang="ts">
import { onMounted, useId, watch } from "vue";
import { useData } from "vitepress";

const props = defineProps<{ guide?: boolean; example?: boolean }>();
const name = useId();
const { hash } = useData();

function followHash() {
  // Previous guides linked to headings such as #typescript-javascript.
  const fragment = hash.value.slice(1);
  const sdk = fragment.split("-")[0] as Sdk;
  if (!Object.hasOwn(sdks, sdk)) return;
  selected.value = sdk;
  if (fragment !== sdk) document.getElementById(sdk)?.scrollIntoView();
}

if (props.guide) {
  onMounted(followHash);
  watch(hash, followHash, { flush: "post" });
}
</script>

<template>
  <div class="sdk-tabs vp-doc" :class="{ 'in-guide': guide }">
    <div class="sdk-choices" role="group" aria-label="SDK">
      <label v-for="(sdk, key) in sdks" :id="guide ? key : undefined" :key="key">
        <input v-model="selected" type="radio" :name="name" :value="key" />
        <span>{{ sdk.name }}</span>
      </label>
    </div>
    <div v-for="(sdk, key) in sdks" :key="key" v-show="key === selected" class="sdk-body">
      <div v-if="!example && (guide || key === 'swift' || key === 'kotlin')" class="sdk-tools">{{ sdk.tools }}</div>
      <slot :name="key" />
      <slot v-if="guide" :name="`${key}Guide`" />
    </div>
  </div>
</template>

<style>
.sdk-tabs {
  border: 1px solid var(--ox-line);
  border-radius: 12px;
  min-width: 0;
  overflow: hidden;
  background: var(--vp-c-bg-soft);
  --vp-code-font-size: clamp(15px, 1.18vw, 18px);
  --vp-code-line-height: 1.5;
}
.sdk-choices {
  display: flex;
  gap: clamp(8px, 1.9vw, 28px);
  padding-inline: 22px;
  border-bottom: 1px solid var(--ox-line);
}
.sdk-choices label { position: relative; cursor: pointer; scroll-margin-top: calc(var(--vp-nav-height) + 56px); }
.sdk-choices input {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  opacity: 0;
  cursor: pointer;
}
.sdk-choices span {
  display: block;
  padding: 0 8px;
  line-height: clamp(48px, 3.5vw, 54px);
  font-size: clamp(15px, 1.2vw, 18px);
  font-weight: 540;
  color: var(--vp-c-text-2);
}
.sdk-choices input:focus-visible + span {
  outline: 2px solid var(--vp-c-brand-1);
  outline-offset: -3px;
}
.sdk-choices span::after {
  content: "";
  position: absolute;
  inset: auto 0 -1px;
  height: 3px;
  border-radius: 4px 4px 0 0;
  background: var(--vp-c-brand-1);
  transform: scaleX(0);
  transition: transform 170ms var(--ox-ease);
}
.sdk-choices label:hover span, .sdk-choices input:checked + span { color: var(--vp-c-brand-1); }
.sdk-choices input:checked + span::after { transform: scaleX(1); }
.sdk-body {
  padding-inline: 22px;
  animation: ox-enter 180ms var(--ox-ease);
}
.sdk-tabs.vp-doc .sdk-body div[class*="language-"] {
  border-radius: 0;
  background: transparent;
  margin: 0;
}
.sdk-tabs .sdk-body div[class*="language-"] + div[class*="language-"] {
  border-top: 1px solid var(--vp-c-divider);
}
.sdk-body [class*="language-"] .lang { display: none; }
.sdk-tabs .sdk-body [class*="language-"] pre { margin-right: 42px; padding: 16px 0; }
.sdk-tabs .sdk-body [class*="language-"] code {
  padding-inline: 8px;
  min-width: 0;
  width: auto;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.sdk-tabs.vp-doc .sdk-body [class*="language-"] > button.copy {
  top: 9px;
  right: 0;
  border-radius: 7px;
}
.home-wrap .sdk-tabs .sdk-body [class*="language-"] > button.copy:not(:hover, .copied) {
  background-color: transparent;
  border-color: transparent;
}
.sdk-body .language-sh code .line::before { content: "$ "; color: var(--vp-c-text-2); }
.sdk-tools {
  padding: 14px 8px 0;
  font-size: 14px;
  color: var(--vp-c-text-2);
  line-height: 1.5;
}
.sdk-tabs.in-guide { --vp-code-font-size: 15px; background: var(--vp-c-bg); }
.in-guide .sdk-body { padding: 0 12px 12px; }
.sdk-tabs.in-guide .sdk-body div[class*="language-"] {
  background: var(--vp-c-bg-soft);
  border-radius: 8px;
  border: none;
  margin-top: 10px;
}
.in-guide .sdk-body [class*="language-"] pre { padding: 12px 8px; }
.sdk-tabs.in-guide .sdk-body [class*="language-"] > button.copy { top: 4px; right: 4px; }
.in-guide .sdk-body p { margin: 12px 8px 0; font-size: 15px; line-height: 1.65; }
.VPDoc .sdk-tabs { --vp-code-font-size: 15px; }
.VPDoc .sdk-tabs .sdk-choices span { line-height: 44px; font-size: 15px; }
@media (max-width: 640px) {
  .sdk-tabs.vp-doc { --vp-code-font-size: 13px; }
  .sdk-choices { justify-content: space-between; gap: 0; padding-inline: 8px; }
  .sdk-choices span, .VPDoc .sdk-tabs .sdk-choices span { font-size: 13px; padding-inline: 4px; line-height: 44px; }
  .sdk-tabs .sdk-body { padding-inline: 6px; }
  .sdk-tabs .sdk-body [class*="language-"] pre { padding-inline: 0; margin-right: 34px; }
  .sdk-tabs.vp-doc .sdk-body [class*="language-"] > button.copy { width: 34px; height: 34px; right: 0; }
  .sdk-tabs.vp-doc .sdk-body [class*="language-"] > button.copied::before { height: 34px; }
  .sdk-tools { font-size: 12px; }
}
</style>
