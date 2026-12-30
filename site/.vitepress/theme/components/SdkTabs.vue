<script lang="ts">
import { ref } from "vue";
import { version } from "../../../../runtimes/typescript/package.json";

const sourceZip = `https://github.com/hhshii/OtpXtract/archive/refs/tags/v${version}.zip`;
const sdks = {
  typescript: { name: "JavaScript / TypeScript", short: "JS / TS", tools: "Node.js 18+ · Browser · npm" },
  swift: { name: "Swift", short: "Swift", tools: "Swift 6+ · Xcode / SwiftPM · Zero-Foundation" },
  python: { name: "Python", short: "Python", tools: "Python 3.9+ · stdlib only · pip" },
  kotlin: { name: "Kotlin", short: "Kotlin", tools: "Kotlin · Gradle · JDK 17+ / Android" },
};
type Sdk = keyof typeof sdks;
const selected = ref<Sdk>("typescript");
</script>

<script setup lang="ts">
import { onMounted, useId, watch } from "vue";
import { useData } from "vitepress";
import { useLocale } from "../useLocale";

const props = defineProps<{ guide?: boolean; example?: boolean }>();
const name = useId();
const { hash } = useData();
const setup = useLocale({
  root: {
    download: "Download source",
    swift: "In Xcode: File → Add Package Dependencies → search OtpXtract (hhshii) and add to your target.",
    python: "Unzip the source archive and run pip install from its root directory.",
    kotlin: "Copy runtimes/kotlin from the archive into your project root as otpxtract/.",
  },
  zh: {
    download: "下载源码",
    swift: "在 Xcode 选择「File → Add Package Dependencies」，搜索 hhshii/OtpXtract 并添加到目标。",
    python: "解压源码包，在源码根目录运行下方 pip install 命令。",
    kotlin: "将源码包中的 runtimes/kotlin 复制到项目根目录，命名为 otpxtract/。",
  },
  "zh-tw": {
    download: "下載原始碼",
    swift: "在 Xcode 開啟「File → Add Package Dependencies」，搜尋 hhshii/OtpXtract 並加入目標。",
    python: "解壓縮原始碼，於根目錄執行下方 pip install 指令。",
    kotlin: "將壓縮檔內的 runtimes/kotlin 複製到專案根目錄並命名為 otpxtract/。",
  },
  ja: {
    download: "ソースをダウンロード",
    swift: "Xcode で「File → Add Package Dependencies」を開き、hhshii/OtpXtract をターゲットに追加します。",
    python: "ソースを展開し、ルートディレクトリで次の pip install を実行します。",
    kotlin: "アーカイブの runtimes/kotlin をプロジェクト直下に otpxtract/ としてコピーします。",
  },
  ko: {
    download: "소스 다운로드",
    swift: "Xcode에서 File → Add Package Dependencies를 열고 hhshii/OtpXtract를 타깃에 추가하세요.",
    python: "소스 압축을 풀고 루트 디렉터리에서 아래 pip install 명령을 실행하세요.",
    kotlin: "아카이브의 runtimes/kotlin을 프로젝트 루트에 otpxtract/로 복사하세요.",
  },
  es: {
    download: "Descargar código",
    swift: "En Xcode: File → Add Package Dependencies → busca hhshii/OtpXtract y añádelo a tu target.",
    python: "Descomprime el archivo y ejecuta pip install desde su carpeta raíz.",
    kotlin: "Copia runtimes/kotlin del archivo a la raíz del proyecto como otpxtract/.",
  },
  fr: {
    download: "Télécharger les sources",
    swift: "Dans Xcode : File → Add Package Dependencies → cherchez hhshii/OtpXtract et ajoutez-le à votre cible.",
    python: "Décompressez l’archive et exécutez pip install depuis la racine.",
    kotlin: "Copiez runtimes/kotlin depuis l’archive à la racine du projet sous otpxtract/.",
  },
  "pt-br": {
    download: "Baixar código",
    swift: "No Xcode: File → Add Package Dependencies → busque hhshii/OtpXtract e adicione ao target.",
    python: "Descompacte o arquivo e execute pip install na pasta raiz.",
    kotlin: "Copie runtimes/kotlin do arquivo para a raiz do projeto como otpxtract/.",
  },
});

