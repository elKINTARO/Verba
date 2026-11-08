import { readLocal, writeLocal } from "@/services/webStorage";

import { isUiLang, type UiLang } from "@/i18n/strings";

const STORAGE_KEY = "verba.ui_lang";

export function pickUiLang(tags: readonly string[]): UiLang | null {
  for (const tag of tags) {
    const base = tag.split(/[-_]/)[0].toLowerCase();
    if (isUiLang(base)) return base;
  }
  return null;
}

function deviceTags(): readonly string[] {
  const nav = globalThis.navigator as
    | { languages?: readonly string[]; language?: string }
    | undefined;
  if (nav?.languages?.length) return nav.languages;
  if (nav?.language) return [nav.language];
  try {
    return [new Intl.DateTimeFormat().resolvedOptions().locale];
  } catch {
    return [];
  }
}

let stored: UiLang | null | undefined;

export function preferredLang(): UiLang {
  if (stored === undefined) {
    const raw = readLocal(STORAGE_KEY);
    stored = isUiLang(raw) ? raw : null;
  }
  return stored ?? pickUiLang(deviceTags()) ?? "en";
}

export function setPreferredLang(lang: UiLang): void {
  stored = lang;
  writeLocal(STORAGE_KEY, lang);
}
