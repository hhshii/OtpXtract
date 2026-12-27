<script lang="ts">
import { ref } from "vue";
import { version } from "../../../../runtimes/typescript/package.json";

const sourceZip = `https://github.com/hhshii/OtpXtract/archive/refs/tags/v${version}.zip`;
const sdks = {
  typescript: { name: "JavaScript / TypeScript", tools: "Node.js 18+ · Browser · npm" },
  swift: { name: "Swift", tools: "Swift 6+ · Xcode / SwiftPM" },
  python: { name: "Python", tools: "Python 3.9+ · pip" },
  kotlin: { name: "Kotlin", tools: "Kotlin · Gradle · JDK 17" },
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
    swift: "In Xcode, choose File → Add Package Dependencies. Search for OtpXtract by hhshii and add it to your app target.",
    python: "Unzip the source and run this command from its root in a virtual environment.",
    kotlin: "Copy runtimes/kotlin from the archive to your project root and name the folder otpxtract.",
  },
  zh: {
    download: "下载源码",
    swift: "在 Xcode 的「文件 → 添加包依赖」中搜索 OtpXtract，选择 hhshii 的包并添加到应用目标。",
    python: "解压源码，在虚拟环境中进入源码根目录，运行以下命令。",
    kotlin: "将压缩包里的 runtimes/kotlin 复制到项目根目录，文件夹命名为 otpxtract。",
  },
  "zh-tw": {
    download: "下載原始碼",
    swift: "在 Xcode 的「檔案 → 加入套件相依項目」搜尋 OtpXtract，選擇 hhshii 的套件並加入應用程式目標。",
    python: "解壓縮原始碼，在虛擬環境中進入原始碼根目錄，執行以下指令。",
    kotlin: "將壓縮檔中的 runtimes/kotlin 複製到專案根目錄，並將資料夾命名為 otpxtract。",
  },
  ja: {
    download: "ソースをダウンロード",
    swift: "Xcode の「File → Add Package Dependencies」で OtpXtract を検索し、hhshii のパッケージをアプリのターゲットに追加します。",
    python: "ソースを展開し、仮想環境でソースのルートから次のコマンドを実行します。",
    kotlin: "アーカイブの runtimes/kotlin をプロジェクト直下にコピーし、フォルダ名を otpxtract に変更します。",
  },
  ko: {
    download: "소스 다운로드",
    swift: "Xcode에서 File → Add Package Dependencies를 열고 OtpXtract를 검색한 뒤 hhshii의 패키지를 앱 대상에 추가하세요.",
    python: "압축을 풀고 가상 환경에서 소스 루트로 이동한 뒤 다음 명령을 실행하세요.",
    kotlin: "압축 파일의 runtimes/kotlin을 프로젝트 루트에 복사하고 폴더 이름을 otpxtract로 지정하세요.",
  },
  es: {
    download: "Descargar código fuente",
    swift: "En Xcode, abre File → Add Package Dependencies, busca OtpXtract de hhshii y añádelo al destino de tu aplicación.",
    python: "Descomprime el código y ejecuta el comando desde su directorio raíz en un entorno virtual.",
    kotlin: "Copia runtimes/kotlin del archivo a la raíz del proyecto y cambia el nombre de la carpeta a otpxtract.",
  },
  fr: {
    download: "Télécharger les sources",
    swift: "Dans Xcode, ouvrez File → Add Package Dependencies. Recherchez OtpXtract de hhshii et ajoutez-le à la cible de votre application.",
    python: "Décompressez les sources et lancez la commande depuis leur racine dans un environnement virtuel.",
    kotlin: "Copiez runtimes/kotlin depuis l’archive à la racine du projet et renommez le dossier otpxtract.",
  },
  "pt-br": {
    download: "Baixar código-fonte",
    swift: "No Xcode, abra File → Add Package Dependencies, procure OtpXtract de hhshii e adicione o pacote ao destino do app.",
    python: "Descompacte o código e execute o comando na pasta raiz dos arquivos extraídos em um ambiente virtual.",
    kotlin: "Copie runtimes/kotlin do arquivo para a raiz do projeto e renomeie a pasta para otpxtract.",
  },
});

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
        <span :class="{ javascript: key === 'typescript' }">{{ sdk.name }}</span>
        <span v-if="key === 'typescript'" class="short-name">JS / TS</span>
      </label>
    </div>
    <div v-for="(sdk, key) in sdks" :key="key" v-show="key === selected" class="sdk-body">
      <template v-if="!example">
        <div v-if="guide || key !== 'typescript'" class="sdk-tools">
          {{ sdk.tools }}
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
  padding: 0 8px;
  line-height: clamp(48px, 3.5vw, 54px);
  font-size: clamp(15px, 1.2vw, 18px);
  font-weight: 540;
  color: var(--vp-c-text-2);
}
.sdk-choices input:focus-visible ~ span {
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
.sdk-choices label:hover span, .sdk-choices input:checked ~ span { color: var(--vp-c-brand-1); }
.sdk-choices input:checked ~ span::after { transform: scaleX(1); }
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
  display: flex;
  flex-wrap: wrap;
  gap: 4px 16px;
  padding: 14px 8px 0;
  font-size: 14px;
  color: var(--vp-c-text-2);
  line-height: 1.5;
}
.sdk-body .setup-note { margin: 8px 8px 0; font-size: 15px; line-height: 1.6; }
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
  .sdk-choices .javascript { display: none; }
  .sdk-choices .short-name { display: block; }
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