function followHash() {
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
        <span class="full-name">{{ sdk.name }}</span>
        <span class="short-name">{{ sdk.short }}</span>
      </label>
    </div>
    <div v-for="(sdk, key) in sdks" :key="key" v-show="key === selected" class="sdk-body">
      <template v-if="!example">
        <div v-if="guide || key !== 'typescript'" class="sdk-tools">
          <span>{{ sdk.tools }}</span>
          <a v-if="key !== 'typescript' && (guide || key !== 'swift')" :href="sourceZip">{{ setup.download }}</a>
        </div>
        <p v-if="key !== 'typescript'" class="setup-note">{{ setup[key] }}</p>
      </template>
      <slot :name="key" />
      <slot v-if="guide" :name="`${key}Guide`" />
    </div>
  </div>
</template>

<style>
.sdk-tabs {
  border: 1px solid var(--ox-border);
  border-radius: 10px;
  min-width: 0;
  overflow: hidden;
  background: var(--vp-c-bg-soft);
  --vp-code-font-size: 13.5px;
  --vp-code-line-height: 1.6;
}
.sdk-choices {
  display: flex;
  gap: 4px;
  padding: 0 12px;
  background: var(--vp-c-bg);
  border-bottom: 1px solid var(--ox-border);
}
.sdk-choices label {
  position: relative;
  cursor: pointer;
  scroll-margin-top: calc(var(--vp-nav-height) + 24px);
}
.sdk-choices .short-name { display: none; }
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
  padding: 0 12px;
  line-height: 42px;
  font-size: 13.5px;
  font-weight: 500;
  color: var(--vp-c-text-2);
  white-space: nowrap;
}
.sdk-choices input:focus-visible ~ span {
  outline: 2px solid var(--vp-c-brand-1);
  outline-offset: -3px;
}
.sdk-choices span::after {
  content: "";
  position: absolute;
  inset: auto 8px -1px;
  height: 2px;
  border-radius: 2px 2px 0 0;
  background: var(--vp-c-brand-1);
  transform: scaleX(0);
  transition: transform 150ms var(--ox-ease);
}
.sdk-choices label:hover span,
.sdk-choices input:checked ~ span {
  color: var(--vp-c-brand-1);
}
.sdk-choices input:checked ~ span { font-weight: 600; }
.sdk-choices input:checked ~ span::after { transform: scaleX(1); }

.sdk-body {
  padding: 0 16px;
  animation: ox-enter 160ms var(--ox-ease);
}
.sdk-tabs.vp-doc .sdk-body div[class*="language-"] {
  border-radius: 0;
  border: 0;
  background: transparent;
  margin: 0;
}
.sdk-tabs .sdk-body div[class*="language-"] + div[class*="language-"] {
  border-top: 1px solid var(--ox-border);
}
.sdk-body [class*="language-"] .lang { display: none; }
.sdk-tabs .sdk-body [class*="language-"] pre {
  margin-right: 40px;
  padding: 14px 0;
}
.sdk-tabs .sdk-body [class*="language-"] code {
  padding-inline: 4px;
  min-width: 0;
  width: auto;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.sdk-tabs.vp-doc .sdk-body [class*="language-"] > button.copy {
  top: 8px;
  right: 0;
  border-radius: 6px;
}
.sdk-body .language-sh code .line::before {
  content: "$ ";
  color: var(--vp-c-text-3);
}
.sdk-tools {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 4px 16px;
  padding: 12px 4px 0;
  font-size: 12.5px;
  color: var(--vp-c-text-2);
}
.sdk-body .setup-note {
  margin: 6px 4px 0;
  font-size: 13.5px;
  line-height: 1.55;
  color: var(--vp-c-text-2);
}
.sdk-tabs.in-guide {
  background: var(--vp-c-bg);
}
.in-guide .sdk-body {
  padding: 0 14px 14px;
}
.sdk-tabs.in-guide .sdk-body div[class*="language-"] {
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--ox-border);
  border-radius: 8px;
  margin-top: 10px;
}
.in-guide .sdk-body [class*="language-"] pre { padding: 12px; }
.in-guide .sdk-body [class*="language-"] > button.copy { top: 6px; right: 6px; }
.in-guide .sdk-body p { margin: 10px 4px 0; font-size: 14px; line-height: 1.6; }

@media (max-width: 600px) {
  .sdk-choices .full-name { display: none; }
  .sdk-choices .short-name { display: block; }
  .sdk-choices { justify-content: space-between; padding-inline: 6px; }
  .sdk-choices span { padding-inline: 8px; font-size: 13px; }
  .sdk-tabs .sdk-body { padding-inline: 10px; }
}
</style>
