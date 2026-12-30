<script setup lang="ts">
import { computed } from "vue";
import { useData } from "vitepress";
import report from "@benchmark-report";
import { version } from "../../../../runtimes/typescript/package.json";
import { useLocale } from "../useLocale";
import OtpPlayground from "./OtpPlayground.vue";
import BenchmarkView from "./BenchmarkView.vue";

const { localeIndex, lang } = useData();
const base = computed(() => (localeIndex.value === "root" ? "" : `/${localeIndex.value}`));

const num = computed(() => new Intl.NumberFormat(lang.value, { maximumFractionDigits: 2 }));
const swiftP50 = computed(() => `${num.value.format(report.runtimes_perf.swift.core_257.extractCode_us.p50)} µs`);
const tsP50 = computed(() => `${num.value.format(report.runtimes_perf.typescript.core_257.extractCode_us.p50)} µs`);
const modelGzip = computed(() => `${num.value.format(Math.round(report.model.gzip_bytes / 102.4) / 10)} KiB`);

const t = useLocale({
  root: {
    badge: `v${version} · Offline · Zero dependencies`,
    tagline: "Offline OTP extraction for SMS, notifications, and HTML email.",
    intro: "One synchronous call. Zero false accepts on 5,159 negative messages. Bit-exact across TypeScript, Swift, Python, and Kotlin.",
    start: "Get Started",
    api: "API",
    benchmarks: "Benchmarks",
    mNeg: "False accepts (5,159 negatives)",
    mLat: (ts: string) => `Swift p50 · ${ts} JS`,
    mModel: "Gzipped model · 0 deps",
    mSdkVal: "4 SDKs",
    mSdk: "TS · Swift · Python · Kotlin",
    features: [
      {
        title: "Zero Dependencies, Local Execution",
        body: "Runs synchronously in memory with a bundled 21.7 KiB binary model. No network calls, no regex engine, no OS Unicode drift.",
      },
      {
        title: "Zero-False-Accept Guardrails",
        body: "Rejects order numbers, card endings, dates, prices, door codes, and conflicting multi-code messages before scoring.",
      },
      {
        title: "Plain Text, WebOTP & Raw HTML",
        body: "Streams raw HTML emails directly while skipping scripts, styles, and hidden tags, and parses @domain #code WebOTP lines.",
      },
      {
        title: "68 Scripts & Alphanumeric Codes",
        body: "Normalizes 4–8 digit codes across 68 Unicode decimal scripts (preserving leading zeros) plus 5–8 char ASCII alphanumeric codes.",
      },
      {
        title: "Bit-Exact Across 4 Languages",
        body: "TypeScript/JS, Swift (Zero-Foundation), Python, and Kotlin share one model and fixed-point thresholds for identical output.",
      },
      {
        title: "3-State Triage & Safe Masking",
        body: "analyze() returns accept, uncertain, or reject, with maskedText (⟦C1⟧) so real verification codes never leave the device.",
      },
    ],
    quickTitle: "Install in seconds",
    quickSub: "Same model and options across all four runtimes.",
    guideLink: "Read the guide",
    benchTitle: "Tested against 6,083 messages",
    benchSub: "Head-to-head recall and false-accept counts on holdout SMS and HTML email suites.",
    benchLink: "Full benchmark report",
  },
  zh: {
    badge: `v${version} · 本地运行 · 零外部依赖`,
    tagline: "本地、零依赖的验证码提取引擎",
    intro: "一次同步调用，从短信、通知和 HTML 邮件中提取验证码。5,159 条负样本零误报，TypeScript / Swift / Python / Kotlin 四端结果一致。",
    start: "快速上手",
    api: "API 文档",
    benchmarks: "基准测试",
    mNeg: "误报数（5,159 条负样本）",
    mLat: (ts: string) => `Swift p50 · JS ${ts}`,
    mModel: "模型 Gzip 体积 · 零依赖",
    mSdkVal: "4 SDK",
    mSdk: "TS · Swift · Python · Kotlin",
    features: [
      {
        title: "纯本地运行，零依赖",
        body: "内置 21.7 KiB 二进制模型，内存同步执行。不发网络请求，不依赖正则或系统 Unicode 版本。",
      },
      {
        title: "零误报过滤规则",
        body: "打分前直接排除订单号、卡号尾号、金额、日期、门禁码，以及含多个冲突候选的消息。",
      },
      {
        title: "纯文本、WebOTP 与 HTML 邮件",
        body: "流式解析原始 HTML 邮件，自动跳过 script、style 和隐藏节点，同时支持 @domain #code 绑定解析。",
      },
      {
        title: "多语种数字与字母混合码",
        body: "支持 68 个 Unicode 数字区段（保留前导零）的 4–8 位数字码，以及 5–8 位 ASCII 字母数字混合码。",
      },
      {
        title: "四端结果逐比特一致",
        body: "TypeScript/JS、Swift（Zero-Foundation）、Python 和 Kotlin 共用同一模型和定点整数阈值。",
      },
      {
        title: "三态判定与本地脱敏",
        body: "analyze() 返回 accept / uncertain / reject；不确定时可生成 ⟦C1⟧ 脱敏文本，验证码明文不出设备。",
      },
    ],
    quickTitle: "几行代码即可接入",
    quickSub: "四个 SDK 内置同一份模型，相同参数下输出完全一致。",
    guideLink: "查看完整接入指南",
    benchTitle: "6,083 条样本实测对比",
    benchSub: "与 parse-otp-message 及正则方案在多类真实测试集上的误报数与召回率对比。",
    benchLink: "查看完整基准测试",
  },
  "zh-tw": {
    badge: `v${version} · 離線執行 · 零相依套件`,
    tagline: "離線、零相依的驗證碼擷取引擎",
    intro: "一次同步呼叫，從簡訊、通知與 HTML 郵件擷取驗證碼。5,159 則負樣本零誤報，TypeScript / Swift / Python / Kotlin 四端結果一致。",
    start: "快速入門",
    api: "API 參考",
    benchmarks: "效能測試",
    mNeg: "誤報數（5,159 則負樣本）",
    mLat: (ts: string) => `Swift p50 · JS ${ts}`,
    mModel: "模型 Gzip 大小 · 零相依",
    mSdkVal: "4 SDK",
    mSdk: "TS · Swift · Python · Kotlin",
    features: [
      {
        title: "純本機執行，零外部相依",
        body: "內建 21.7 KiB 二進位模型，記憶體同步完成。不連網，不依賴正規表示式或系統 Unicode 版本。",
      },
      {
        title: "零誤報過濾機制",
        body: "評分前先排除訂單編號、卡號末碼、金額、日期、門禁碼，以及含多組衝突候選的訊息。",
      },
      {
        title: "純文字、WebOTP 與 HTML 郵件",
        body: "串流解析原始 HTML 郵件，自動略過 script、style 與隱藏區塊，並支援 @domain #code 綁定。",
      },
      {
        title: "多語系數字與英數混合碼",
        body: "支援 68 個 Unicode 數字區段（保留前導零）的 4–8 位數字碼，以及 5–8 位 ASCII 英數混合碼。",
      },
      {
        title: "四種語言結果完全一致",
        body: "TypeScript/JS、Swift（Zero-Foundation）、Python 與 Kotlin 共用同一份模型與定點門檻。",
      },
      {
        title: "三態判定與本機遮罩",
        body: "analyze() 回傳 accept / uncertain / reject，並提供 ⟦C1⟧ 遮罩文字，不外洩原始驗證碼。",
      },
    ],
    quickTitle: "幾行程式碼即可整合",
    quickSub: "四個 SDK 共用相同模型與選項，輸出完全一致。",
    guideLink: "閱讀完整指南",
    benchTitle: "6,083 則樣本實測對比",
    benchSub: "與 parse-otp-message 及正規表示式在多組測試集上的誤報與召回率比較。",
    benchLink: "查看完整效能報告",
  },
  ja: {
    badge: `v${version} · オフライン · 依存ゼロ`,
    tagline: "SMS・通知・HTML メール向けのオフライン OTP 抽出エンジン",
    intro: "1 回の同期呼び出しで認証コードを抽出。5,159 件の負例で誤検出ゼロ。TypeScript / Swift / Python / Kotlin で同一出力。",
    start: "はじめに",
    api: "API",
    benchmarks: "ベンチマーク",
    mNeg: "誤検出数（5,159 負例）",
    mLat: (ts: string) => `Swift p50 · JS ${ts}`,
    mModel: "モデル gzip · 依存ゼロ",
    mSdkVal: "4 SDK",
    mSdk: "TS · Swift · Python · Kotlin",
    features: [
      {
        title: "依存ゼロ・完全オフライン",
        body: "21.7 KiB のバイナリモデルを内蔵しメモリ上で同期実行。通信・正規表現・OS の Unicode 差に依存しません。",
      },
      {
        title: "誤検出を防ぐ事前ルール",
        body: "注文番号、カード下 4 桁、金額、日付、入館コード、競合する複数コードをスコア計算前に除外します。",
      },
      {
        title: "テキスト・WebOTP・HTML メール",
        body: "HTML を直接ストリーム解析し、script・style・非表示要素を除外。@domain #code 形式にも対応します。",
      },
      {
        title: "68 文字体系と英数字コード",
        body: "68 種の Unicode 十進数字（先頭ゼロ保持）の 4〜8 桁と、5〜8 文字の ASCII 英数字コードを抽出します。",
      },
      {
        title: "4 言語でビット完全一致",
        body: "TypeScript/JS、Swift (Zero-Foundation)、Python、Kotlin が同一モデルと整数しきい値を共有します。",
      },
      {
        title: "3 値判定と安全なマスキング",
        body: "analyze() が accept / uncertain / reject を返し、⟦C1⟧ マスク本文で生コードを端末外に出さずに確認できます。",
      },
    ],
    quickTitle: "すぐに使い始める",
    quickSub: "4 つのランタイムで同じモデルとオプションを使用します。",
    guideLink: "ガイドを読む",
    benchTitle: "6,083 件のメッセージで検証",
    benchSub: "parse-otp-message や正規表現との誤検出数・再現率の比較。",
    benchLink: "ベンチマーク詳細を見る",
  },
  ko: {
    badge: `v${version} · 오프라인 · 의존성 없음`,
    tagline: "SMS, 알림, HTML 이메일용 오프라인 OTP 추출 엔진",
    intro: "동기 함수 한 번으로 인증 코드를 추출합니다. 5,159개 음례 오탐 0건. TypeScript, Swift, Python, Kotlin에서 동일한 결과를 보장합니다.",
    start: "시작하기",
    api: "API",
    benchmarks: "벤치마크",
    mNeg: "오탐 수 (5,159개 음례)",
    mLat: (ts: string) => `Swift p50 · JS ${ts}`,
    mModel: "모델 gzip · 의존성 0",
    mSdkVal: "4 SDK",
    mSdk: "TS · Swift · Python · Kotlin",
    features: [
      {
        title: "의존성 없이 로컬 실행",
        body: "21.7 KiB 내장 모델로 메모리에서 동기 실행됩니다. 네트워크 요청, 정규식, OS 유니코드 버전 차이가 없습니다.",
      },
      {
        title: "오탐 방지 필터링",
        body: "주문 번호, 카드 끝자리, 금액, 날짜, 출입 코드, 충돌하는 복수 코드를 점수화 전에 제외합니다.",
      },
      {
        title: "텍스트, WebOTP, HTML 이메일",
        body: "원본 HTML을 스트리밍 파싱해 script·style·숨김 요소를 건너뛰며 @domain #code 바인딩을 지원합니다.",
      },
      {
        title: "68개 숫자 체계와 영숫자 코드",
        body: "68개 유니코드 숫자 체계의 4–8자리 코드(앞자리 0 유지)와 5–8자 ASCII 영숫자 코드를 추출합니다.",
      },
      {
        title: "4개 언어 비트 단위 동일 출력",
        body: "TypeScript/JS, Swift(Zero-Foundation), Python, Kotlin이 하나의 모델과 고정소수점 임계값을 공유합니다.",
      },
      {
        title: "3상태 판정 및 안전한 마스킹",
        body: "analyze()가 accept / uncertain / reject를 반환하며 ⟦C1⟧ 마스킹 텍스트로 원본 코드를 기기 밖으로 보내지 않습니다.",
      },
    ],
    quickTitle: "몇 줄로 바로 적용",
    quickSub: "네 런타임 모두 같은 모델과 옵션을 사용합니다.",
    guideLink: "가이드 읽기",
    benchTitle: "6,083개 메시지 실측 비교",
    benchSub: "parse-otp-message 및 정규식 대비 오탐 수와 재현율 비교.",
    benchLink: "전체 벤치마크 보기",
  },
  es: {
    badge: `v${version} · Sin conexión · Cero dependencias`,
    tagline: "Extracción local de OTP para SMS, notificaciones y correo HTML.",
    intro: "Una llamada síncrona. 0 falsas aceptaciones en 5.159 mensajes negativos. Salida idéntica en TypeScript, Swift, Python y Kotlin.",
    start: "Empezar",
    api: "API",
    benchmarks: "Rendimiento",
    mNeg: "Falsas acept. (5.159 neg.)",
    mLat: (ts: string) => `Swift p50 · JS ${ts}`,
    mModel: "Modelo gzip · 0 deps",
    mSdkVal: "4 SDKs",
    mSdk: "TS · Swift · Python · Kotlin",
    features: [
      {
        title: "Cero dependencias, 100% local",
        body: "Se ejecuta de forma síncrona en memoria con un modelo binario de 21,7 KiB. Sin red, sin regex y sin diferencias de Unicode del SO.",
      },
      {
        title: "Protección contra falsos positivos",
        body: "Descarta números de pedido, terminaciones de tarjeta, fechas, importes, códigos de puerta y mensajes con códigos en conflicto.",
      },
      {
        title: "Texto, WebOTP y HTML sin procesar",
        body: "Analiza correos HTML en streaming omitiendo scripts, estilos y nodos ocultos, además de líneas WebOTP @domain #code.",
      },
      {
        title: "68 sistemas numéricos y alfanuméricos",
        body: "Normaliza códigos de 4–8 dígitos en 68 scripts Unicode (conservando ceros iniciales) y códigos alfanuméricos ASCII de 5–8 caracteres.",
      },
      {
        title: "Idéntico en 4 lenguajes",
        body: "TypeScript/JS, Swift (Zero-Foundation), Python y Kotlin comparten el mismo modelo y umbrales enteros.",
      },
      {
        title: "Triaje en 3 estados y enmascarado",
        body: "analyze() devuelve accept, uncertain o reject, con maskedText (⟦C1⟧) para revisar sin exponer códigos reales.",
      },
    ],
    quickTitle: "Instala en segundos",
    quickSub: "El mismo modelo y opciones en los cuatro entornos.",
    guideLink: "Leer la guía",
    benchTitle: "Evaluado con 6.083 mensajes",
    benchSub: "Comparativa de falsas aceptaciones y exhaustividad frente a parse-otp-message y regex.",
    benchLink: "Ver informe completo",
  },
  fr: {
    badge: `v${version} · Hors ligne · Zéro dépendance`,
    tagline: "Extraction locale d’OTP pour SMS, notifications et e-mails HTML.",
    intro: "Un appel synchrone. 0 fausse acceptation sur 5 159 messages négatifs. Résultat identique en TypeScript, Swift, Python et Kotlin.",
    start: "Démarrer",
    api: "API",
    benchmarks: "Performances",
    mNeg: "Fausses accept. (5 159 nég.)",
    mLat: (ts: string) => `Swift p50 · JS ${ts}`,
    mModel: "Modèle gzip · 0 dép.",
    mSdkVal: "4 SDK",
    mSdk: "TS · Swift · Python · Kotlin",
    features: [
      {
        title: "Zéro dépendance, exécution locale",
        body: "Fonctionne en mémoire de façon synchrone avec un modèle binaire de 21,7 KiB. Sans réseau, sans regex, sans dérive Unicode.",
      },
      {
        title: "Filtrage zéro fausse acceptation",
        body: "Écarte numéros de commande, fins de carte, dates, montants, codes d’accès et messages contenant plusieurs codes concurrents.",
      },
      {
        title: "Texte brut, WebOTP et HTML",
        body: "Parse les e-mails HTML en flux en ignorant scripts, styles et éléments masqués, et lit les lignes WebOTP @domain #code.",
      },
      {
        title: "68 écritures et codes alphanumériques",
        body: "Normalise les codes de 4–8 chiffres dans 68 écritures Unicode (zéros initiaux conservés) et les codes alphanumériques ASCII de 5–8 caractères.",
      },
      {
        title: "Identique sur 4 langages",
        body: "TypeScript/JS, Swift (Zero-Foundation), Python et Kotlin partagent le même modèle et les mêmes seuils entiers.",
      },
      {
        title: "Décision à 3 états et masquage",
        body: "analyze() renvoie accept, uncertain ou reject, avec maskedText (⟦C1⟧) pour ne jamais exposer le code réel.",
      },
    ],
    quickTitle: "Intégration rapide",
    quickSub: "Même modèle et mêmes options sur les quatre runtimes.",
    guideLink: "Lire le guide",
    benchTitle: "Évalué sur 6 083 messages",
    benchSub: "Comparaison directe des fausses acceptations et du rappel face à parse-otp-message et aux regex.",
    benchLink: "Voir tous les benchmarks",
  },
  "pt-br": {
    badge: `v${version} · Offline · Zero dependências`,
    tagline: "Extração local de OTP para SMS, notificações e e-mails HTML.",
    intro: "Uma chamada síncrona. 0 falsas aceitações em 5.159 mensagens negativas. Saída idêntica em TypeScript, Swift, Python e Kotlin.",
    start: "Começar",
    api: "API",
    benchmarks: "Desempenho",
    mNeg: "Falsas aceit. (5.159 neg.)",
    mLat: (ts: string) => `Swift p50 · JS ${ts}`,
    mModel: "Modelo gzip · 0 deps",
    mSdkVal: "4 SDKs",
    mSdk: "TS · Swift · Python · Kotlin",
    features: [
      {
        title: "Zero dependências, 100% local",
        body: "Roda de forma síncrona em memória com um modelo binário de 21,7 KiB. Sem rede, sem regex e sem variações Unicode do sistema.",
      },
      {
        title: "Proteção contra falsos positivos",
        body: "Descarta números de pedido, finais de cartão, datas, valores, senhas de portaria e mensagens com códigos conflitantes.",
      },
      {
        title: "Texto, WebOTP e HTML bruto",
        body: "Faz streaming direto de e-mails HTML ignorando scripts, estilos e blocos ocultos, além de linhas WebOTP @domain #code.",
      },
      {
        title: "68 escritas e alfanuméricos",
        body: "Normaliza códigos de 4–8 dígitos em 68 escritas Unicode (preservando zeros à esquerda) e códigos alfanuméricos ASCII de 5–8 chars.",
      },
      {
        title: "Idêntico em 4 linguagens",
        body: "TypeScript/JS, Swift (Zero-Foundation), Python e Kotlin compartilham o mesmo modelo e limiares inteiros.",
      },
      {
        title: "Triagem em 3 estados e mascaramento",
        body: "analyze() retorna accept, uncertain ou reject, com maskedText (⟦C1⟧) para nunca expor o código real fora do dispositivo.",
      },
    ],
    quickTitle: "Instale em segundos",
    quickSub: "O mesmo modelo e opções nos quatro runtimes.",
    guideLink: "Ler o guia",
    benchTitle: "Testado em 6.083 mensagens",
    benchSub: "Comparação direta de falsas aceitações e revocação contra parse-otp-message e regex.",
    benchLink: "Ver relatório completo",
  },
});

