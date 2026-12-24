import DefaultTheme from "vitepress/theme";
import type { Theme } from "vitepress";
import OtpPlayground from "./components/OtpPlayground.vue";
import BenchmarkView from "./components/BenchmarkView.vue";
import "./custom.css";

export default {
  extends: DefaultTheme,
  enhanceApp({ app }) {
    app.component("OtpPlayground", OtpPlayground);
    app.component("BenchmarkView", BenchmarkView);
  },
} satisfies Theme;
