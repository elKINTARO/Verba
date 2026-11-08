import { act, render } from "@testing-library/react-native";
import React from "react";

jest.mock("expo-router", () => ({
  useRouter: () => ({ replace: jest.fn(), back: jest.fn() }),
  useLocalSearchParams: () => ({ phone: "+380671234567" }),
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

jest.mock("@/hooks/useAuth", () => ({
  useVerifyPhoneCode: () => ({ mutate: jest.fn(), reset: jest.fn(), isPending: false, error: null }),
  useRequestPhoneCode: () => ({ mutate: jest.fn(), isPending: false, error: null }),
}));

jest.mock("@/i18n/useT", () => ({
  useT: () => (key: string) => key,
  useUiLang: () => "en",
}));

import VerifyScreen from "@/app/(auth)/verify";

const COOLDOWN_SECONDS = 60;

const passes = async (seconds: number) => {
  jest.setSystemTime(Date.now() + (seconds - 1) * 1000);
  await act(async () => {
    jest.advanceTimersByTime(1000);
  });
};

beforeEach(() => {
  jest.useFakeTimers();
  jest.setSystemTime(new Date("2026-08-10T10:00:00Z"));
});

afterEach(() => jest.useRealTimers());

describe("waiting to ask for another code", () => {
  it("locks the resend behind a countdown at first", async () => {
    const view = await render(<VerifyScreen />);

    expect(view.queryByText("resend_in")).not.toBeNull();
    expect(view.queryByText("1:00")).not.toBeNull();
    expect(view.queryByText("action_resend")).toBeNull();
  });

  it("keeps ticking second by second while the screen is open", async () => {
    const view = await render(<VerifyScreen />);

    await passes(1);
    expect(view.queryByText("0:59")).not.toBeNull();

    await passes(1);
    expect(view.queryByText("0:58")).not.toBeNull();

    await passes(1);
    expect(view.queryByText("0:57")).not.toBeNull();
  });

  it("offers the resend once the wait is over", async () => {
    const view = await render(<VerifyScreen />);

    await passes(COOLDOWN_SECONDS);

    expect(view.queryByText("action_resend")).not.toBeNull();
    expect(view.queryByText("resend_in")).toBeNull();
  });

  it("is over on return from the Messages app, however long the tab was frozen", async () => {
    const view = await render(<VerifyScreen />);

    await passes(COOLDOWN_SECONDS + 5);

    expect(view.queryByText("action_resend")).not.toBeNull();
  });

  it("shows the true remainder after a trip away, not one second less", async () => {
    const view = await render(<VerifyScreen />);

    await passes(20);

    expect(view.queryByText("0:40")).not.toBeNull();
  });
});
