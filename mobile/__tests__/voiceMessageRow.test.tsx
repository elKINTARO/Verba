import { render } from "@testing-library/react-native";
import React from "react";

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

jest.mock("@/i18n/useT", () => ({
  useT: () => (key: string) => key,
  useUiLang: () => "uk",
}));

import { MessageRow, type MessageRowActions } from "@/components/MessageRow";
import { canEdit } from "@/hooks/useMessages";
import type { Message } from "@/types/chat";

const actions: MessageRowActions = {
  openAttachment: jest.fn(),
  requestVoiceText: jest.fn(),
  translateDocument: jest.fn(),
  openDocumentTranslation: jest.fn(),
    showDocument: jest.fn(),
  openReaction: jest.fn(),
  openActions: jest.fn(),
  quickReact: jest.fn(),
  requestTranslation: jest.fn(),
};

function voice(overrides: Partial<Message> = {}): Message {
  return {
    id: "m1",
    chat_id: "c1",
    sender_id: "pierre",
    source_lang: "fr",
    original_text: "",
    style: "auto",
    reply_to_id: null,
    created_at: new Date().toISOString(),
    translated_text: null,
    deleted_at: null,
    attachment: {
      id: "att-v",
      kind: "audio",
      file_name: "voice.m4a",
      content_type: "audio/mp4",
      size_bytes: 48_000,
      duration_ms: 23_400,
    },
    ...overrides,
  };
}

async function show(message: Message, own = false) {
  return render(
    <MessageRow
      message={message}
      quoted={null}
      own={own}
      isGroup={false}
      myId="me"
      readingLanguage="uk"
      partnerLanguage="uk"
      preferOriginal={false}
      read={false}
      highlighted={false}
      nameOf={() => "Pierre"}
      onJump={jest.fn()}
      actions={actions}
    />,
  );
}

it("plays a recording in the bubble", async () => {
  const view = await show(voice());

  expect(view.queryByTestId("voice-player")).not.toBeNull();
});

it("offers no Translate link under a recording in another language", async () => {
  const view = await show(voice());

  expect(view.queryByText("action_translate")).toBeNull();
});

it("a recording cannot be edited, even by its speaker, inside the time window", () => {
  expect(canEdit(voice({ sender_id: "me" }), "me")).toBe(false);
});

it("a text message still can", () => {
  expect(canEdit(voice({ sender_id: "me", attachment: null, original_text: "привіт" }), "me")).toBe(
    true,
  );
});
