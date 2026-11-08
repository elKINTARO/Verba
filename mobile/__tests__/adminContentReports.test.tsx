import { fireEvent, render } from "@testing-library/react-native";
import React from "react";
import { Alert, Linking } from "react-native";

import { ApiError } from "@/services/api";
import type { ContentReport } from "@/types/admin";

const LINE = {
  sender: "Pierre",
  sent_at: "2026-10-01T09:00:00Z",
  source_lang: "uk",
  original_text: "Привіт",
  translated_text: "Hello",
};

const REPORT: ContentReport = {
  id: "r1",
  reason: "harassment",
  comment: "Пише так щодня",
  status: "open",
  reporter_name: "Olena",
  reported_name: "Pierre",
  author_banned: false,
  can_unban: false,
  message: { ...LINE, original_text: "Ти ніхто", translated_text: "You are nobody" },
  context: [LINE, { ...LINE, original_text: "Друге" }],
  attachment: null,
  file_available: false,
  created_at: "2026-10-01T09:05:00Z",
  reviewed_at: null,
};

let mockQueues: Record<string, ContentReport[]> = { new: [REPORT], reviewed: [] };
let mockMe: unknown = { id: "me", reading_language: "uk", is_admin: true };
let mockActError: unknown = null;
const mockAct = jest.fn();
const mockActReset = jest.fn();
const mockFileReset = jest.fn();
const mockFile = jest.fn();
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
  useContentReports: (status: "new" | "reviewed") => {
    mockAsked.push(status);
    return { data: mockQueues[status], isLoading: false, error: null };
  },
  useActOnContentReport: () => ({
    mutate: mockAct,
    reset: mockActReset,
    isPending: false,
    error: mockActError,
  }),
  useContentReportFile: () => ({
    mutate: mockFile,
    reset: mockFileReset,
    isPending: false,
    error: null,
  }),
}));

jest.mock("@/hooks/useAuth", () => ({ useSession: () => ({ data: mockMe }) }));

import ContentReportsScreen from "@/app/admin/content-reports";

let alert: jest.SpyInstance;

beforeEach(() => {
  mockQueues = { new: [REPORT], reviewed: [] };
  mockMe = { id: "me", reading_language: "uk", is_admin: true };
  mockActError = null;
  mockAct.mockClear();
  mockActReset.mockClear();
  mockFileReset.mockClear();
  mockFile.mockClear();
  mockAsked.length = 0;
  alert = jest.spyOn(Alert, "alert").mockImplementation(() => {});
});

afterEach(() => alert.mockRestore());

it("opens on the queue that still needs reading", async () => {
  await render(<ContentReportsScreen />);

  expect(mockAsked).toContain("new");
  expect(mockAsked).not.toContain("reviewed");
});

it("shows the reason, who reported whom, and the comment", async () => {
  const view = await render(<ContentReportsScreen />);

  expect(view.queryByText("Образи або цькування")).not.toBeNull();
  expect(view.queryByText("Olena → Pierre")).not.toBeNull();
  expect(view.queryByText("Пише так щодня")).not.toBeNull();
});

it("shows the message with its translation, after the messages that came before it", async () => {
  const view = await render(<ContentReportsScreen />);

  const before = view.getAllByTestId("context-line");
  expect(before).toHaveLength(2);
  expect(view.getByTestId("reported-message")).toHaveTextContent(/Ти ніхто/);
  expect(view.getByTestId("reported-message")).toHaveTextContent(/You are nobody/);
  expect(before[0]).toHaveTextContent(/Hello/);
});

it("closes a report without consequences", async () => {
  const view = await render(<ContentReportsScreen />);

  await fireEvent.press(view.getByTestId("content-dismiss-r1"));

  expect(mockAct).toHaveBeenCalledWith({ reportId: "r1", action: "dismiss" });
});

it("deletes the message on one press", async () => {
  const view = await render(<ContentReportsScreen />);

  await fireEvent.press(view.getByTestId("content-remove-r1"));

  expect(mockAct).toHaveBeenCalledWith({ reportId: "r1", action: "remove" });
});

it("asks before banning, naming the person, and bans nobody if the answer is no", async () => {
  const view = await render(<ContentReportsScreen />);

  await fireEvent.press(view.getByTestId("content-ban-r1"));

  expect(alert.mock.calls.at(-1)?.[0]).toContain("Pierre");
  expect(mockAct).not.toHaveBeenCalled();
});

it("bans once the question is answered yes", async () => {
  const view = await render(<ContentReportsScreen />);

  await fireEvent.press(view.getByTestId("content-ban-r1"));
  const buttons = alert.mock.calls.at(-1)?.[2] as { text: string; onPress?: () => void }[];
  buttons.find((button) => button.text === "Забанити автора")?.onPress?.();

  expect(mockAct).toHaveBeenCalledWith({ reportId: "r1", action: "ban" });
});

