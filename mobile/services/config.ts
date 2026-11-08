import Constants from "expo-constants";

const BACKEND_PORT = 8000;

function devApiUrl(hostUri: string | undefined): string | undefined {
  const host = hostUri?.split(":")[0];
  return host ? `http://${host}:${BACKEND_PORT}` : undefined;
}

function isSecureContext(url: string): boolean {
  return url.startsWith("https://") || /^http:\/\/(localhost|127\.0\.0\.1)([:/]|$)/.test(url);
}

export function resolveApiBaseUrl(
  envUrl: string | undefined,
  hostUri: string | undefined,
  isDev: boolean,
  sameOrigin?: string,
): string {
  if (!isDev && !envUrl && sameOrigin) {
    if (!isSecureContext(sameOrigin)) {
      throw new Error(
        `Verba is served from ${sameOrigin} — it must be https (refusing to send ` +
          "credentials over cleartext)",
      );
    }
    return sameOrigin;
  }
  const url = (envUrl ?? devApiUrl(hostUri) ?? `http://localhost:${BACKEND_PORT}`).replace(
    /\/+$/,
    "",
  );
  if (!isDev && !url.startsWith("https://")) {
    throw new Error(
      "EXPO_PUBLIC_API_URL must be an https:// URL in a release build " +
        "(refusing to send credentials over cleartext)",
    );
  }
  return url;
}

export let apiConfigError: string | null = null;

const UNUSABLE_URL = "https://invalid.invalid";

function servedFrom(): string | undefined {
  return typeof window !== "undefined" ? window.location?.origin : undefined;
}

function safeResolve(): string {
  try {
    return resolveApiBaseUrl(
      process.env.EXPO_PUBLIC_API_URL,
      Constants.expoConfig?.hostUri,
      __DEV__,
      servedFrom(),
    );
  } catch (error) {
    apiConfigError = error instanceof Error ? error.message : String(error);
    return UNUSABLE_URL;
  }
}

export const API_BASE_URL = safeResolve();

export const SAME_ORIGIN_API = API_BASE_URL === servedFrom();

export const WS_BASE_URL = API_BASE_URL.replace(/^http/, "ws");

export const SUPPORT_EMAIL: string | null =
  process.env.EXPO_PUBLIC_SUPPORT_EMAIL?.trim() || null;

export const API_PREFIX = "/api";

export const API_URL = `${API_BASE_URL}${API_PREFIX}`;

export const WS_URL = `${WS_BASE_URL}${API_PREFIX}`;
