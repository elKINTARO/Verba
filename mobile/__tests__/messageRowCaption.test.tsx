import { render } from "@testing-library/react-native";
import React from "react";

import { MessageRow, type MessageRowActions } from "@/components/MessageRow";
import type { Message } from "@/types/chat";

jest.mock("@/i18n/useT", () => ({
  useT: () => (key: string) => key,
  useUiLang: () => "uk",
}));

const actions: MessageRowActions = {
  openAttachment: jest.fn(),
  translateDocument: jest.fn(),
  openDocumentTranslation: jest.fn(),
    showDocument: jest.fn(),
  openReaction: jest.fn(),
  openActions: jest.fn(),
  quickReact: jest.fn(),
  requestTranslation: jest.fn(),
  requestVoiceText: jest.fn(),
};

function mine(overrides: Partial<Message> = {}): Message {
  return {
    id: "m1",
    chat_id: "c1",
    sender_id: "me",
    source_lang: "uk",
    original_text: "Привіт",
    style: "auto",
    reply_to_id: null,
    created_at: "2026-07-21T10:00:00Z",
    translated_text: null,
    deleted_at: null,
    ...overrides,
  };
}

async function show(message: Message, partnerLanguage: string, isGroup = false) {
  return render(
    <MessageRow
      message={message}
      quoted={null}
      own
      isGroup={isGroup}
      myId="me"
      readingLanguage="uk"
      partnerLanguage={partnerLanguage}
      preferOriginal={false}
      read={false}
      highlighted={false}
      nameOf={() => "Pierre"}
      onJump={jest.fn()}
      actions={actions}
    />,
  );
}

it("points an arrow at the language the other person reads when it is not the one I wrote in", async () => {
  const view = await show(mine(), "fr");

  expect(view.getByText(/^→ /)).toBeTruthy();
});

it("says nothing when we read the same language", async () => {
  const view = await show(mine(), "uk");

  expect(view.queryByText(/^→ /)).toBeNull();
});

it("says nothing in a group", async () => {
  const view = await show(mine(), "fr", true);

  expect(view.queryByText(/^→ /)).toBeNull();
});

it("never claims a translation was made", async () => {
  const view = await show(mine(), "fr");

  expect(view.queryByText(/translated_label/)).toBeNull();
});
