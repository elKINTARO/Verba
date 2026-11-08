type SentryModule = typeof import("@sentry/react-native");

let cached: SentryModule | null | undefined;
let started = false;

function loadSentry(): SentryModule | null {
  if (cached !== undefined) return cached;
  try {
    cached = require("@sentry/react-native") as SentryModule;
  } catch {
    cached = null;
  }
  return cached;
}

const DROPPED_BREADCRUMBS = ["console", "xhr", "fetch", "http"];

export function initErrorReporting(): void {
  const dsn = process.env.EXPO_PUBLIC_SENTRY_DSN;
  if (!dsn || started) return;
  const sentry = loadSentry();
  if (!sentry) return;
  sentry.init({
    dsn,
    sendDefaultPii: false,
    enableAutoSessionTracking: false,
    tracesSampleRate: 0,
    beforeBreadcrumb: (crumb) =>
      DROPPED_BREADCRUMBS.includes(crumb.category ?? "") ? null : crumb,
  });
  started = true;
}

export function reportError(error: unknown, tags?: Record<string, string>): void {
  const sentry = loadSentry();
  if (!sentry || !started) return;
  sentry.captureException(error, tags ? { tags } : undefined);
}
