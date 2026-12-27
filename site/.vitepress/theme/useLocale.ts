import { computed } from "vue";
import { useData } from "vitepress";
import type { Locale } from "../locales";

export function useLocale<T>(messages: Record<Locale, T>) {
  const { localeIndex } = useData();
  return computed(() => messages[localeIndex.value as Locale] ?? messages.root);
}