const metrics = computed(() => [
  { value: "0", label: t.value.mNeg },
  { value: swiftP50.value, label: t.value.mLat(tsP50.value) },
  { value: modelGzip.value, label: t.value.mModel },
  { value: t.value.mSdkVal, label: t.value.mSdk },
]);

const icons = [
  "M12 2v4m0 12v4M4.93 4.93l2.83 2.83m8.48 8.48 2.83 2.83M2 12h4m12 0h4M4.93 19.07l2.83-2.83m8.48-8.48 2.83-2.83",
  "M12 3 4 7v6c0 5 3.4 7.8 8 9 4.6-1.2 8-4 8-9V7l-8-4Zm-2.5 9.2 1.8 1.8 3.7-3.8",
  "M4 6h16M4 12h16M4 18h10",
  "M4 7V4h16v3M9 20h6M12 4v16",
  "M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01",
  "M9 12l2 2 4-4m5 2a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z",
];
</script>

<template>
  <main class="home">
    <section class="hero">
      <div class="hero-copy">
        <a class="badge" :href="`${base}/benchmark`">{{ t.badge }}</a>
        <h1>
          <span class="brand">OtpXtract</span>
          <span class="tagline">{{ t.tagline }}</span>
        </h1>
        <p class="lead">{{ t.intro }}</p>
        <div class="actions">
          <a class="btn primary" :href="`${base}/guide/getting-started`">{{ t.start }}</a>
          <a class="btn" :href="`${base}/guide/api`">{{ t.api }}</a>
          <a class="btn" :href="`${base}/benchmark`">{{ t.benchmarks }}</a>
        </div>
      </div>
      <div class="hero-demo">
        <OtpPlayground />
      </div>
    </section>

    <section class="metrics" aria-label="Key metrics">
      <div v-for="(item, idx) in metrics" :key="idx" class="metric">
        <strong>{{ item.value }}</strong>
        <span>{{ item.label }}</span>
      </div>
    </section>

    <section class="features">
      <article v-for="(feat, idx) in t.features" :key="idx" class="feature-card">
        <div class="icon-box" aria-hidden="true">
          <svg viewBox="0 0 24 24"><path :d="icons[idx]" /></svg>
        </div>
        <h2>{{ feat.title }}</h2>
        <p>{{ feat.body }}</p>
      </article>
    </section>

    <section class="section-block">
      <div class="section-head">
        <div>
          <h2>{{ t.quickTitle }}</h2>
          <p>{{ t.quickSub }}</p>
        </div>
        <a class="section-link" :href="`${base}/guide/getting-started#install`">
          {{ t.guideLink }} <span class="vpi-arrow-right" aria-hidden="true" />
        </a>
      </div>
      <slot />
    </section>

    <section class="section-block">
      <div class="section-head">
        <div>
          <h2>{{ t.benchTitle }}</h2>
          <p>{{ t.benchSub }}</p>
        </div>
        <a class="section-link" :href="`${base}/benchmark`">
          {{ t.benchLink }} <span class="vpi-arrow-right" aria-hidden="true" />
        </a>
      </div>
      <BenchmarkView compact />
    </section>
  </main>
