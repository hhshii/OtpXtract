import { defineConfig } from "vitepress";
import { fileURLToPath } from "node:url";
import path from "node:path";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, "../..");

export default defineConfig({
  title: "OtpXtract",
  description: "Local, no-regex OTP extraction. One 12.6 KB gzipped model across TypeScript, Swift, Python, and Kotlin.",
  cleanUrls: true,
  head: [
    ["link", { rel: "icon", type: "image/svg+xml", href: "/favicon.svg" }],
  ],
  vite: {
    resolve: {
      alias: {
        "@otpxtract": path.resolve(rootDir, "runtimes/typescript/src/index.ts"),
        "@benchmark-report": path.resolve(rootDir, "benchmark/reports/latest.json"),
      },
    },
    server: {
      fs: {
        allow: [rootDir],
      },
    },
  },
  themeConfig: {
    logo: {
      light: "/logo.svg",
      dark: "/logo-dark.svg",
      alt: "OtpXtract",
    },
    socialLinks: [
      { icon: "github", link: "https://github.com/hhshii/OtpXtract" },
    ],
    footer: {
      message: "MIT License",
      copyright: "Copyright © 2026 OtpXtract",
    },
  },
  locales: {
    root: {
      label: "English",
      lang: "en",
      themeConfig: {
        nav: [
          { text: "Guide", link: "/guide/getting-started" },
          { text: "API", link: "/guide/api" },
          { text: "How it works", link: "/guide/architecture" },
          { text: "Benchmark", link: "/benchmark" },
        ],
        sidebar: [
          {
            text: "Docs",
            items: [
              { text: "Getting started", link: "/guide/getting-started" },
              { text: "API reference", link: "/guide/api" },
              { text: "How it works & .otpx", link: "/guide/architecture" },
              { text: "Benchmark", link: "/benchmark" },
            ],
          },
        ],
      },
    },
    zh: {
      label: "简体中文",
      lang: "zh-CN",
      link: "/zh/",
      title: "OtpXtract",
      description: "本地提取短信和 HTML 邮件里的验证码。模型经 gzip 压缩后为 12.6 KB，不用正则，四端结果一致。",
      themeConfig: {
        nav: [
          { text: "上手", link: "/zh/guide/getting-started" },
          { text: "API", link: "/zh/guide/api" },
          { text: "原理与格式", link: "/zh/guide/architecture" },
          { text: "跑分", link: "/zh/benchmark" },
        ],
        sidebar: [
          {
            text: "文档",
            items: [
              { text: "快速上手", link: "/zh/guide/getting-started" },
              { text: "API 说明", link: "/zh/guide/api" },
              { text: "实现原理与 .otpx 格式", link: "/zh/guide/architecture" },
              { text: "实测跑分", link: "/zh/benchmark" },
            ],
          },
        ],
      },
    },
  },
});