it("offers the file only when there is one to open", async () => {
  const view = await render(<ContentReportsScreen />);
  expect(view.queryByTestId("content-file-r1")).toBeNull();
});

it("opens the file through the report when it is still there", async () => {
  mockQueues = {
    new: [{ ...REPORT, attachment: { kind: "file", file_name: "threat.pdf" }, file_available: true }],
    reviewed: [],
  };
  const open = jest.spyOn(Linking, "openURL").mockResolvedValue(true);
  mockFile.mockImplementation((_id: string, options: { onSuccess: (r: { url: string }) => void }) =>
    options.onSuccess({ url: "https://files.example/threat.pdf" }),
  );
  const view = await render(<ContentReportsScreen />);

  await fireEvent.press(view.getByTestId("content-file-r1"));

  expect(mockFile.mock.calls[0][0]).toBe("r1");
  expect(open).toHaveBeenCalledWith("https://files.example/threat.pdf");
  open.mockRestore();
});

it("offers no file once the message is gone, even though the report remembers it", async () => {
  mockQueues = {
    new: [{ ...REPORT, attachment: { kind: "file", file_name: "threat.pdf" }, file_available: false }],
    reviewed: [],
  };
  const view = await render(<ContentReportsScreen />);

  expect(view.queryByTestId("content-file-r1")).toBeNull();
});

describe("the dealt-with tab", () => {
  const DONE = { ...REPORT, status: "banned" as const, reviewed_at: "2026-10-02T10:00:00Z" };

  it("shows what was decided and offers none of the three actions", async () => {
    mockQueues = { new: [], reviewed: [DONE] };
    const view = await render(<ContentReportsScreen />);

    await fireEvent.press(view.getByTestId("content-tab-reviewed"));

    expect(view.queryByText("Автора забанено")).not.toBeNull();
    expect(view.queryByTestId("content-dismiss-r1")).toBeNull();
    expect(view.queryByTestId("content-remove-r1")).toBeNull();
    expect(view.queryByTestId("content-ban-r1")).toBeNull();
  });

  it("lifts the ban from the report that holds it", async () => {
    mockQueues = { new: [], reviewed: [{ ...DONE, can_unban: true }] };
    const view = await render(<ContentReportsScreen />);

    await fireEvent.press(view.getByTestId("content-tab-reviewed"));
    await fireEvent.press(view.getByTestId("content-unban-r1"));

    expect(mockAct).toHaveBeenCalledWith({ reportId: "r1", action: "unban" });
  });

  it("offers no unban on an older report, or on one that did not end in a ban", async () => {
    mockQueues = {
      new: [],
      reviewed: [DONE, { ...DONE, id: "r2", status: "dismissed" as const }],
    };
    const view = await render(<ContentReportsScreen />);

    await fireEvent.press(view.getByTestId("content-tab-reviewed"));

    expect(view.queryByTestId("content-unban-r1")).toBeNull();
    expect(view.queryByTestId("content-unban-r2")).toBeNull();
  });
});

it("says so when an action did not go through", async () => {
  mockActError = new Error("down");
  const view = await render(<ContentReportsScreen />);

  expect(view.queryByTestId("content-error")).not.toBeNull();
});

it("says there is nothing when nobody has complained", async () => {
  mockQueues = { new: [], reviewed: [] };
  const view = await render(<ContentReportsScreen />);

  expect(view.queryByTestId("content-empty")).not.toBeNull();
});

it("sends anyone who is not an administrator back to settings", async () => {
  mockMe = { id: "me", reading_language: "uk", is_admin: false };
  const view = await render(<ContentReportsScreen />);

  expect(view.queryByTestId("redirect")).not.toBeNull();
});

it("says what is likely wrong when the report was already dealt with, not a generic failure", async () => {
  mockActError = new ApiError(409, "conflict", "x");
  const view = await render(<ContentReportsScreen />);

  expect(view.getByTestId("content-error")).toHaveTextContent(/вже розглянули/);
});

it("keeps the generic message for other failures", async () => {
  mockActError = new ApiError(500, "error", "x");
  const view = await render(<ContentReportsScreen />);

  expect(view.getByTestId("content-error")).not.toHaveTextContent(/вже розглянули/);
});

it("forgets the last failure when I move to the other tab", async () => {
  const view = await render(<ContentReportsScreen />);

  await fireEvent.press(view.getByTestId("content-tab-reviewed"));

  expect(mockActReset).toHaveBeenCalled();
  expect(mockFileReset).toHaveBeenCalled();
});

it("does not offer to ban someone who is already banned, but still offers the other two", async () => {
  mockQueues = { new: [{ ...REPORT, author_banned: true }], reviewed: [] };
  const view = await render(<ContentReportsScreen />);

  expect(view.queryByTestId("content-ban-r1")).toBeNull();
  expect(view.queryByTestId("content-dismiss-r1")).not.toBeNull();
  expect(view.queryByTestId("content-remove-r1")).not.toBeNull();
});
