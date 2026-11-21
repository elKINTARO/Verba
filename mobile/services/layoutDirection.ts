import * as Updates from "expo-updates";
import { DevSettings, I18nManager, Platform } from "react-native";

import { readLocal, writeLocal } from "@/services/webStorage";

const RTL_LANGS = new Set(["ar"]);
const RTL_SCRIPT = /[\u0590-\u08FF\uFB1D-\uFDFF\uFE70-\uFEFF]/;
const STRONG_LTR = /[A-Za-z\u00C0-\u024F\u0370-\u03FF\u0400-\u04FF]/;
const WEB_DIR_KEY = "verba.dir";
const WEB_RTL_CSS = `
:where(html[dir="rtl"] [dir="auto"]:not(input, textarea)) { text-align: match-parent; }
:where(html[dir="rtl"] :is(input, textarea)[dir="auto"]:placeholder-shown) {
  text-align: match-parent;
}
`;

type WebRoot = { dir: string; lang: string };
type WebDocument = {
  documentElement: WebRoot;
  head: { appendChild: (node: unknown) => void };
  createElement: (tag: string) => { textContent: string };
};
type WebWindow = { location: { reload: () => void } };

const web = Platform.OS === "web";
const webDocument = (globalThis as { document?: WebDocument }).document;

export const isRTL = web ? readLocal(WEB_DIR_KEY) === "rtl" : I18nManager.isRTL;

if (web && webDocument) {
  webDocument.documentElement.dir = isRTL ? "rtl" : "ltr";
  const style = webDocument.createElement("style");
  style.textContent = WEB_RTL_CSS;
  webDocument.head.appendChild(style);
}

export const WEB_DIRECTION_PROPS = web ? { dir: isRTL ? "rtl" : "ltr" } : {};

export function wantsRTL(lang: string): boolean {
  return RTL_LANGS.has(lang);
}

export function applyLayoutDirection(lang: string): void {
  const rtl = wantsRTL(lang);
  if (web) {
    if (webDocument) webDocument.documentElement.lang = lang;
    if (rtl === isRTL) return;
    writeLocal(WEB_DIR_KEY, rtl ? "rtl" : "ltr");
    (globalThis as unknown as WebWindow).location.reload();
    return;
  }
  if (rtl === I18nManager.isRTL) return;
  I18nManager.allowRTL(rtl);
  I18nManager.forceRTL(rtl);
  Updates.reloadAsync().catch(() => DevSettings.reload());
}

export function textDirection(text: string): "rtl" | "ltr" {
  for (const char of text) {
    if (RTL_SCRIPT.test(char)) return "rtl";
    if (STRONG_LTR.test(char)) return "ltr";
  }
  return isRTL ? "rtl" : "ltr";
}

export function contentDirection(text: string) {
  const direction = textDirection(text);
  return web
    ? { writingDirection: direction, textAlign: direction === "rtl" ? "right" : "left" } as const
    : { writingDirection: direction };
}

export function mirrorX(x: number, width: number, windowWidth: number): number {
  return isRTL ? windowWidth - x - width : x;
}

export const RTL_LAYOUT = isRTL;
export const MIRROR_ICONS = isRTL;
// Drawn pointing left; MIRROR_ICONS flips them for right-to-left languages.
export const BACK_ICON = "back" as const;
export const FORWARD_ICON = isRTL ? "chevron-back" : "chevron-forward";
export const REPLY_ICON = "reply" as const;
