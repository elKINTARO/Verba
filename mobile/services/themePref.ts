import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";

import { readLocal, writeLocal } from "@/services/webStorage";

export type ThemePreference = "light" | "dark" | "system";

const KEY = "verba.theme_preference";
const isWeb = Platform.OS === "web";

function isPref(v: unknown): v is ThemePreference {
  return v === "light" || v === "dark" || v === "system";
}

export async function getThemePreference(): Promise<ThemePreference> {
  const raw = isWeb ? readLocal(KEY) : await SecureStore.getItemAsync(KEY);
  return isPref(raw) ? raw : "system";
}

export async function setThemePreference(pref: ThemePreference): Promise<void> {
  if (isWeb) {
    writeLocal(KEY, pref);
    return;
  }
  await SecureStore.setItemAsync(KEY, pref);
}
