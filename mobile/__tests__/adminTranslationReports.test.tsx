import { fireEvent, render } from "@testing-library/react-native";
import React from "react";

import type { TranslationReport } from "@/types/admin";

const REPORT: TranslationReport = {
  id: "r1",
  source_lang: "uk",
  target_lang: "en",
  style: "business",
  original_text: "Договір підписано",
  translated_text: "The contract is signed",
  comment: "Не той тон",
  created_at: "2026-09-25T09:41:00Z",
  reviewed_at: null,
};

let mockQueues: Record<string, TranslationReport[]> = { new: [REPORT], reviewed: [] };
let mockMe: unknown = { id: "me", reading_language: "uk", is_admin: true };
const mockReview = jest.fn();
const mockAsked: string[] = [];

jest.mock("expo-router", () => ({
  useRouter: () => ({ push: jest.fn(), replace: jest.fn(), canGoBack: () => true }),
  Redirect: ({ href }: { href: string }) =>
    require("react").createElement(
      require("react-native").Text,
      { testID: "redirect" },
      String(href),
    ),
}));

jest.mock("@/hooks/useAdmin", () => ({
  useTranslationReports: (status: "new" | "reviewed") => {
    mockAsked.push(status);
    return { data: mockQueues[status], isLoading: false, error: null };
  },
  useReviewTranslationReport: () => ({ mutate: mockReview, error: null }),
}));

jest.mock("@/hooks/useAuth", () => ({ useSession: () => ({ data: mockMe }) }));

import TranslationReportsScreen, { pairLabel, reportedOn } from "@/app/admin/translation-reports";

beforeEach(() => {
  mockQueues = { new: [REPORT], reviewed: [] };
  mockMe = { id: "me", reading_language: "uk", is_admin: true };
  mockReview.mockClear();
  mockAsked.length = 0;
});

it("names the pair in the language the administrator reads", () => {
  expect(pairLabel(REPORT, "uk")).toBe("українська → англійська");
});

it("says when the report arrived, not only on which day", () => {
  expect(reportedOn(REPORT.created_at, "uk")).toMatch(/\d{2}\.\d{2}/);
  expect(reportedOn(REPORT.created_at, "uk")).toMatch(/\d{2}:\d{2}/);
});

it("shows both texts, the comment and the style the message was sent in", async () => {
  const view = await render(<TranslationReportsScreen />);

  expect(view.queryByText("Договір підписано")).not.toBeNull();
  expect(view.queryByText("The contract is signed")).not.toBeNull();
  expect(view.queryByText("Не той тон")).not.toBeNull();
  expect(view.queryByText("Офіційний")).not.toBeNull();
});

it("opens on the queue that still needs reading", async () => {
  await render(<TranslationReportsScreen />);

  expect(mockAsked).toContain("new");
  expect(mockAsked).not.toContain("reviewed");
});

it("marks a report read, which is what takes it off the queue", async () => {
  const view = await render(<TranslationReportsScreen />);

  await fireEvent.press(view.getByTestId("review-r1"));

  expect(mockReview).toHaveBeenCalledWith("r1");
});

it("offers nothing to press on a report somebody has already read", async () => {
  mockQueues = { new: [], reviewed: [{ ...REPORT, reviewed_at: "2026-09-25T10:00:00Z" }] };
  const view = await render(<TranslationReportsScreen />);

  await fireEvent.press(view.getByTestId("reports-tab-reviewed"));

  expect(view.queryByTestId("report-r1")).not.toBeNull();
  expect(view.queryByTestId("review-r1")).toBeNull();
});

it("says so plainly when nobody has complained", async () => {
  mockQueues = { new: [], reviewed: [] };
  const view = await render(<TranslationReportsScreen />);

  expect(view.queryByTestId("reports-empty")).not.toBeNull();
});

it("sends anyone who is not an administrator back to settings", async () => {
  mockMe = { id: "me", reading_language: "uk", is_admin: false };

  const view = await render(<TranslationReportsScreen />);

  expect(view.getByTestId("redirect").props.children).toBe("/(app)/settings");
});
