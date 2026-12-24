import { defineConfig } from "vitepress";
import { fileURLToPath } from "node:url";
import path from "node:path";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, "../..");

export default defineConfig({
  title: "OtpXtract",
  description: "Ultra-lightweight, zero-dependency, deterministic on-device OTP extraction library.",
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
      message: "Released under the MIT License.",
      copyright: "Copyright © 2026 OtpXtract Contributors",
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
          { text: "Architecture", link: "/guide/architecture" },
          { text: "Benchmark", link: "/benchmark" },
        ],
        sidebar: [
          {
            text: "Documentation",
            items: [
              { text: "Getting Started", link: "/guide/getting-started" },
              { text: "API Reference", link: "/guide/api" },
              { text: "Architecture & .otpx", link: "/guide/architecture" },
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
      description: "超轻量、零依赖、确定性端侧一次性验证码（OTP）提取库。",
      themeConfig: {
        nav: [
          { text: "快速开始", link: "/zh/guide/getting-started" },
          { text: "API 文档", link: "/zh/guide/api" },
          { text: "架构与格式", link: "/zh/guide/architecture" },
          { text: "基准测试", link: "/zh/benchmark" },
        ],
        sidebar: [
          {
            text: "文档",
            items: [
              { text: "快速开始", link: "/zh/guide/getting-started" },
              { text: "API 参考", link: "/zh/guide/api" },
              { text: "架构与 .otpx 格式", link: "/zh/guide/architecture" },
              { text: "公开基准测试", link: "/zh/benchmark" },
            ],
          },
        ],
      },
    },
  },
});
