<script setup lang="ts">
import { computed } from "vue";
import { useData } from "vitepress";
import { useLocale } from "../useLocale";
import OtpPlayground from "./OtpPlayground.vue";

const { localeIndex } = useData();
const base = computed(() => localeIndex.value === "root" ? "" : `/${localeIndex.value}`);
const t = useLocale({
  root: {
    headline: "Extract OTPs",
    accent: "on device.",
    intro: "Get verification codes from SMS, notifications, and HTML email with one synchronous call. No network or dependencies.",
    start: "Get started",
    examples: "View examples",
    quick: "Quick start",
    choose: "Choose your SDK and run the example.",
    guide: "Read the guide",
  },
  zh: {
    headline: "一行代码",
    accent: "提取验证码",
    intro: "传入短信、通知或 HTML 邮件，同步返回可填入的验证码。全程在本地运行，零外部依赖。",
    start: "快速上手",
    examples: "查看示例",
    quick: "接入项目",
    choose: "选择你使用的 SDK，复制代码即可试用。",
    guide: "阅读接入指南",
  },
  "zh-tw": {
    headline: "一行程式碼",
    accent: "擷取驗證碼",
    intro: "傳入簡訊、通知或 HTML 郵件，即可同步取得驗證碼。直接在裝置上執行，無須連網或安裝額外套件。",
    start: "快速入門",
    examples: "查看範例",
    quick: "整合 SDK",
    choose: "選擇你使用的 SDK，複製並執行範例。",
    guide: "閱讀指南",
  },
  ja: {
    headline: "認証コードを",
    accent: "端末で抽出",
    intro: "SMS、通知、HTML メールから、1 回の同期呼び出しで認証コードを取得。通信も外部ライブラリも不要です。",
    start: "はじめに",
    examples: "使用例を見る",
    quick: "クイックスタート",
    choose: "SDK を選んでサンプルを実行できます。",
    guide: "ガイドを読む",
  },
  ko: {
    headline: "인증 코드 추출을",
    accent: "기기에서 바로",
    intro: "동기 함수 한 번으로 문자 메시지, 알림, HTML 이메일에서 인증 코드를 가져오세요. 인터넷 연결이나 외부 패키지가 필요 없습니다.",
    start: "시작하기",
    examples: "예제 보기",
    quick: "빠른 시작",
    choose: "SDK를 선택하고 예제를 실행하세요.",
    guide: "가이드 읽기",
  },
  es: {
    headline: "Extrae códigos",
    accent: "en local.",
    intro: "Obtén códigos de verificación de SMS, notificaciones y correos HTML con una llamada síncrona, sin conexión ni dependencias.",
    start: "Empezar",
    examples: "Ver ejemplos",
    quick: "Inicio rápido",
    choose: "Elige tu SDK y ejecuta el ejemplo.",
    guide: "Leer la guía",
  },
  fr: {
    headline: "Extrayez les OTP",
    accent: "en local.",
    intro: "Récupérez les codes de vérification des SMS, notifications et e-mails HTML en un appel synchrone, hors ligne et sans dépendances.",
    start: "Démarrer",
    examples: "Voir les exemples",
    quick: "Démarrage rapide",
    choose: "Choisissez votre SDK et lancez l’exemple.",
    guide: "Lire le guide",
  },
  "pt-br": {
    headline: "Extraia códigos",
    accent: "no dispositivo.",
    intro: "Obtenha códigos de verificação de SMS, notificações e e-mails HTML em uma chamada síncrona, sem rede ou dependências.",
    start: "Começar",
    examples: "Ver exemplos",
    quick: "Início rápido",
    choose: "Escolha seu SDK e execute o exemplo.",
    guide: "Ler o guia",
  },
});
</script>

<template>
  <main class="home-wrap">
    <section class="hero">
      <div class="intro">
        <h1>{{ t.headline }} <span>{{ t.accent }}</span></h1>
        <p>{{ t.intro }}</p>
        <div class="actions">
          <a class="primary" :href="`${base}/guide/getting-started`">
            {{ t.start }} <span class="vpi-arrow-right" aria-hidden="true" />
          </a>
          <a :href="`${base}/guide/examples`">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="m7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16" />
            </svg>
            {{ t.examples }}
          </a>
        </div>
      </div>
      <div class="demo">
        <div class="frame" aria-hidden="true"></div>
        <OtpPlayground />
      </div>
    </section>
    <section class="quick">
      <div>
        <h2>{{ t.quick }}</h2>
        <p>{{ t.choose }}</p>
        <a :href="`${base}/guide/getting-started#install`">
          {{ t.guide }} <span class="vpi-arrow-right" aria-hidden="true" />
        </a>
      </div>
      <slot />
    </section>
  </main>
</template>

