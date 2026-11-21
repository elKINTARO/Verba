import { act, fireEvent, render } from "@testing-library/react-native";
import React from "react";

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

const mockApiFetch = jest.fn();
jest.mock("@/services/api", () => ({
  ...jest.requireActual("@/services/api"),
  apiFetch: (...args: unknown[]) => mockApiFetch(...args),
}));

import { Composer } from "@/components/Composer";
import { PREVIEW_PAUSE_MS } from "@/hooks/useTranslationPreview";

const PREVIEW = { chatId: "chat-1", partnerName: "Marcus" };

function renderComposer(props: Partial<React.ComponentProps<typeof Composer>> = {}) {
  return render(
    <Composer onSend={jest.fn(() => true)} onTyping={jest.fn()} bottomInset={0} {...props} />,
  );
}

async function typeAndPause(view: Awaited<ReturnType<typeof render>>, text: string) {
  await fireEvent.changeText(view.getByPlaceholderText("Повідомлення"), text);
  await act(async () => {
    jest.advanceTimersByTime(PREVIEW_PAUSE_MS);
  });
}

beforeEach(() => {
  jest.useFakeTimers();
  mockApiFetch.mockReset();
  mockApiFetch.mockResolvedValue({ target_lang: "en", translated_text: "Hello there" });
});

afterEach(() => jest.useRealTimers());

it("shows what the partner will read once typing pauses", async () => {
  const view = await renderComposer({ preview: PREVIEW });

  await typeAndPause(view, "Привіт");

  expect(mockApiFetch).toHaveBeenCalledWith("/chats/chat-1/translation-preview", {
    method: "POST",
    body: { text: "Привіт" },
    auth: true,
  });
  expect(view.getByTestId("translation-preview")).toBeTruthy();
  expect(view.getByText("Hello there")).toBeTruthy();
});

it("does not ask while the person is still typing", async () => {
  const view = await renderComposer({ preview: PREVIEW });

  await fireEvent.changeText(view.getByPlaceholderText("Повідомлення"), "Прив");
  await act(async () => {
    jest.advanceTimersByTime(PREVIEW_PAUSE_MS / 2);
  });

  expect(mockApiFetch).not.toHaveBeenCalled();
});

it("keeps the strip while typing on, with dots instead of the old translation", async () => {
  const view = await renderComposer({ preview: PREVIEW });
  await typeAndPause(view, "Привіт");

  await fireEvent.changeText(view.getByPlaceholderText("Повідомлення"), "Привіт, Марку");

  expect(view.getByTestId("translation-preview")).toBeTruthy();
  expect(view.getByTestId("translation-preview-typing", { includeHiddenElements: true })).toBeTruthy();
  expect(view.queryByText("Hello there")).toBeNull();
});

it("swaps the dots for the new translation once typing pauses again", async () => {
  const view = await renderComposer({ preview: PREVIEW });
  await typeAndPause(view, "Привіт");
  mockApiFetch.mockResolvedValue({ target_lang: "en", translated_text: "Hello, Mark" });

  await typeAndPause(view, "Привіт, Марку");

  expect(view.queryByTestId("translation-preview-typing", { includeHiddenElements: true })).toBeNull();
  expect(view.getByText("Hello, Mark")).toBeTruthy();
});

it("shows no dots before the first preview, when it is not yet known there is one", async () => {
  const view = await renderComposer({ preview: PREVIEW });

  await fireEvent.changeText(view.getByPlaceholderText("Повідомлення"), "Привіт");

  expect(view.queryByTestId("translation-preview")).toBeNull();
});

it("drops the strip once the text is cleared", async () => {
  const view = await renderComposer({ preview: PREVIEW });
  await typeAndPause(view, "Привіт");

  await fireEvent.changeText(view.getByPlaceholderText("Повідомлення"), "");

  expect(view.queryByTestId("translation-preview")).toBeNull();
});

it("shows nothing when the server has nothing to preview", async () => {
  mockApiFetch.mockResolvedValue({ target_lang: null, translated_text: null });
  const view = await renderComposer({ preview: PREVIEW });

  await typeAndPause(view, "Привіт");

  expect(view.queryByTestId("translation-preview")).toBeNull();
});

it("never asks in a chat with nobody to preview for", async () => {
  const view = await renderComposer();

  await typeAndPause(view, "Привіт");

  expect(mockApiFetch).not.toHaveBeenCalled();
});

it("keeps quiet when the preview request fails", async () => {
  mockApiFetch.mockRejectedValue(new Error("down"));
  const view = await renderComposer({ preview: PREVIEW });

  await typeAndPause(view, "Привіт");

  expect(view.queryByTestId("translation-preview")).toBeNull();
});