</template>

<style scoped>
.home {
  max-width: var(--ox-container);
  margin: 0 auto;
  padding: 0 24px 64px;
}

/* Hero */
.hero {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.05fr);
  align-items: center;
  gap: 48px;
  padding: 52px 0 44px;
}
.badge {
  display: inline-flex;
  align-items: center;
  padding: 4px 12px;
  border-radius: 999px;
  border: 1px solid var(--ox-border);
  background: var(--vp-c-bg-soft);
  color: var(--vp-c-text-2);
  font-family: var(--vp-font-family-mono);
  font-size: 12px;
  font-weight: 500;
  transition: border-color 140ms, color 140ms;
}
.badge:hover {
  border-color: var(--vp-c-brand-1);
  color: var(--vp-c-brand-1);
}
.hero h1 {
  margin: 16px 0 0;
  font-weight: 760;
  letter-spacing: -0.03em;
  line-height: 1.15;
}
.brand {
  display: block;
  font-size: clamp(34px, 3.6vw, 48px);
  color: var(--vp-c-brand-1);
}
.tagline {
  display: block;
  margin-top: 6px;
  font-size: clamp(26px, 2.7vw, 38px);
  color: var(--vp-c-text-1);
  text-wrap: balance;
}
.lead {
  margin: 16px 0 0;
  font-size: 16px;
  line-height: 1.65;
  color: var(--vp-c-text-2);
  max-width: 50ch;
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 26px;
}
.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 40px;
  padding: 0 20px;
  border-radius: 999px;
  font-size: 14px;
  font-weight: 600;
  color: var(--vp-c-text-1);
  background: var(--vp-c-bg-soft);
  border: 1px solid var(--ox-border);
  transition: background-color 140ms, border-color 140ms, color 140ms;
}
.btn:hover {
  border-color: var(--ox-border-strong);
  background: var(--vp-c-bg);
}
.btn.primary {
  color: #ffffff;
  background: var(--vp-button-brand-bg);
  border-color: transparent;
}
.btn.primary:hover {
  background: var(--vp-button-brand-hover-bg);
}
.hero-demo {
  min-width: 0;
}