<style scoped>
.home-wrap {
  margin: auto;
  width: var(--ox-home-width);
}
.hero, .quick {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.04fr);
  align-items: center;
  gap: 5.5%;
}
.intro { padding-top: 18px; }
.hero {
  padding: clamp(56px, 4.15vw, 66px) 4% clamp(56px, 4.15vw, 66px) 3.5%;
}
h1, h2 {
  font-weight: 810;
  letter-spacing: -0.035em;
  word-spacing: 0.035em;
  font-optical-sizing: none;
  text-wrap: balance;
}
h1 {
  font-size: clamp(52px, 6vw, 92px);
  line-height: 1.01;
}
h1 span {
  display: block;
  color: var(--vp-c-brand-1);
}
:lang(zh) h1, :lang(ja) h1, :lang(ko) h1 {
  font-size: clamp(42px, 5.3vw, 80px);
  letter-spacing: -0.04em;
  line-height: 1.16;
  word-break: keep-all;
}
:lang(fr) h1, :lang(es) h1, :lang(pt) h1 {
  font-size: clamp(40px, 4.95vw, 76px);
  line-height: 1.06;
}
:lang(ko) h1 { font-size: clamp(36px, 4.45vw, 68px); }
p {
  margin: 22px 0 0;
  font-size: clamp(18px, 1.55vw, 24px);
  line-height: 1.42;
  letter-spacing: -0.018em;
  color: var(--vp-c-text-2);
  max-width: 38ch;
  text-wrap: pretty;
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  margin-top: 32px;
}
.actions a, .quick a {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  font-size: clamp(16px, 1.3vw, 20px);
  font-weight: 560;
}
.actions a {
  color: var(--vp-c-text-1);
  border-radius: 10px;
  background: var(--vp-c-bg);
  box-shadow: 0 2px 3px rgb(20 39 85 / 6%);
  border: 1px solid var(--ox-line);
  min-height: clamp(48px, 3.8vw, 58px);
  padding: 0 clamp(16px, 1.8vw, 28px);
  transition: background-color 160ms, transform 160ms var(--ox-ease), border-color 160ms;
}
.actions a.primary {
  color: white;
  background: var(--vp-c-brand-3);
  border-color: transparent;
}
.actions svg, .vpi-arrow-right {
  width: 1.3em;
  height: 1.3em;
  transition: transform 180ms var(--ox-ease);
}
a:hover .vpi-arrow-right { transform: translateX(3px); }
.actions a:hover { border-color: var(--vp-c-brand-1); }
.actions a.primary:hover { background: var(--vp-c-brand-2); }
.actions a:active { transform: scale(0.98); }
.demo {
  position: relative;
  isolation: isolate;
  min-width: 0;
}
.demo::before {
  content: "";
  position: absolute;
  inset: -54px -9%;
  z-index: -2;
  background: radial-gradient(circle, var(--ox-dot) 1px, transparent 1.3px) center / 16px 16px;
  mask-image: radial-gradient(ellipse 70% 72% at center, #000 56%, transparent 100%);
}
.frame {
  position: absolute;
  inset: -15px;
  z-index: -1;
  --stroke: linear-gradient(var(--vp-c-brand-1) 0 0);
  background:
    var(--stroke) left top, var(--stroke) right top, var(--stroke) left bottom, var(--stroke) right bottom,
    var(--stroke) left top, var(--stroke) right top, var(--stroke) left bottom, var(--stroke) right bottom;
  background-size: 18px 3px, 18px 3px, 18px 3px, 18px 3px, 3px 18px, 3px 18px, 3px 18px, 3px 18px;
  background-repeat: no-repeat;
}
.quick {
  border-top: 1px solid var(--ox-line);
  grid-template-columns: minmax(0, 0.4fr) minmax(0, 1fr);
  align-items: start;
  gap: 3%;
  padding: clamp(36px, 3.4vw, 52px) 0 40px;
}
h2 {
  font-size: clamp(32px, 3.25vw, 50px);
  line-height: 1.18;
  letter-spacing: -0.04em;
}
.quick p { font-size: clamp(16px, 1.35vw, 21px); margin-top: 14px; }
.quick a { margin-top: 18px; color: var(--vp-c-brand-1); }

@media (max-width: 1080px) {
  .hero { padding-inline: 0 1.5%; }
  .actions { gap: 10px; }
  .actions a { gap: 8px; padding: 0 14px; font-size: 15px; }
  .demo::before { inset-inline: -6%; }
}
@media (max-width: 900px) {
  .hero, .quick { grid-template-columns: minmax(0, 1fr); }
  .hero { gap: 48px; padding: 44px 0 54px; }
  .home-wrap { max-width: 640px; }
  .intro { padding-top: 0; text-align: center; }
  .intro h1 { font-size: clamp(42px, 12.6vw, 78px); }
  .intro h1:lang(fr), .intro h1:lang(pt), .intro h1:lang(es), .intro h1:lang(ko) { font-size: clamp(34px, 10vw, 64px); }
  .intro p { margin: 18px auto 0; font-size: 17px; }
  .actions { margin-top: 24px; justify-content: center; }
  .demo::before { inset: -32px -16px; }
  .frame { inset: -10px; }
  .quick { gap: 20px; padding-block: 28px; }
  .quick p { margin-top: 8px; }
  .quick a { margin-top: 12px; }
}
@media (max-width: 480px) {
  .hero { padding-top: 28px; gap: 38px; padding-bottom: 40px; }
  .intro p { font-size: 16px; }
  .actions { gap: 8px; }
  .actions a { min-height: 44px; gap: 6px; padding-inline: 12px; font-size: 14px; }
  .actions svg, .vpi-arrow-right { width: 1.2em; height: 1.2em; }
}
@media (max-width: 365px) {
  .actions a { padding-inline: 9px; font-size: 13px; }
  .actions svg { display: none; }
}
</style>
