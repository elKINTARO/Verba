const mockFetch = jest.fn(async (_path: string, _options?: { method?: string; body?: unknown; auth?: boolean }) => null);
jest.mock("@/services/api", () => ({
  apiFetch: (path: string, options?: { method?: string; body?: unknown; auth?: boolean }) =>
    mockFetch(path, options),
}));

import { contentReportsService, REPORT_REASONS } from "@/services/contentReports";

beforeEach(() => mockFetch.mockClear());

it("sends the reason and comment to the chat and message it is about, signed in", () => {
  contentReportsService.report("c1", "m1", "threat", "Пише щодня");

  expect(mockFetch).toHaveBeenCalledWith("/chats/c1/messages/m1/report-content", {
    method: "POST",
    body: { reason: "threat", comment: "Пише щодня" },
    auth: true,
  });
});

it("offers the six reasons the server knows, in the order the plan lists them", () => {
  expect(REPORT_REASONS).toEqual(["spam", "harassment", "threat", "hate", "sexual", "other"]);
});
