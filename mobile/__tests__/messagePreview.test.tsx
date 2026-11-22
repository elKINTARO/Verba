import { render } from "@testing-library/react-native";
import React from "react";

jest.mock("@/hooks/usePresence", () => ({ useIsOnline: () => false }));
jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

import { ChatListRow } from "@/components/ChatListRow";
import { lastMessageText, previewText } from "@/components/messagePreview";
import { quoteIndex, resolveQuote, type QuotableMessage } from "@/components/replyQuote";
import type { Attachment } from "@/types/attachment";
import type { Chat, LastMessage } from "@/types/chat";

const t = (key: string) =>
  ({ attach_photo: "Фото", message_deleted: "Повідомлення видалено" })[key] ?? key;

const photo: Attachment = {
  id: "att-1",
  kind: "image",
  file_name: "IMG_0042.jpg",
  content_type: "image/jpeg",
  size_bytes: 812_000,
  width: 1600,
  height: 1200,
};

const doc: Attachment = {
  id: "att-2",
  kind: "file",
  file_name: "Звіт за квартал.pdf",
  content_type: "application/pdf",
  size_bytes: 2_411_724,
  width: null,
  height: null,
};

describe("the line that stands in for a message", () => {
  it("says what a photo without a caption is, rather than nothing at all", () => {
    expect(previewText({ text: "", attachment: photo }, t)).toBe("📷 Фото");
  });

  it("names the document, because the name is the half that tells you anything", () => {
    expect(previewText({ text: "", attachment: doc }, t)).toBe("📎 Звіт за квартал.pdf");
  });

  it("shows a recording as a microphone and its length, which reads the same in every language", () => {
    const voice: Attachment = {
      id: "att-voice",
      kind: "audio",
      file_name: "voice.m4a",
      content_type: "audio/mp4",
      size_bytes: 48_000,
      duration_ms: 23_400,
    };

    expect(previewText({ text: "", attachment: voice }, t)).toBe("🎤 0:23");
    expect(previewText({ text: "", attachment: { ...voice, duration_ms: 125_000 } }, t)).toBe(
      "🎤 2:05",
    );
  });

  it("prefers the caption when there is one — the picture is visible anyway", () => {
    expect(previewText({ text: "ось графік", attachment: photo }, t)).toBe("ось графік");
  });

  it("says a deleted message is deleted instead of leaving an empty row", () => {
    expect(previewText({ text: "", attachment: null, deleted: true }, t)).toBe(
      "Повідомлення видалено",
    );
  });

  it("does not describe a file that is gone with the message it hung on", () => {
    expect(previewText({ text: "", attachment: photo, deleted: true }, t)).toBe(
      "Повідомлення видалено",
    );
  });

  it("stays empty when there is genuinely nothing", () => {
    expect(previewText({ text: "" }, t)).toBe("");
  });
});

describe("the chat list", () => {
  const chatWith = (last: LastMessage): Chat => ({
    id: "c1",
    type: "direct",
    title: null,
    participants: [],
    realtime_translation_enabled: true,
    last_message: last,
    unread_count: 0,
    style_preference: "auto",
    pinned: false,
    archived: false,
    created_at: "2026-08-21T09:00:00Z",
  });

  const lastMessage = (over: Partial<LastMessage>): LastMessage => ({
    id: "m1",
    sender_id: "partner",
    original_text: "",
    created_at: "2026-08-21T09:15:00Z",
    deleted_at: null,
    ...over,
  });

  it("shows a photo as a photo, not as a blank line", async () => {
    const view = await render(
      <ChatListRow
        chat={chatWith(lastMessage({ attachment: photo }))}
        title="Pierre"
        onPress={jest.fn()}
      />,
    );

    expect(view.getByText("📷 Фото")).toBeTruthy();
  });

  it("previews someone else's message in the reader's language", async () => {
    const view = await render(
      <ChatListRow
        chat={chatWith(lastMessage({ original_text: "Bonjour", translated_text: "Добрий день" }))}
        title="Pierre"
        onPress={jest.fn()}
      />,
    );

    expect(view.getByText("Добрий день")).toBeTruthy();
    expect(view.queryByText("Bonjour")).toBeNull();
  });

  it("tags a translated preview with the language it was written in", async () => {
    const view = await render(
      <ChatListRow
        chat={chatWith(
          lastMessage({ original_text: "Bonjour", translated_text: "Добрий день", source_lang: "fr" }),
        )}
        title="Pierre"
        onPress={jest.fn()}
      />,
    );

    expect(view.getByTestId("preview-globe").props.children).toBe("FR");
  });

  it("marks a translated preview with a globe and an original one without", async () => {
    const translated = await render(
      <ChatListRow
        chat={chatWith(lastMessage({ original_text: "Bonjour", translated_text: "Добрий день" }))}
        title="Pierre"
        onPress={jest.fn()}
      />,
    );
    const original = await render(
      <ChatListRow
        chat={chatWith(lastMessage({ original_text: "Bonjour", translated_text: null }))}
        title="Pierre"
        onPress={jest.fn()}
      />,
    );

    expect(translated.queryByTestId("preview-globe")).not.toBeNull();
    expect(original.queryByTestId("preview-globe")).toBeNull();
  });

  it("shows the original while the translation is still on its way", async () => {
    const view = await render(
      <ChatListRow
        chat={chatWith(lastMessage({ original_text: "Bonjour", translated_text: null }))}
        title="Pierre"
        onPress={jest.fn()}
      />,
    );

    expect(view.getByText("Bonjour")).toBeTruthy();
  });

  it("keeps the original where the reader asked for originals", () => {
    const last = lastMessage({ original_text: "Bonjour", translated_text: "Добрий день" });

    expect(
      lastMessageText(last, { realtime_translation_enabled: false }, { id: "me" }),
    ).toBe("Bonjour");
    expect(
      lastMessageText(
        last,
        { realtime_translation_enabled: true },
        { id: "me", realtime_translation_enabled: false },
      ),
    ).toBe("Bonjour");
  });

  it("shows my own message as I wrote it", () => {
    const mine = lastMessage({ sender_id: "me", original_text: "Привіт", translated_text: "Salut" });

    expect(lastMessageText(mine, { realtime_translation_enabled: true }, { id: "me" })).toBe(
      "Привіт",
    );
  });

  it("shows the name of a document", async () => {
    const view = await render(
      <ChatListRow
        chat={chatWith(lastMessage({ attachment: doc }))}
        title="Pierre"
        onPress={jest.fn()}
      />,
    );

    expect(view.getByText("📎 Звіт за квартал.pdf")).toBeTruthy();
  });
});

