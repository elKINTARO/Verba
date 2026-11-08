import { ApiError, apiErrorText } from "@/services/api";
import type { TKey } from "@/i18n/strings";

const t = (key: TKey) => key as string;

const fail = (status: number, code: string) => new ApiError(status, code, "boom");

const dev = (on: boolean) => {
  (globalThis as { __DEV__?: boolean }).__DEV__ = on;
};

beforeEach(() => dev(false));
afterAll(() => dev(true));

describe("what an error is allowed to say to the person", () => {
  it("says nothing when nothing went wrong", () => {
    expect(apiErrorText(null, t, "error_invalid_phone")).toBeNull();
  });

  it("blames the connection when there was none", () => {
    expect(apiErrorText(fail(0, "network"), t, "error_invalid_phone")).toBe("error_network");
  });

  it("blames the server on a 502, not the phone number the person typed", () => {
    expect(apiErrorText(fail(502, "error"), t, "error_invalid_phone")).toBe("error_network");
  });

  it("does the same for 500, 503 and 504 — our own crash, or a proxy waking a service", () => {
    for (const status of [500, 503, 504]) {
      expect(apiErrorText(fail(status, "error"), t, "error_invalid_phone")).toBe("error_network");
    }
  });

  it("still blames the input on a 4xx, which is what a 4xx means", () => {
    expect(apiErrorText(fail(422, "error"), t, "error_invalid_phone")).toBe("error_invalid_phone");
    expect(apiErrorText(fail(400, "error"), t, "error_invalid_code")).toBe("error_invalid_code");
  });

  it("keeps a code that names itself, whatever the status", () => {
    expect(apiErrorText(fail(429, "rate_limited"), t, "error_invalid_phone")).toBe(
      "error_rate_limited",
    );
    expect(apiErrorText(fail(422, "validation_error"), t, "error_invalid_phone")).toBe(
      "error_validation",
    );
  });

  it("says the day's document budget is spent, rather than blaming too many presses", () => {
    expect(apiErrorText(fail(429, "translation_budget_spent"), t, "doc_failed_retry")).toBe(
      "doc_budget_spent",
    );
  });

  it("says try again, not no connection, when the server names itself busy", () => {
    expect(apiErrorText(fail(503, "service_busy"), t, "doc_failed_retry")).toBe(
      "error_action_failed",
    );
  });

  it("falls back for anything that is not an ApiError at all", () => {
    expect(apiErrorText(new Error("kaboom"), t, "error_save_failed")).toBe("error_save_failed");
  });

  it("never shows the server address in a release build", () => {
    expect(apiErrorText(fail(0, "network"), t, "error_invalid_phone")).not.toMatch(/http/);
    expect(apiErrorText(fail(502, "error"), t, "error_invalid_phone")).not.toMatch(/http/);
  });

  it("does show it in a dev build, which is the only place it helps", () => {
    dev(true);

    expect(apiErrorText(fail(0, "network"), t, "error_invalid_phone")).toMatch(/error_network \(/);
  });
});
