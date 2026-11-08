import { render } from "@testing-library/react-native";
import React from "react";

import { ApiError } from "@/services/api";
import type { AdminUsage } from "@/types/admin";

const EMPTY: AdminUsage = {
  since: "2026-08-17",
  translations: 0,
  documents: 0,
  cached: 0,
  input_tokens: 0,
  output_tokens: 0,
  cost_usd: 0,
  saved_usd: 0,
  unpriced_translations: 0,
  models: [],
  daily: [
    { day: "2026-08-17", translations: 0, cost_usd: 0 },
    { day: "2026-08-18", translations: 0, cost_usd: 0 },
    { day: "2026-08-19", translations: 0, cost_usd: 0 },
  ],
};

const BUSY: AdminUsage = {
  ...EMPTY,
  translations: 1200,
  cached: 300,
  input_tokens: 1234567,
  output_tokens: 89012,
  cost_usd: 4.2,
  saved_usd: 1.05,
  unpriced_translations: 7,
  models: [
    {
      model: "claude-sonnet-5",
      translations: 200,
      cached: 0,
      input_tokens: 1000,
      output_tokens: 100,
      cost_usd: 3.2,
    },
    {
      model: "gemini-3.1-flash-lite",
      translations: 7,
      cached: 0,
      input_tokens: 10,
      output_tokens: 1,
      cost_usd: null,
    },
  ],
  daily: [
    { day: "2026-08-17", translations: 100, cost_usd: 3.0 },
    { day: "2026-08-18", translations: 0, cost_usd: 0 },
    { day: "2026-08-19", translations: 5, cost_usd: 0.001 },
  ],
};

let mockUsage: { data?: AdminUsage; isLoading: boolean; error: unknown } = {
  data: EMPTY,
  isLoading: false,
  error: null,
};
let mockMe: unknown = { id: "me", reading_language: "uk", is_admin: true };

jest.mock("expo-router", () => ({
  useRouter: () => ({ push: jest.fn(), replace: jest.fn(), canGoBack: () => true }),
  Redirect: ({ href }: { href: string }) =>
    require("react").createElement(
      require("react-native").Text,
      { testID: "redirect" },
      String(href),
    ),
}));

jest.mock("@/hooks/useAdmin", () => ({ useAdminUsage: () => mockUsage }));

jest.mock("@/hooks/useAuth", () => ({ useSession: () => ({ data: mockMe }) }));

import AdminUsageScreen, {
  barPercent,
  cachePercent,
  formatCount,
  formatUsd,
  isFreeDay,
  shortDay,
} from "@/app/admin/usage";
import { STRINGS, UI_LANGS } from "@/i18n/strings";

beforeEach(() => {
  mockUsage = { data: EMPTY, isLoading: false, error: null };
  mockMe = { id: "me", reading_language: "uk", is_admin: true };
});

describe("drawing a bar out of a View", () => {
  it("scales against the busiest day", () => {
    expect(barPercent(3, 3)).toBe(100);
    expect(barPercent(1.5, 3)).toBe(50);
  });

  it("leaves a day that cost nothing at nothing", () => {
    expect(barPercent(0, 3)).toBe(0);
  });

  it("still shows a sliver for a day that cost almost nothing", () => {
    expect(barPercent(0.001, 3)).toBe(2);
  });

  it("draws nothing at all when there is no busiest day to scale against", () => {
    expect(barPercent(0, 0)).toBe(0);
  });

  it("tells a day that was busy and free from a day when nothing happened", () => {
    expect(isFreeDay({ day: "2026-08-17", translations: 40, cost_usd: 0 })).toBe(true);
    expect(isFreeDay({ day: "2026-08-17", translations: 0, cost_usd: 0 })).toBe(false);
    expect(isFreeDay({ day: "2026-08-17", translations: 40, cost_usd: 3 })).toBe(false);
  });
});