describe("a reply to a message with no words", () => {
  const quotable = (over: Partial<QuotableMessage>): QuotableMessage => ({
    id: "m1",
    sender_id: "partner",
    original_text: "",
    translated_text: null,
    deleted_at: null,
    ...over,
  });

  it("hands the file up so the screen can say what was quoted", () => {
    const quote = resolveQuote("m1", quoteIndex([quotable({ attachment: photo })]), {
      myId: "me",
    });

    expect(quote).toMatchObject({ kind: "text", text: "", attachment: photo });
    expect(previewText({ text: "", attachment: photo }, t)).toBe("📷 Фото");
  });

  it("keeps saying nothing about a file on a quote that has none", () => {
    const quote = resolveQuote("m1", quoteIndex([quotable({ original_text: "текст" })]), {
      myId: "me",
    });

    expect(quote).toMatchObject({ kind: "text", text: "текст" });
    expect((quote as { attachment?: Attachment | null }).attachment).toBeUndefined();
  });
});

describe("a group in the chat list", () => {
  const group = (senderId: string, extra: Partial<LastMessage> = {}): Chat => ({
    id: "g1",
    type: "group",
    title: "Склад",
    participants: [
      { id: "me", display_name: "Me", reading_language: "uk", avatar_url: null },
      { id: "olena", display_name: "Olena Kovalenko", reading_language: "uk", avatar_url: null },
    ],
    realtime_translation_enabled: true,
    last_message: {
      id: "m1",
      sender_id: senderId,
      original_text: "Палети приїхали",
      created_at: "2026-08-21T09:00:00Z",
      deleted_at: null,
      ...extra,
    },
    unread_count: 0,
    style_preference: "auto",
    pinned: false,
    archived: false,
    created_at: "2026-08-21T09:00:00Z",
  });

  it("says who wrote the last message", async () => {
    const view = await render(<ChatListRow chat={group("olena")} title="Склад" onPress={() => {}} />);

    expect(view.getByText("Olena Kovalenko:", { exact: false })).toBeTruthy();
    expect(view.getByText("Палети приїхали", { exact: false })).toBeTruthy();
  });

  it("uses the name the reader gave that person", async () => {
    const view = await render(
      <ChatListRow
        chat={group("olena")}
        title="Склад"
        onPress={() => {}}
        aliases={new Map([["olena", "Олена склад"]])}
      />,
    );

    expect(view.getByText("Олена склад:", { exact: false })).toBeTruthy();
  });

  it("says it was the reader themselves", async () => {
    const view = await render(<ChatListRow chat={group("me")} title="Склад" onPress={() => {}} />);

    expect(view.getByText("Ви:", { exact: false })).toBeTruthy();
  });

  it("puts no name on a deleted message", async () => {
    const view = await render(
      <ChatListRow
        chat={group("olena", { deleted_at: "2026-08-21T09:01:00Z" })}
        title="Склад"
        onPress={() => {}}
      />,
    );

    expect(view.queryByText("Olena Kovalenko:", { exact: false })).toBeNull();
  });

  it("dates an older chat the reader's way, not the phone's", async () => {
    const view = await render(<ChatListRow chat={group("olena")} title="Склад" onPress={() => {}} />);

    expect(view.getByText("21.08")).toBeTruthy();
  });

  it("caps the unread count so a busy group does not stretch the row", async () => {
    const busy = await render(
      <ChatListRow chat={{ ...group("olena"), unread_count: 240 }} title="Склад" onPress={() => {}} />,
    );
    expect(busy.getByText("99+")).toBeTruthy();

    const exact = await render(
      <ChatListRow chat={{ ...group("olena"), unread_count: 99 }} title="Склад" onPress={() => {}} />,
    );
    expect(exact.getByText("99")).toBeTruthy();
  });

  it("names nobody in a one-to-one chat, where it is obvious", async () => {
    const chat = { ...group("olena"), type: "direct" };
    const view = await render(<ChatListRow chat={chat} title="Olena" onPress={() => {}} />);

    expect(view.queryByText("Olena Kovalenko:", { exact: false })).toBeNull();
  });
});