/* Metrics strip */
.metrics {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  border: 1px solid var(--ox-border);
  border-radius: 12px;
  background: var(--vp-c-bg-soft);
  overflow: hidden;
  font-variant-numeric: tabular-nums;
}
.metric {
  padding: 18px 20px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.metric + .metric {
  border-left: 1px solid var(--ox-border);
}
.metric strong {
  font-size: 22px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--vp-c-text-1);
  line-height: 1.2;
}
.metric span {
  font-size: 13px;
  color: var(--vp-c-text-2);
}

/* Feature grid (Vite-style 3x2) */
.features {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
  margin-top: 32px;
}
.feature-card {
  padding: 22px;
  border-radius: 12px;
  border: 1px solid var(--ox-border);
  background: var(--vp-c-bg-soft);
}
.icon-box {
  width: 36px;
  height: 36px;
  display: grid;
  place-items: center;
  border-radius: 8px;
  background: var(--vp-c-bg);
  border: 1px solid var(--ox-border);
  color: var(--vp-c-brand-1);
  margin-bottom: 14px;
}
.icon-box svg {
  width: 18px;
  height: 18px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.85;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.feature-card h2 {
  margin: 0;
  font-size: 15.5px;
  font-weight: 650;
  line-height: 1.4;
  color: var(--vp-c-text-1);
}
.feature-card p {
  margin: 8px 0 0;
  font-size: 14px;
  line-height: 1.6;
  color: var(--vp-c-text-2);
}

/* Lower sections */
.section-block {
  margin-top: 56px;
  padding-top: 40px;
  border-top: 1px solid var(--ox-border);
}
.section-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 20px;
}
.section-head h2 {
  margin: 0;
  font-size: 24px;
  font-weight: 700;
  letter-spacing: -0.025em;
  line-height: 1.3;
  color: var(--vp-c-text-1);
}
.section-head p {
  margin: 6px 0 0;
  font-size: 14.5px;
  color: var(--vp-c-text-2);
}
.section-link {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  font-weight: 600;
  color: var(--vp-c-brand-1);
  white-space: nowrap;
}
.section-link .vpi-arrow-right {
  width: 15px;
  height: 15px;
  transition: transform 150ms var(--ox-ease);
}
.section-link:hover .vpi-arrow-right {
  transform: translateX(3px);
}

@media (max-width: 960px) {
  .hero {
    grid-template-columns: minmax(0, 1fr);
    gap: 32px;
    padding: 36px 0 32px;
  }
  .metrics {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .metric:nth-child(3) { border-left: 0; }
  .metric:nth-child(n + 3) { border-top: 1px solid var(--ox-border); }
  .features {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .home { padding: 0 16px 48px; }
  .features { grid-template-columns: minmax(0, 1fr); }
  .section-block { margin-top: 40px; padding-top: 28px; }
  .section-head h2 { font-size: 20px; }
}
</style>
