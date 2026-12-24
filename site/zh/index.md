---
layout: home

hero:
  name: OtpXtract
  text: 确定性端侧一次性验证码提取库
  tagline: 16 KB (gzip) 紧凑模型 · 零依赖 · 零正则 · 30+ 语种与原始 HTML 邮件零误报提取。
  image:
    light: /logo.svg
    dark: /logo-dark.svg
    alt: OtpXtract
  actions:
    - theme: brand
      text: 快速开始
      link: /zh/guide/getting-started
    - theme: alt
      text: API 参考
      link: /zh/guide/api
    - theme: alt
      text: 公开基准测试
      link: /zh/benchmark

features:
  - title: 零误报（FA = 0）优先
    details: 整数 logit 域标定 + 单调约束 GBDT + 结构性硬否决。在 3,359 条对抗负样本（航班、邮编、门禁、优惠码、备用码列表）上实现 0 误报。
  - title: 四端原生逐位一致
    details: TypeScript、Swift（零 Foundation SwiftPM）、Python、Kotlin 四套纯原生零依赖运行时，经黄金测试向量与差分模糊测试验证逐位 0 偏差。
  - title: 极简同步零 I/O
    details: 16.3 KB (gzip) .otpx 模型包承载 Unicode 15.1 表、1,591 词条与 72 棵整数树；同步运行于浏览器、Edge Workers、iOS 扩展与 Android。
  - title: 结构化输出与 HTML 邮件
    details: 同步提取 code、provider、domain、expiresIn（秒）与 intent，支持流式 HTML 邮件与安全脱敏的 escalation() LLM 灰区兜底协议。
---

<ClientOnly>
  <OtpPlayground lang="zh" />
</ClientOnly>
