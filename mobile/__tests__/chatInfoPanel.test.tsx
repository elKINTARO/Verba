import { fireEvent, render } from "@testing-library/react-native";
import React from "react";

const mockSetTranslation = jest.fn();
let mockChats: unknown[] = [];

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", reading_language: "uk" } }),
}));
jest.mock("@/hooks/useContacts", () => ({ useAliases: () => new Map() }));
jest.mock("@/hooks/useChats", () => ({
  useChats: () => ({ data: mockChats }),
  useSetChatTranslation: () => ({ mutate: mockSetTranslation }),
  chatTitle: (chat: { title?: string | null; participants: { id: string; display_name: string }[] }) =>
    chat.title ?? chat.participants.find((p) => p.id !== "me")!.display_name,
}));
jest.mock("@/i18n/useT", () => ({ useT: () => (key: string) => key, useUiLang: () => "uk" }));

import { ChatInfoPanel } from "@/components/ChatInfoPanel";

const direct = {
  id: "c1",
  type: "direct",
  title: null,
  realtime_translation_enabled: true,
  participants: [
    { id: "me", display_name: "Me", reading_language: "uk", avatar_url: null },
    { id: "m", display_name: "Marcus Weber", reading_language: "en", avatar_url: null, avatar_preset: 3 },
  ],
};

beforeEach(() => {
  mockSetTranslation.mockReset();
  mockChats = [direct];
});

it("names the person and the language they read", async () => {
  const view = await render(<ChatInfoPanel chatId="c1" />);

  expect(view.getByText("Marcus Weber")).toBeTruthy();
  expect(view.getByText("англійська")).toBeTruthy();
  expect(view.getByTestId("avatar-picture")).toBeTruthy();
});

it("switches translation for this chat alone", async () => {
  const view = await render(<ChatInfoPanel chatId="c1" />);

  await fireEvent.press(view.getByTestId("panel-translation"));

  expect(mockSetTranslation).toHaveBeenCalledWith(false);
});

it("draws nothing for a chat it does not know", async () => {
  const view = await render(<ChatInfoPanel chatId="gone" />);

  expect(view.queryByTestId("chat-info-panel")).toBeNull();
});
