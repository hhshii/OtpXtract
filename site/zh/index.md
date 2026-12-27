---
layout: home

hero:
  name: OtpXtract
  text: 不乱猜的本地验证码提取库
  tagline: 在本地从短信和原始 HTML 邮件里提取验证码。模型经 gzip 压缩后为 12.6 KB，不用正则，不发网络请求，TypeScript、Swift、Python、Kotlin 四端跑出来一模一样。
  image:
    light: /logo.svg
    dark: /logo-dark.svg
    alt: OtpXtract
  actions:
    - theme: brand
      text: 快速上手
      link: /zh/guide/getting-started
    - theme: alt
      text: API 说明
      link: /zh/guide/api
    - theme: alt
      text: 看实测跑分
      link: /zh/benchmark

features:
  - title: 宁可不填，也不乱填
    details: 门禁密码、订单号、客服热线和 2FA 备用恢复码最容易把正则绕晕。我们用结构性硬否决加上整数树阈值标定，在 5,159 条专门挑刺的负样本上做到了 0 误报。
  - title: 四端原生，结果完全一致
    details: 不靠 WASM 胶水，也不碰系统自带的 Unicode 库。Unicode 15.1 表和 72 棵整数树全打进同一份 .otpx 文件，TS、Swift（不引 Foundation）、Python、Kotlin 跑同一条消息不会差一个字。
  - title: 12.6 KB，同步直接跑
    details: 不用异步初始化，没有第三方依赖。浏览器、Cloudflare Workers、iOS 扩展、Android 都能直接同步调用。在 Apple M2 Pro 上，Core 257 中位 extractCode 耗时为 Swift 1.79 µs、Kotlin 2.17 µs、TypeScript（Bun）2.71 µs。
  - title: 不止拿码，顺手解全信息
    details: 提取验证码的同时拿到服务商、有效期、WebOTP 域名和意图，也直接支持原始 HTML 邮件。实在拿不准的灰区消息，调 escalation() 把所有数字抹掉再交给 LLM 兜底。
---

<ClientOnly>
  <OtpPlayground lang="zh" />
</ClientOnly>
