import { defineConfig, type DefaultTheme } from "vitepress";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { languages, type Locale } from "./locales";
import { version as sdkVersion } from "../../runtimes/typescript/package.json";

const rootDir = fileURLToPath(new URL("../../", import.meta.url));
const repo = "https://github.com/hhshii/OtpXtract";
const locales = Object.entries(languages);

function navigation(id: string, t: typeof languages.root): DefaultTheme.Config {
  const base = id === "root" ? "" : `/${id}`;
  const start = { text: t.start, link: `${base}/guide/getting-started` };
  const examples = { text: t.examples, link: `${base}/guide/examples` };
  const api = { text: "API", link: `${base}/guide/api` };
  const architecture = { text: t.architecture, link: `${base}/guide/architecture` };
  const benchmarks = { text: t.benchmarks, link: `${base}/benchmark` };

  return {
    nav: [{ ...start, text: t.guide }, examples, api, benchmarks],
    sidebar: [
      { text: t.guide, items: [start, examples] },
      { text: t.reference, items: [api, architecture, benchmarks] },
    ],
    outline: { label: t.outline, level: 2 },
    sidebarMenuLabel: t.menu,
    returnToTopLabel: t.top,
    skipToContentLabel: t.skip,
    langMenuLabel: t.language,
    darkModeSwitchLabel: t.appearance,
    darkModeSwitchTitle: t.dark,
    lightModeSwitchTitle: t.light,
    docFooter: { prev: t.previous, next: t.next },
    notFound: { title: t.missing, quote: t.hint, linkText: t.home, linkLabel: t.home },
    footer: { message: `<a href="${repo}/blob/main/LICENSE">${t.license}</a>` },
  };
}

export default defineConfig({
  title: "OtpXtract",
  description: languages.root.description,
  cleanUrls: true,
  head: [["link", { rel: "icon", type: "image/svg+xml", href: "/favicon.svg" }]],
  vite: {
    resolve: {
      alias: {
        "@otpxtract": path.resolve(rootDir, "runtimes/typescript/src/index.ts"),
        "@benchmark-report": path.resolve(rootDir, "benchmark/reports/latest.json"),
      },
    },
    server: { fs: { allow: [rootDir] } },
  },
  locales: Object.fromEntries(locales.map(([id, t]) => [id, {
    label: t.label,
    lang: t.lang,
    description: t.description,
    themeConfig: navigation(id, t),
  }])),
  themeConfig: {
    logo: { light: "/logo.svg", dark: "/logo-dark.svg", alt: "" },
    socialLinks: [{ icon: "github", link: repo, ariaLabel: "GitHub" }],
    search: {
      provider: "local",
      options: {
        disableQueryPersistence: true,
        // The SDK tab labels are Vue markup, invisible to the Markdown indexer.
        _render(src, env, md) {
          if (env.relativePath.endsWith("guide/getting-started.md")) {
            src += "\n\n## TypeScript / JavaScript {#typescript}\n\nnpm Node.js\n" +
              "\n## Swift {#swift}\n\nSwiftPM Xcode iOS macOS\n" +
              "\n## Python {#python}\n\npip\n" +
              "\n## Kotlin {#kotlin}\n\nAndroid JVM\n";
          }
          const html = md.render(src, env);
          return env.frontmatter?.search === false ? "" : html;
        },
        locales: Object.fromEntries(locales.map(([id, t]) => [id, {
          translations: {
            button: { buttonText: t.search, buttonAriaLabel: t.search },
            modal: {
              displayDetails: t.details, resetButtonTitle: t.clear, backButtonTitle: t.back,
              noResultsText: t.empty,
              footer: { selectText: t.select, navigateText: t.navigate, closeText: t.close },
            },
          },
        }])),
        miniSearch: {
          options: {
            tokenize: (text: string) => {
              if (typeof Intl.Segmenter === "undefined") return text.split(/[\s\p{P}]+/u);
              const words = new Intl.Segmenter("en", { granularity: "word" }).segment(text);
              return Array.from(words).filter(word => word.isWordLike).map(word => word.segment);
            },
          },
        },
      },
    },
  },
  markdown: {
    theme: { light: "light-plus", dark: "dark-plus" },
    config(md) {
      // VitePress 1.x shares a single Markdown renderer across locales.
      const fence = md.renderer.rules.fence!;
      md.renderer.rules.fence = (tokens, idx, options, env, self) => {
        // Resolve release tags before syntax highlighting and clipboard rendering.
        tokens[idx].content = tokens[idx].content.replaceAll("__SDK_VERSION__", sdkVersion);
        const locale = env.relativePath?.split("/")[0] as Locale;
        const t = languages[locale] ?? languages.root;
        return fence(tokens, idx, options, env, self).replace('title="Copy Code"', `title="${t.copy}"`);
      };
    },
  },
});
