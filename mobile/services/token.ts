import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";

import { API_URL, SAME_ORIGIN_API } from "@/services/config";
import { reportError } from "@/services/errorReporting";
import { readLocal, removeLocal, writeLocal } from "@/services/webStorage";

const TOKEN_KEY = "verba.access_token";

const isWeb = Platform.OS === "web";

export const COOKIE_SESSION = isWeb && SAME_ORIGIN_API;

export function tokenStorageWarning(
  web: boolean,
  sameOrigin: boolean,
  dev: boolean,
): string | null {
  if (!web || sameOrigin || dev) return null;
  return (
    "web build is not same-origin with the API: the session token falls back to " +
    "localStorage, and attachments will not load (an <img> cannot carry a header)"
  );
}

const storageWarning = tokenStorageWarning(isWeb, SAME_ORIGIN_API, __DEV__);
if (storageWarning) reportError(new Error(storageWarning), { kind: "config" });

export async function getToken(): Promise<string | null> {
  if (COOKIE_SESSION) return null;
  if (isWeb) return readLocal(TOKEN_KEY);
  return SecureStore.getItemAsync(TOKEN_KEY);
}

export async function setToken(token: string): Promise<void> {
  if (COOKIE_SESSION) return;
  if (isWeb) {
    writeLocal(TOKEN_KEY, token);
    return;
  }
  await SecureStore.setItemAsync(TOKEN_KEY, token);
}

export async function clearToken(): Promise<void> {
  if (COOKIE_SESSION) {
    const response = await fetch(`${API_URL}/auth/logout`, {
      method: "POST",
      credentials: "same-origin",
    });
    if (!response.ok) throw new Error(`sign-out refused with ${response.status}`);
    return;
  }
  if (isWeb) {
    removeLocal(TOKEN_KEY);
    return;
  }
  await SecureStore.deleteItemAsync(TOKEN_KEY);
}
