import { API_BASE_URL, API_URL } from "@/services/config";
import type { TFunc, TKey } from "@/i18n/strings";
import { markBanned } from "@/services/banned";
import { getToken } from "@/services/token";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const GENERIC_ERROR_KEYS: Record<string, TKey> = {
  rate_limited: "error_rate_limited",
  validation_error: "error_validation",
  no_access: "error_no_access",
  last_admin: "error_last_admin",
  access_required: "error_access_required",
  file_too_large: "attach_too_large",
  voice_too_long: "voice_too_long",
  unsupported_file: "attach_unsupported_type",
  service_busy: "error_action_failed",
  translation_budget_spent: "doc_budget_spent",
};

export function isBannedError(error: unknown): boolean {
  return error instanceof ApiError && error.status === 403 && error.code === "account_banned";
}

export function retryOnce(count: number, error: unknown): boolean {
  return count < 1 && !isBannedError(error);
}

export function worthRetrying(error: unknown): boolean {
  if (!(error instanceof ApiError)) return true;
  if (error.status === 429) return true;
  return error.status < 400 || error.status >= 500;
}

export function apiErrorText(error: unknown, t: TFunc, fallbackKey: TKey): string | null {
  if (!error) return null;
  if (!(error instanceof ApiError)) return t(fallbackKey);

  const named = GENERIC_ERROR_KEYS[error.code];
  if (named) return t(named);

  if (error.code === "network" || error.status >= 500) {
    return t("error_network") + (__DEV__ ? ` (${API_BASE_URL})` : "");
  }
  return t(fallbackKey);
}

interface RequestOptions {
  method?: string;
  body?: unknown;
  auth?: boolean;
}

const REQUEST_TIMEOUT_MS = 10_000;

export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (options.auth) {
    const token = await getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
  }

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  let response: Response;
  let data: unknown;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method: options.method ?? "GET",
      headers,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      signal: controller.signal,
    });
    data = response.status === 204 ? null : await response.json().catch(() => null);
  } catch {
    throw new ApiError(0, "network", "network request failed");
  } finally {
    clearTimeout(timeout);
  }

  if (!response.ok) {
    const err = (data as { error?: { code?: string; message?: string } })?.error ?? {};
    const failure = new ApiError(
      response.status,
      err.code ?? "error",
      err.message ?? "Request failed",
    );
    if (isBannedError(failure)) markBanned();
    throw failure;
  }

  return data as T;
}