describe("reading the numbers", () => {
  it("writes money the way money is written", () => {
    expect(formatUsd(4.2)).toBe("$4.20");
    expect(formatUsd(0)).toBe("$0.00");
  });

  it("does not round a real cost down to free", () => {
    expect(formatUsd(0.004)).toBe("<$0.01");
    expect(formatUsd(0.005)).toBe("$0.01");
  });

  it("keeps the window in the caption and in the code from drifting apart", () => {
    const { ADMIN_USAGE_DAYS } = jest.requireActual("@/hooks/useAdmin");

    expect(ADMIN_USAGE_DAYS).toBe(30);
    for (const lang of UI_LANGS) expect(STRINGS.usage_estimate[lang]).toContain("30");
  });

  it("groups thousands so a token count can be read at a glance", () => {
    expect(formatCount(1234567)).toBe("1 234 567");
    expect(formatCount(12)).toBe("12");
  });

  it("says nothing came from the cache when nothing was translated", () => {
    expect(cachePercent(0, 0)).toBe(0);
    expect(cachePercent(300, 1200)).toBe(25);
  });

  it("puts the day before the month on the axis", () => {
    expect(shortDay("2026-08-19")).toBe("19.08");
  });
});

describe("the screen", () => {
  it("renders on an empty database, which is a normal state", async () => {
    const view = await render(<AdminUsageScreen />);

    expect(view.getByTestId("usage-total")).toHaveTextContent("$0.00");
    expect(view.getByTestId("usage-chart")).toBeTruthy();
  });

  it("shows the estimate, the cache share and what the cache saved", async () => {
    mockUsage = { data: BUSY, isLoading: false, error: null };

    const view = await render(<AdminUsageScreen />);

    expect(view.getByTestId("usage-total")).toHaveTextContent("$4.20");
    expect(view.queryByText("25%")).toBeTruthy();
    expect(view.queryByText("$1.05")).toBeTruthy();
  });

  it("names a model with no price instead of pricing it at zero", async () => {
    mockUsage = { data: BUSY, isLoading: false, error: null };

    const view = await render(<AdminUsageScreen />);

    expect(view.queryByText("gemini-3.1-flash-lite")).toBeTruthy();
    expect(view.queryAllByText(STRINGS.usage_unpriced.uk).length).toBe(2);
    expect(view.queryByText(/\$0\.00/)).toBeNull();
  });

  it("draws one bar per day, including the quiet ones", async () => {
    mockUsage = { data: BUSY, isLoading: false, error: null };

    const view = await render(<AdminUsageScreen />);

    expect(view.getAllByTestId("usage-bar")).toHaveLength(BUSY.daily.length);
  });

  it("puts the day's own numbers where a screen reader can reach them", async () => {
    mockUsage = { data: BUSY, isLoading: false, error: null };

    const view = await render(<AdminUsageScreen />);
    const [first] = view.getAllByTestId("usage-bar");

    expect(first.props.accessibilityLabel).toContain("2026-08-17");
    expect(first.props.accessibilityLabel).toContain("100");
    expect(first.props.accessibilityLabel).toContain("$3.00");
  });

  it("says so when the numbers could not be loaded", async () => {
    mockUsage = { data: undefined, isLoading: false, error: new ApiError(500, "e", "boom") };

    const view = await render(<AdminUsageScreen />);

    expect(view.getByTestId("usage-error")).toBeTruthy();
    expect(view.queryByTestId("usage-total")).toBeNull();
  });

  it("calls the money an estimate, never a bill", async () => {
    const view = await render(<AdminUsageScreen />);

    expect(view.queryByText(STRINGS.usage_disclaimer.uk)).toBeTruthy();
  });

  it("sends somebody who is not an administrator back", async () => {
    mockMe = { id: "u2", reading_language: "uk", is_admin: false };

    const view = await render(<AdminUsageScreen />);

    expect(view.queryByTestId("redirect")).toHaveTextContent("/(app)/settings");
  });
});

describe("documents on the usage screen", () => {
  it("shows how many of the translations were whole documents", async () => {
    mockUsage = { data: { ...BUSY, documents: 42 }, isLoading: false, error: null };

    const view = await render(<AdminUsageScreen />);

    expect(view.queryByText("З них документів")).toBeTruthy();
    expect(view.queryByText("42")).toBeTruthy();
  });

  it("stays out of the way when nobody has translated a document", async () => {
    mockUsage = { data: BUSY, isLoading: false, error: null };

    const view = await render(<AdminUsageScreen />);

    expect(view.queryByText("З них документів")).toBeNull();
  });
});
