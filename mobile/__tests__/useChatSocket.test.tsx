import { InfiniteQueryObserver, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react-native";
import React from "react";

import { SESSION_KEY } from "@/hooks/useAuth";
import { CHAT_LIST_COOLDOWN_MS, CHATS_KEY } from "@/hooks/useChats";
import { useChatSocket } from "@/hooks/useChatSocket";
import { MESSAGES_KEY, messagesKey } from "@/hooks/useMessages";
import { PRESENCE_KEY } from "@/hooks/usePresence";
import { notifyInApp } from "@/services/notifications";
import type { Message, MessagePage } from "@/types/chat";

const CHAT = "chat-1";
const ME = "user-me";
const OTHER = "user-other";

const listeners: ((frame: unknown) => void)[] = [];
const downListeners: (() => void)[] = [];

jest.mock("@/services/ws", () => ({
  chatSocket: {
    connect: jest.fn(),
    disconnect: jest.fn(),
    subscribe: jest.fn((fn) => {
      listeners.push(fn);
      return () => listeners.splice(listeners.indexOf(fn), 1);
    }),
    onReconnect: jest.fn(() => () => {}),
    onUnauthorized: jest.fn(() => () => {}),
    onDown: jest.fn((fn) => {
      downListeners.push(fn);
      return () => downListeners.splice(downListeners.indexOf(fn), 1);
    }),
    reconnectNow: jest.fn(),
  },
}));

jest.mock("@/services/token", () => ({
  getToken: jest.fn(async () => "a-token"),
  clearToken: jest.fn(async () => {}),
}));

jest.mock("@/services/notifications", () => ({
  ...jest.requireActual("@/services/notifications"),
  notifyInApp: jest.fn(async () => {}),
}));

function message(overrides: Partial<Message> = {}): Message {
  return {
    id: "msg-1",
    chat_id: CHAT,
    sender_id: OTHER,
    source_lang: "uk",
    original_text: "Привіт",
    style: "auto",
    reply_to_id: null,
    created_at: "2026-07-21T10:00:00Z",
    translated_text: null,
    translation_pending: true,
    deleted_at: null,
    ...overrides,
  };
}

let active: QueryClient | null = null;

async function setup(seed: Message[], readingLanguage = "fr") {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  active = queryClient;
  queryClient.setQueryData(SESSION_KEY, {
    id: ME,
    display_name: "Me",
    reading_language: readingLanguage,
  });
  queryClient.setQueryData(messagesKey(CHAT), {
    pages: [{ messages: seed, next_cursor: null }],
    pageParams: [null],
  });

  const hook = await renderHook(() => useChatSocket(), {
    wrapper: ({ children }: { children: React.ReactNode }) => (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    ),
  });

  await waitFor(() => expect(listeners.length).toBeGreaterThan(0));

  const emit = (frame: unknown) => listeners.forEach((fn) => fn(frame));
  const read = (id = "msg-1") =>
    (queryClient.getQueryData(messagesKey(CHAT)) as any).pages
      .flatMap((p: any) => p.messages)
      .find((m: Message) => m.id === id);

  return { emit, read, queryClient, unmount: hook.unmount };
}

beforeEach(() => {
  listeners.length = 0;
  downListeners.length = 0;
});

afterEach(() => {
  active?.clear();
  active?.unmount();
  active = null;
});

describe("reaction.update", () => {
  const frame = (reactions: unknown) => ({
    type: "reaction.update",
    payload: { chat_id: CHAT, message_id: "msg-1", reactions },
  });

  it("puts someone else's reaction onto the message", async () => {
    const { emit, read } = await setup([message()]);

    emit(frame([{ emoji: "👍", user_ids: [OTHER] }]));

    await waitFor(() => expect(read().reactions).toEqual([{ emoji: "👍", user_ids: [OTHER] }]));
  });

  it("clears them when the last person takes theirs off", async () => {
    const { emit, read } = await setup([message({ reactions: [{ emoji: "👍", user_ids: [OTHER] }] })]);

    emit(frame([]));

    await waitFor(() => expect(read().reactions).toEqual([]));
  });

  it("leaves the chat list alone — a reaction is not a new message", async () => {
    const { emit, queryClient } = await setup([message()]);
    const invalidate = jest.spyOn(queryClient, "invalidateQueries");

    emit(frame([{ emoji: "👍", user_ids: [OTHER] }]));

    expect(
      invalidate.mock.calls.filter(([arg]) => arg?.queryKey === CHATS_KEY),
    ).toHaveLength(0);
    invalidate.mockRestore();
  });
});

describe("message.translated", () => {
  it("applies the translation and stops the spinner", async () => {
    const { emit, read } = await setup([message()]);

    emit({
      type: "message.translated",
      payload: {
        message_id: "msg-1",
        chat_id: CHAT,
        source_lang: "uk",
        target_lang: "fr",
        translated_text: "Salut",
      },
    });

    expect(read()).toMatchObject({ translated_text: "Salut", translation_pending: false });
  });

  const translatedFrame = {
    type: "message.translated",
    payload: {
      message_id: "msg-1",
      chat_id: CHAT,
      source_lang: "uk",
      target_lang: "fr",
      translated_text: "Salut",
    },
  };
  const listEndingWith = (translated: string | null) => [
    {
      id: CHAT,
      last_message: { id: "msg-1", sender_id: OTHER, original_text: "Привіт", translated_text: translated },
    },
    { id: "chat-2", last_message: { id: "msg-9", sender_id: OTHER, original_text: "Інше" } },
  ];

  it("puts the translation into the chat list's preview too", async () => {
    const { emit, queryClient } = await setup([message()]);
    queryClient.setQueryData(CHATS_KEY, listEndingWith(null));

    emit(translatedFrame);

    const chats = queryClient.getQueryData(CHATS_KEY) as any[];
    expect(chats[0].last_message.translated_text).toBe("Salut");
    expect(chats[1].last_message.translated_text).toBeUndefined();
  });

  it("keeps the preview's translation when the list was reloading as it arrived", async () => {
    const { emit, queryClient } = await setup([message()]);
    let answer!: (chats: unknown) => void;
    void queryClient.prefetchQuery({
      queryKey: CHATS_KEY,
      queryFn: () => new Promise((resolve) => (answer = resolve)),
    });

    emit(translatedFrame);
    answer(listEndingWith(null));

    await waitFor(() =>
      expect((queryClient.getQueryData(CHATS_KEY) as any[])[0].last_message.translated_text).toBe(
        "Salut",
      ),
    );
  });

  it("drops a translation for a language the reader has since left", async () => {
    const { emit, read } = await setup([message()], "en");

    emit({
      type: "message.translated",
      payload: {
        message_id: "msg-1",
        chat_id: CHAT,
        source_lang: "uk",
        target_lang: "fr",
        translated_text: "Salut",
      },
    });

    const m = read();
    expect(m.translated_text).toBeNull();
    expect(m.translation_pending).toBe(false);
  });
});

describe("message.translation_failed", () => {
  it("stops the spinner without inventing a translation", async () => {
    const { emit, read } = await setup([message()]);

    emit({
      type: "message.translation_failed",
      payload: {
        message_id: "msg-1",
        chat_id: CHAT,
        source_lang: "uk",
        target_lang: "fr",
      },
    });

    const m = read();
    expect(m.translation_pending).toBe(false);
    expect(m.translated_text).toBeNull();
    expect(m.original_text).toBe("Привіт");
  });
});

describe("chat.read", () => {
  const readAt = "2026-08-06T10:05:00.000Z";

  it("moves the chat's read line so the ticks can turn over", async () => {
    const { emit, queryClient } = await setup([message()]);
    queryClient.setQueryData(CHATS_KEY, [{ id: CHAT, others_read_at: null }]);

    emit({ type: "chat.read", payload: { chat_id: CHAT, user_id: OTHER, read_at: readAt } });

    await waitFor(() =>
      expect((queryClient.getQueryData(CHATS_KEY) as any)[0].others_read_at).toBe(readAt),
    );
  });

  it("leaves other chats alone", async () => {
    const { emit, queryClient } = await setup([message()]);
    queryClient.setQueryData(CHATS_KEY, [
      { id: CHAT, others_read_at: null },
      { id: "other-chat", others_read_at: null },
    ]);

    emit({ type: "chat.read", payload: { chat_id: CHAT, user_id: OTHER, read_at: readAt } });

    await waitFor(() =>
      expect((queryClient.getQueryData(CHATS_KEY) as any)[1].others_read_at).toBeNull(),
    );
  });

  it("touches no message — the line lives on the chat", async () => {
    const { emit, read } = await setup([message({ translated_text: "avant" })]);

    emit({ type: "chat.read", payload: { chat_id: CHAT, user_id: OTHER, read_at: readAt } });

    await waitFor(() => expect(read().translated_text).toBe("avant"));
  });
});

describe("message.edited", () => {
  const frame = (over = {}) => ({
    type: "message.edited",
    payload: {
      chat_id: CHAT,
      message_id: "msg-1",
      text: "виправлений текст",
      source_lang: "uk",
      edited_at: "2026-08-06T10:00:00Z",
      ...over,
    },
  });

  it("replaces the words and marks the message as changed", async () => {
    const { emit, read } = await setup([message()]);

    emit(frame());

    await waitFor(() => expect(read().original_text).toBe("виправлений текст"));
    expect(read().edited_at).toBe("2026-08-06T10:00:00Z");
    expect(read().source_lang).toBe("uk");
  });

  it("drops the translation of the words that are gone", async () => {
    const { emit, read } = await setup([message({ translated_text: "ancien texte" })]);

    emit(frame());

    await waitFor(() => expect(read().translated_text).toBeNull());
    expect(read().translation_pending).toBe(true);
  });

  it("does not start a spinner for a caption that was edited away", async () => {
    const { emit, read } = await setup([message({ translated_text: "ancien texte" })]);

    emit(frame({ text: "" }));

    await waitFor(() => expect(read().original_text).toBe(""));
    expect(read().translation_pending).toBe(false);
  });

  it("drops the reactions with them", async () => {
    const { emit, read } = await setup([
      message({ reactions: [{ emoji: "👍", user_ids: [OTHER] }] }),
    ]);

    emit(frame());

    await waitFor(() => expect(read().reactions).toEqual([]));
  });

  it("refreshes the chat list, whose preview may be this very message", async () => {
    const { emit, queryClient } = await setup([message()]);
    const invalidate = jest.spyOn(queryClient, "invalidateQueries");

    emit(frame());

    await waitFor(() =>
      expect(invalidate.mock.calls.filter(([arg]) => arg?.queryKey === CHATS_KEY)).not.toHaveLength(0),
    );
    invalidate.mockRestore();
  });
});

describe("message.deleted", () => {
  it("wipes the text and both translation states", async () => {
    const { emit, read } = await setup([
      message({ translated_text: "Salut", translation_pending: false }),
    ]);

    emit({
      type: "message.deleted",
      payload: { message_id: "msg-1", chat_id: CHAT },
    });

    const m = read();
    expect(m.original_text).toBe("");
    expect(m.translated_text).toBeNull();
    expect(m.deleted_at).not.toBeNull();
  });

  it("takes the file with it, name and all", async () => {
    const { emit, read } = await setup([
      message({
        original_text: "",
        attachment: {
          id: "att-1",
          kind: "file",
          file_name: "Звільнення Q3.xlsx",
          content_type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
          size_bytes: 2411,
          width: null,
          height: null,
        },
      }),
    ]);

    emit({ type: "message.deleted", payload: { message_id: "msg-1", chat_id: CHAT } });

    expect(read().attachment).toBeNull();
  });
});

describe("message.new", () => {
  it("prepends an incoming message", async () => {
    const { emit, read } = await setup([]);

    emit({
      type: "message.new",
      payload: {
        message_id: "msg-2",
        chat_id: CHAT,
        sender_id: OTHER,
        text: "Як справи?",
        source_lang: "uk",
        created_at: "2026-07-21T10:05:00Z",
      },
    });

    expect(read("msg-2")).toMatchObject({
      original_text: "Як справи?",
      translation_pending: true,
    });
  });

  it("waits for no translation under a message in a language I understand", async () => {
    const { emit, read, queryClient } = await setup([]);
    queryClient.setQueryData(SESSION_KEY, {
      id: ME,
      display_name: "Me",
      reading_language: "fr",
      understood_languages: ["uk"],
    });

    emit({
      type: "message.new",
      payload: {
        message_id: "msg-5",
        chat_id: CHAT,
        sender_id: OTHER,
        text: "Як справи?",
        source_lang: "uk",
        created_at: "2026-07-21T10:05:00Z",
      },
    });

    expect(read("msg-5")).toMatchObject({ translation_pending: false });
  });

  it("still waits for a translation under a language that is not on the list", async () => {
    const { emit, read, queryClient } = await setup([]);
    queryClient.setQueryData(SESSION_KEY, {
      id: ME,
      display_name: "Me",
      reading_language: "fr",
      understood_languages: ["en"],
    });

    emit({
      type: "message.new",
      payload: {
        message_id: "msg-6",
        chat_id: CHAT,
        sender_id: OTHER,
        text: "Як справи?",
        source_lang: "uk",
        created_at: "2026-07-21T10:05:00Z",
      },
    });

    expect(read("msg-6")).toMatchObject({ translation_pending: true });
  });

  it("tells me at once about a message in a language I understand, without waiting for a translation", async () => {
    (notifyInApp as jest.Mock).mockClear();
    const { emit, queryClient } = await setup([]);
    queryClient.setQueryData(SESSION_KEY, {
      id: ME,
      display_name: "Me",
      reading_language: "fr",
      understood_languages: ["uk"],
    });

    emit({
      type: "message.new",
      payload: {
        message_id: "msg-7",
        chat_id: CHAT,
        sender_id: OTHER,
        text: "Як справи?",
        source_lang: "uk",
        created_at: "2026-07-21T10:05:00Z",
      },
    });

    expect(notifyInApp).toHaveBeenCalledWith(expect.anything(), "Як справи?", CHAT);
  });

  it("keeps a recording's length and shows no spinner under it", async () => {
    const { emit, read } = await setup([]);

    emit({
      type: "message.new",
      payload: {
        message_id: "msg-voice",
        chat_id: CHAT,
        sender_id: OTHER,
        text: "",
        source_lang: "uk",
        created_at: "2026-07-21T10:05:00Z",
        attachment: {
          id: "att-v",
          kind: "audio",
          file_name: "voice.m4a",
          content_type: "audio/mp4",
          size_bytes: 48_000,
          duration_ms: 23_400,
        },
      },
    });

    expect(read("msg-voice")).toMatchObject({
      translation_pending: false,
      attachment: { kind: "audio", duration_ms: 23_400 },
    });
  });

  it("banners a recording at once as a microphone and its length, not an empty line", async () => {
    (notifyInApp as jest.Mock).mockClear();
    const { emit, queryClient } = await setup([], "fr");
    queryClient.setQueryData(SESSION_KEY, { id: ME, display_name: "Me", reading_language: "fr" });

    emit({
      type: "message.new",
      payload: {
        message_id: "msg-voice-2",
        chat_id: CHAT,
        sender_id: OTHER,
        text: "",
        source_lang: "uk",
        created_at: "2026-07-21T10:05:00Z",
        attachment: {
          id: "att-v2",
          kind: "audio",
          file_name: "voice.m4a",
          content_type: "audio/mp4",
          size_bytes: 48_000,
          duration_ms: 23_400,
        },
      },
    });

    expect(notifyInApp).toHaveBeenCalledWith(expect.anything(), "🎤 0:23", CHAT);
  });

  it("keeps the style it was sent in, so my own bubble is ringed at once", async () => {
    const { emit, read } = await setup([]);

    emit({
      type: "message.new",
      payload: {
        message_id: "msg-3",
        chat_id: CHAT,
        sender_id: ME,
        text: "Надішли звіт",
        source_lang: "uk",
        style: "business",
        created_at: "2026-07-21T10:05:00Z",
      },
    });

    expect(read("msg-3")).toMatchObject({ style: "business" });
  });

  it("falls back to the automatic style when an older server sends none", async () => {
    const { emit, read } = await setup([]);

    emit({
      type: "message.new",
      payload: {
        message_id: "msg-4",
        chat_id: CHAT,
        sender_id: ME,
        text: "Привіт",
        source_lang: "uk",
        created_at: "2026-07-21T10:05:00Z",
      },
    });

    expect(read("msg-4")).toMatchObject({ style: "auto" });
  });

  it("does not duplicate a message already in the cache", async () => {
    const { emit, queryClient } = await setup([message({ id: "msg-2" })]);

    emit({
      type: "message.new",
      payload: {
        message_id: "msg-2",
        chat_id: CHAT,
        sender_id: OTHER,
        text: "Привіт",
        source_lang: "uk",
        created_at: "2026-07-21T10:00:00Z",
      },
    });

    const all = (queryClient.getQueryData(messagesKey(CHAT)) as any).pages.flatMap(
      (p: any) => p.messages,
    );
    expect(all.filter((m: Message) => m.id === "msg-2")).toHaveLength(1);
  });

  const PHOTO = {
    id: "att-1",
    kind: "image",
    file_name: "IMG_0042.jpg",
    content_type: "image/jpeg",
    size_bytes: 812_000,
    width: 1600,
    height: 1200,
  };

  const withPhoto = (over = {}) => ({
    type: "message.new",
    payload: {
      message_id: "msg-photo",
      chat_id: CHAT,
      sender_id: OTHER,
      text: "",
      source_lang: "uk",
      created_at: "2026-08-21T09:15:00Z",
      attachment: PHOTO,
      ...over,
    },
  });

  it("carries the file into the cache, or the bubble has nothing to show", async () => {
    const { emit, read } = await setup([]);

    emit(withPhoto());

    expect(read("msg-photo").attachment).toEqual(PHOTO);
  });

  it("keeps the file on a photo that came with a caption", async () => {
    const { emit, read } = await setup([]);

    emit(withPhoto({ text: "ось графік" }));

    expect(read("msg-photo")).toMatchObject({
      original_text: "ось графік",
      attachment: PHOTO,
      translation_pending: true,
    });
  });

  it("does not leave a photo without a caption waiting for a translation forever", async () => {
    const { emit, read } = await setup([]);

    emit(withPhoto());

    expect(read("msg-photo").translation_pending).toBe(false);
  });

  it("says nothing about a file on a message that has none", async () => {
    const { emit, read } = await setup([]);

    emit({
      type: "message.new",
      payload: {
        message_id: "msg-3",
        chat_id: CHAT,
        sender_id: OTHER,
        text: "просто текст",
        source_lang: "uk",
        created_at: "2026-07-21T10:05:00Z",
      },
    });

    expect(read("msg-3").attachment).toBeNull();
  });
});

describe("chat.event", () => {
  it("adds a system event into the open chat's cache", async () => {
    const { emit, queryClient } = await setup([message()]);

    emit({
      type: "chat.event",
      payload: {
        id: "ev-1",
        chat_id: CHAT,
        actor_id: OTHER,
        actor_name: "Anton",
        kind: "member_added",
        target_id: ME,
        target_name: "Me",
        created_at: "2026-07-21T12:00:00Z",
      },
    });

    const events = (queryClient.getQueryData(messagesKey(CHAT)) as any).pages.flatMap(
      (p: any) => p.events ?? [],
    );
    expect(events).toHaveLength(1);
    expect(events[0]).toMatchObject({ id: "ev-1", kind: "member_added" });
  });

  it("does not add a duplicate event", async () => {
    const { emit, queryClient } = await setup([message()]);
    const frame = {
      type: "chat.event",
      payload: {
        id: "ev-1",
        chat_id: CHAT,
        actor_id: OTHER,
        actor_name: "Anton",
        kind: "member_added",
        target_id: ME,
        target_name: "Me",
        created_at: "2026-07-21T12:00:00Z",
      },
    };

    emit(frame);
    emit(frame);

    const events = (queryClient.getQueryData(messagesKey(CHAT)) as any).pages.flatMap(
      (p: any) => p.events ?? [],
    );
    expect(events).toHaveLength(1);
  });

});

describe("chat.deleted", () => {
  it("removes the chat from the list and discards its history", async () => {
    const { emit, queryClient } = await setup([message()]);
    queryClient.setQueryData(CHATS_KEY, [{ id: CHAT }, { id: "chat-2" }]);

    emit({ type: "chat.deleted", payload: { chat_id: CHAT } });

    expect(queryClient.getQueryData(CHATS_KEY)).toEqual([{ id: "chat-2" }]);
    expect(queryClient.getQueryData(messagesKey(CHAT))).toBeUndefined();
  });
});

describe("presence frames", () => {
  it("routes snapshot and update into the presence cache", async () => {
    const { emit, queryClient } = await setup([]);
    const { PRESENCE_KEY } = require("@/hooks/usePresence");

    emit({ type: "presence.snapshot", payload: { online: [OTHER] } });
    expect(queryClient.getQueryData(PRESENCE_KEY)).toEqual({ [OTHER]: true });

    emit({ type: "presence.update", payload: { user_id: OTHER, status: "offline" } });
    expect(queryClient.getQueryData(PRESENCE_KEY)).toEqual({ [OTHER]: false });
  });
});

describe("in-app banner for a chat that is not open", () => {
  const { notifyInApp, openChat, closeChat } = require("@/services/notifications");
  const opened: string[] = [];
  const open = (chatId: string) => {
    openChat(chatId);
    opened.push(chatId);
  };
  const newMessage = (chatId: string, senderId = OTHER) => ({
    type: "message.new",
    payload: {
      message_id: `m-${chatId}`,
      chat_id: chatId,
      sender_id: senderId,
      text: "Привіт",
      source_lang: "uk",
      created_at: "2026-07-23T10:00:00Z",
    },
  });

  afterEach(() => {
    opened.splice(0).forEach(closeChat);
    (notifyInApp as jest.Mock).mockClear();
  });

  const withSender = (queryClient: any) =>
    queryClient.setQueryData(["chats"], [
      { id: "chat-2", participants: [{ id: OTHER, display_name: "Anton" }] },
    ]);

  it("banners a message for another chat, titled with the sender's name", async () => {
    const { emit, queryClient } = await setup([], "uk");
    withSender(queryClient);
    open(CHAT);

    emit(newMessage("chat-2"));
    expect(notifyInApp).toHaveBeenCalledWith("Anton", expect.any(String), "chat-2");
  });

  it("says which group a banner came from — a name alone does not", async () => {
    const { emit, queryClient } = await setup([], "uk");
    queryClient.setQueryData(["chats"], [
      {
        id: "chat-2",
        type: "group",
        title: "Реліз",
        participants: [{ id: OTHER, display_name: "Anton" }],
      },
    ]);
    open(CHAT);

    emit(newMessage("chat-2"));
    expect(notifyInApp).toHaveBeenCalledWith("Anton · Реліз", expect.any(String), "chat-2");
  });

  it("waits for the translation instead of bannering the untranslated original", async () => {
    const { emit, queryClient } = await setup([], "fr");
    withSender(queryClient);
    open(CHAT);

    emit(newMessage("chat-2"));
    expect(notifyInApp).not.toHaveBeenCalled();
  });

  it("shows the original when the reader turned translation off in this chat", async () => {
    const { emit, queryClient } = await setup([], "fr");
    queryClient.setQueryData(
      ["chats"],
      [
        {
          id: "chat-2",
          realtime_translation_enabled: false,
          participants: [{ id: OTHER, display_name: "Anton" }],
        },
      ],
    );
    open(CHAT);

    emit(newMessage("chat-2"));
    expect(notifyInApp).toHaveBeenCalledWith("Anton", "Привіт", "chat-2");
  });

  it("shows the original when the reader turned translation off everywhere", async () => {
    const { emit, queryClient } = await setup([], "fr");
    queryClient.setQueryData(SESSION_KEY, {
      id: ME,
      display_name: "Me",
      reading_language: "fr",
      realtime_translation_enabled: false,
    });
    withSender(queryClient);
    open(CHAT);

    emit(newMessage("chat-2"));
    expect(notifyInApp).toHaveBeenCalledWith("Anton", "Привіт", "chat-2");
  });

  it("shows the text when it is already the reader's language", async () => {
    const { emit, queryClient } = await setup([], "uk");
    withSender(queryClient);
    open(CHAT);

    emit(newMessage("chat-2"));
    expect(notifyInApp).toHaveBeenCalledWith("Anton", "Привіт", "chat-2");
  });

  it("does not banner the chat the user is looking at", async () => {
    const { emit } = await setup([]);
    open(CHAT);

    emit(newMessage(CHAT));
    expect(notifyInApp).not.toHaveBeenCalled();
  });

  it("still knows which chat is on screen after the one on top of it closes", async () => {
    const { emit } = await setup([]);
    open(CHAT);
    openChat("chat-2");
    closeChat("chat-2");

    emit(newMessage(CHAT));

    expect(notifyInApp).not.toHaveBeenCalled();
  });

  it("does not banner my own echoed message", async () => {
    const { emit } = await setup([]);

    emit(newMessage("chat-2", ME));
    expect(notifyInApp).not.toHaveBeenCalled();
  });
});

describe("a banner for a message that is still being translated", () => {
  const { notifyInApp, openChat, closeChat } = require("@/services/notifications");
  const { TRANSLATION_WAIT_MS } = require("@/hooks/useChatSocket");
  const { Platform } = require("react-native");
  const realOS = Platform.OS;
  const opened: string[] = [];
  const open = (chatId: string) => {
    openChat(chatId);
    opened.push(chatId);
  };

  const newMessage = (chatId: string, messageId: string) => ({
    type: "message.new",
    payload: {
      message_id: messageId,
      chat_id: chatId,
      sender_id: OTHER,
      text: "Привіт",
      source_lang: "uk",
      created_at: "2026-07-23T10:00:00Z",
    },
  });
  const translated = (chatId: string, messageId: string, text = "Bonjour") => ({
    type: "message.translated",
    payload: {
      message_id: messageId,
      chat_id: chatId,
      source_lang: "uk",
      target_lang: "fr",
      translated_text: text,
    },
  });

  afterEach(() => {
    opened.splice(0).forEach(closeChat);
    (notifyInApp as jest.Mock).mockClear();
    Object.defineProperty(Platform, "OS", { value: realOS, configurable: true });
    jest.useRealTimers();
  });

  const withSender = (queryClient: any) =>
    queryClient.setQueryData(["chats"], [
      { id: "chat-2", participants: [{ id: OTHER, display_name: "Anton" }] },
    ]);

  const failed = (chatId: string, messageId: string) => ({
    type: "message.translation_failed",
    payload: { message_id: messageId, chat_id: chatId, source_lang: "uk", target_lang: "fr" },
  });

  it("shows the translation once it lands, as the one and only banner", async () => {
    const { emit, queryClient } = await setup([], "fr");
    withSender(queryClient);

    emit(newMessage("chat-2", "m-1"));
    emit(translated("chat-2", "m-1"));

    expect(notifyInApp).toHaveBeenCalledTimes(1);
    expect(notifyInApp).toHaveBeenCalledWith("Anton", "Bonjour", "chat-2");
  });

  it("ignores a translation meant for a different reading language", async () => {
    const { emit, queryClient } = await setup([], "uk");
    withSender(queryClient);

    emit(newMessage("chat-2", "m-2"));
    emit(translated("chat-2", "m-2"));

    expect(notifyInApp).toHaveBeenCalledTimes(1);
    expect(notifyInApp).toHaveBeenCalledWith("Anton", "Привіт", "chat-2");
  });

  it("banners a given message only once", async () => {
    const { emit, queryClient } = await setup([], "fr");
    withSender(queryClient);

    emit(newMessage("chat-2", "m-3"));
    emit(translated("chat-2", "m-3"));
    emit(translated("chat-2", "m-3"));

    expect(notifyInApp).toHaveBeenCalledTimes(1);
  });

  it("falls back to the original when the translation failed", async () => {
    const { emit, queryClient } = await setup([], "fr");
    withSender(queryClient);

    emit(newMessage("chat-2", "m-5"));
    emit(failed("chat-2", "m-5"));
    emit(translated("chat-2", "m-5"));

    expect(notifyInApp).toHaveBeenCalledTimes(1);
    expect(notifyInApp).toHaveBeenCalledWith("Anton", "Привіт", "chat-2");
  });

  it("falls back to the original when the translation takes too long", async () => {
    const { emit, queryClient } = await setup([], "fr");
    withSender(queryClient);
    jest.useFakeTimers();

    emit(newMessage("chat-2", "m-6"));
    jest.advanceTimersByTime(TRANSLATION_WAIT_MS - 1);
    expect(notifyInApp).not.toHaveBeenCalled();
    jest.advanceTimersByTime(1);
    emit(translated("chat-2", "m-6"));

    expect(notifyInApp).toHaveBeenCalledTimes(1);
    expect(notifyInApp).toHaveBeenCalledWith("Anton", "Привіт", "chat-2");
  });

  it("stays quiet when the user opened the chat while it was translating", async () => {
    const { emit, queryClient } = await setup([], "fr");
    withSender(queryClient);

    emit(newMessage("chat-2", "m-4"));
    open("chat-2");
    emit(translated("chat-2", "m-4"));

    expect(notifyInApp).not.toHaveBeenCalled();
  });

  it("drops the banner of a message deleted before its translation came", async () => {
    const { emit, queryClient } = await setup([], "fr");
    withSender(queryClient);
    jest.useFakeTimers();

    emit(newMessage("chat-2", "m-7"));
    emit({ type: "message.deleted", payload: { chat_id: "chat-2", message_id: "m-7" } });
    jest.advanceTimersByTime(TRANSLATION_WAIT_MS);

    expect(notifyInApp).not.toHaveBeenCalled();
  });

  it("never banners a message after its account has signed out", async () => {
    const { emit, queryClient, unmount } = await setup([], "fr");
    withSender(queryClient);
    jest.useFakeTimers();

    emit(newMessage("chat-2", "m-9"));
    await unmount();
    jest.advanceTimersByTime(TRANSLATION_WAIT_MS);

    expect(notifyInApp).not.toHaveBeenCalled();
  });

  it("in a browser shows '…' at once and puts the translation in its place", async () => {
    const { emit, queryClient } = await setup([], "fr");
    withSender(queryClient);
    Object.defineProperty(Platform, "OS", { value: "web", configurable: true });

    emit(newMessage("chat-2", "m-8"));
    expect(notifyInApp).toHaveBeenLastCalledWith("Anton", "…", "chat-2");
    emit(translated("chat-2", "m-8"));

    expect(notifyInApp).toHaveBeenLastCalledWith("Anton", "Bonjour", "chat-2");
  });
});

describe("app state and the socket", () => {
  const { AppState } = require("react-native");
  const { chatSocket } = require("@/services/ws");

  async function appStateHandler() {
    const original = AppState.addEventListener;
    let captured: ((state: string) => void) | null = null;
    AppState.addEventListener = ((event: string, cb: (state: string) => void) => {
      if (event === "change") captured = cb;
      return original.call(AppState, event, cb);
    }) as typeof AppState.addEventListener;
    try {
      await setup([]);
    } finally {
      AppState.addEventListener = original;
    }
    return captured!;
  }

  it("drops the socket on background so the server flips us to push", async () => {
    const handler = await appStateHandler();
    (chatSocket.disconnect as jest.Mock).mockClear();

    handler("background");
    expect(chatSocket.disconnect).toHaveBeenCalled();
  });

  it("reconnects with the stored token on return to foreground", async () => {
    const handler = await appStateHandler();
    handler("background");
    (chatSocket.connect as jest.Mock).mockClear();

    handler("active");
    expect(chatSocket.connect).toHaveBeenCalledWith("a-token");
  });

  it("refetches chats and messages on foreground, closing the missed-message gap", async () => {
    const handler = await appStateHandler();
    const spy = jest.spyOn(active!, "invalidateQueries");

    handler("background");
    handler("active");

    const keys = spy.mock.calls.map((c) => JSON.stringify((c[0] as any)?.queryKey));
    expect(keys).toContain(JSON.stringify(CHATS_KEY));
    expect(keys).toContain(JSON.stringify(MESSAGES_KEY));
  });
});

it("does not reload anything for a typing frame — the list shows no typing at all", async () => {
  const { emit, queryClient } = await setup([message()]);
  const spy = jest.spyOn(queryClient, "invalidateQueries");

  for (let i = 0; i < 10; i += 1) {
    emit({ type: "typing", payload: { chat_id: CHAT, user_id: OTHER } });
  }

  expect(spy).not.toHaveBeenCalled();
  spy.mockRestore();
});

it("ignores frames it does not handle", async () => {
  const { emit, read } = await setup([message()]);
  const before = read();

  emit({ type: "typing", payload: { chat_id: CHAT, user_id: OTHER } });
  emit({ type: "presence.update", payload: { user_id: OTHER, status: "online" } });

  expect(read()).toEqual(before);
});

describe("a chat opened by someone else", () => {
  it("refreshes the chat list so the new conversation appears", async () => {
    const { emit, queryClient } = await setup([]);
    const spy = jest.spyOn(queryClient, "invalidateQueries");

    emit({ type: "chat.created", payload: { chat_id: "chat-new" } });

    expect(spy).toHaveBeenCalledWith({ queryKey: CHATS_KEY });
    spy.mockRestore();
  });
});

describe("being signed out from another device", () => {
  it("forgets this account's chats and messages, so the next one on the device sees none", async () => {
    const { emit, queryClient } = await setup([message()]);
    queryClient.setQueryData(CHATS_KEY, [{ id: CHAT }]);

    emit({ type: "session.revoked", payload: {} });

    await waitFor(() => expect(queryClient.getQueryData(SESSION_KEY)).toBeNull());
    expect(queryClient.getQueryData(CHATS_KEY)).toBeUndefined();
    expect(queryClient.getQueryData(messagesKey(CHAT))).toBeUndefined();
  });

  it("ends the session here without waiting for the socket to be closed on us", async () => {
    const { emit, queryClient } = await setup([]);

    emit({ type: "session.revoked", payload: {} });

    await waitFor(() => expect(queryClient.getQueryData(SESSION_KEY)).toBeNull());
  });

  it("ends the session here even when throwing the token away fails", async () => {
    const { clearToken } = require("@/services/token") as { clearToken: jest.Mock };
    clearToken.mockRejectedValueOnce(new Error("logout endpoint down"));
    const { emit, queryClient } = await setup([]);

    emit({ type: "session.revoked", payload: {} });

    await waitFor(() => expect(queryClient.getQueryData(SESSION_KEY)).toBeNull());
  });

  it("throws the token away, so a reload does not walk back in", async () => {
    const { clearToken } = require("@/services/token") as { clearToken: jest.Mock };
    clearToken.mockClear();
    const { emit } = await setup([]);

    emit({ type: "session.revoked", payload: {} });

    await waitFor(() => expect(clearToken).toHaveBeenCalled());
  });

  it("leaves an ordinary frame alone — only this one ends the session", async () => {
    const { emit, queryClient } = await setup([]);

    emit({ type: "typing", payload: { chat_id: CHAT, user_id: OTHER } });

    expect(queryClient.getQueryData(SESSION_KEY)).not.toBeNull();
  });
});

describe("my reading language changed on another device", () => {
  const changedTo = (lang: string, userId = ME) => ({
    type: "user.updated",
    payload: { user_id: userId, reading_language: lang },
  });

  it("adopts the new language, so incoming translations are no longer discarded", async () => {
    const { emit, read, queryClient } = await setup([message()], "fr");

    emit(changedTo("uk"));
    emit({
      type: "message.translated",
      payload: {
        chat_id: CHAT,
        message_id: "msg-1",
        target_lang: "uk",
        translated_text: "Привіт",
      },
    });

    expect((queryClient.getQueryData(SESSION_KEY) as any).reading_language).toBe("uk");
    await waitFor(() => expect(read().translated_text).toBe("Привіт"));
  });

  it("reloads the messages and the chat list that were in the old language", async () => {
    const { emit, queryClient } = await setup([message()], "fr");
    const spy = jest.spyOn(queryClient, "invalidateQueries");

    emit(changedTo("uk"));

    expect(spy).toHaveBeenCalledWith({ queryKey: MESSAGES_KEY });
    expect(spy.mock.calls.some(([arg]) => arg?.queryKey === CHATS_KEY)).toBe(true);
    spy.mockRestore();
  });

  it("does not reload the messages for a rename, which says nothing about language", async () => {
    const { emit, queryClient } = await setup([message()], "fr");
    const spy = jest.spyOn(queryClient, "invalidateQueries");

    emit({ type: "user.updated", payload: { user_id: ME } });

    expect(spy.mock.calls.filter(([arg]) => arg?.queryKey === MESSAGES_KEY)).toHaveLength(0);
    spy.mockRestore();
  });

  it("leaves my language alone when the frame is about someone else", async () => {
    const { emit, queryClient } = await setup([message()], "fr");

    emit(changedTo("uk", OTHER));

    expect((queryClient.getQueryData(SESSION_KEY) as any).reading_language).toBe("fr");
  });

  it("puts no line into the chat about it", async () => {
    const { emit, queryClient } = await setup([message()], "fr");

    emit(changedTo("uk"));

    const page = (queryClient.getQueryData(messagesKey(CHAT)) as any).pages[0];
    expect(page.events ?? []).toEqual([]);
  });
});

describe("our own connection dropping", () => {
  it("greys the dots out instead of leaving a green one nobody can verify", async () => {
    const { emit, queryClient } = await setup([]);
    emit({ type: "presence.snapshot", payload: { online: [OTHER] } });
    expect(queryClient.getQueryData(PRESENCE_KEY)).toEqual({ [OTHER]: true });

    downListeners.forEach((fn) => fn());

    await waitFor(() => expect(queryClient.getQueryData(PRESENCE_KEY)).toEqual({}));
  });
});

describe("document.translated", () => {
  const DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";

  const withFile = (translation: unknown = null) =>
    message({
      attachment: {
        id: "att-doc",
        kind: "file",
        file_name: "Договір.docx",
        content_type: DOCX,
        size_bytes: 42_000,
        translation,
      },
    } as any);

  const frame = (type: string, overrides: Record<string, unknown> = {}) => ({
    type,
    payload: {
      chat_id: CHAT,
      message_id: "msg-1",
      attachment_id: "att-doc",
      target_lang: "fr",
      file_name: "Договір.fr.docx",
      content_type: DOCX,
      ...overrides,
    },
  });

  it("flips the bubble without anything being reloaded", async () => {
    const { emit, read } = await setup([withFile({ status: "pending", target_lang: "fr" })]);

    emit(frame("document.translated"));

    await waitFor(() =>
      expect(read().attachment.translation).toEqual({
        status: "done",
        target_lang: "fr",
        file_name: "Договір.fr.docx",
        content_type: DOCX,
        failure: null,
      }),
    );
  });

  it("says failed rather than leaving a spinner turning", async () => {
    const { emit, read } = await setup([withFile({ status: "pending", target_lang: "fr" })]);

    emit(frame("document.translation_failed", { file_name: null, content_type: null }));

    await waitFor(() => expect(read().attachment.translation.status).toBe("failed"));
  });

  it("keeps the reason a file was refused, so the bubble can say it", async () => {
    const { emit, read } = await setup([withFile({ status: "pending", target_lang: "fr" })]);

    emit(frame("document.translation_failed", { failure: "document_unreadable" }));

    await waitFor(() => expect(read().attachment.translation.failure).toBe("document_unreadable"));
  });

  it("ignores a frame for a language this reader no longer reads", async () => {
    const { emit, read } = await setup([withFile({ status: "pending", target_lang: "fr" })], "de");

    emit(frame("document.translated"));

    await new Promise((resolve) => setTimeout(resolve, 10));
    expect(read().attachment.translation.status).toBe("pending");
  });

  it("never writes a translation onto a different file", async () => {
    const { emit, read } = await setup([withFile({ status: "pending", target_lang: "fr" })]);

    emit(frame("document.translated", { attachment_id: "att-something-else" }));

    await new Promise((resolve) => setTimeout(resolve, 10));
    expect(read().attachment.translation.status).toBe("pending");
  });

  it("updates the chat list as well, so the two screens agree", async () => {
    const { emit, queryClient } = await setup([withFile({ status: "pending", target_lang: "fr" })]);
    queryClient.setQueryData(CHATS_KEY, [
      {
        id: CHAT,
        last_message: {
          id: "msg-1",
          attachment: { id: "att-doc", translation: { status: "pending", target_lang: "fr" } },
        },
      },
    ]);

    emit(frame("document.translated"));

    await waitFor(() => {
      const chats = queryClient.getQueryData(CHATS_KEY) as any[];
      expect(chats[0].last_message.attachment.translation.status).toBe("done");
    });
  });
});


describe("how often the chat list is refetched", () => {
  const arriving = (id: string) => ({
    type: "message.new",
    payload: {
      message_id: id,
      chat_id: CHAT,
      sender_id: OTHER,
      text: "у групі жваво",
      source_lang: "uk",
      created_at: "2026-07-21T10:05:00Z",
    },
  });

  it("asks for it once for a burst of messages, then once more after the pause", async () => {
    const { emit, queryClient } = await setup([message()]);
    const invalidate = jest.spyOn(queryClient, "invalidateQueries");
    const asked = () => invalidate.mock.calls.filter(([arg]) => arg?.queryKey === CHATS_KEY).length;

    jest.useFakeTimers();
    try {
      for (const id of ["m1", "m2", "m3", "m4", "m5"]) emit(arriving(id));
      expect(asked()).toBe(1);

      jest.advanceTimersByTime(CHAT_LIST_COOLDOWN_MS + 100);
      expect(asked()).toBe(2);

      jest.advanceTimersByTime(CHAT_LIST_COOLDOWN_MS * 3);
      expect(asked()).toBe(2);
    } finally {
      jest.useRealTimers();
      invalidate.mockRestore();
    }
  });
});

describe("a frame that lands while older history is still loading", () => {
  async function loadOlderSlowly(queryClient: QueryClient) {
    let release!: () => void;
    const gate = new Promise<void>((resolve) => (release = resolve));
    queryClient.setQueryData(messagesKey(CHAT), {
      pages: [{ messages: [message()], next_cursor: "older" }],
      pageParams: [{}],
    });
    const observer = new InfiniteQueryObserver<MessagePage>(queryClient, {
      queryKey: messagesKey(CHAT),
      staleTime: Infinity,
      initialPageParam: {},
      getNextPageParam: (last: MessagePage) =>
        last.next_cursor ? { cursor: last.next_cursor } : undefined,
      queryFn: async () => {
        await gate;
        return {
          messages: [message({ id: "msg-old", created_at: "2026-07-20T10:00:00Z" })],
          next_cursor: null,
        } as MessagePage;
      },
    });
    const unsubscribe = observer.subscribe(() => {});
    const loading = observer.fetchNextPage();
    await waitFor(() =>
      expect(queryClient.getQueryState(messagesKey(CHAT))?.fetchStatus).toBe("fetching"),
    );
    return async () => {
      release();
      await loading;
      unsubscribe();
    };
  }

  it("keeps a new message the older page would have written over", async () => {
    const { emit, read, queryClient } = await setup([message()]);
    const finish = await loadOlderSlowly(queryClient);

    emit({
      type: "message.new",
      payload: {
        message_id: "msg-new",
        chat_id: CHAT,
        sender_id: OTHER,
        text: "Щойно",
        source_lang: "uk",
        created_at: "2026-07-21T10:05:00Z",
      },
    });
    await finish();

    await waitFor(() => expect(read("msg-old")).toBeDefined());
    expect(read("msg-new")).toMatchObject({ original_text: "Щойно" });
  });

  it("keeps a translation that arrived meanwhile", async () => {
    const { emit, read, queryClient } = await setup([message()]);
    const finish = await loadOlderSlowly(queryClient);

    emit({
      type: "message.translated",
      payload: {
        message_id: "msg-1",
        chat_id: CHAT,
        source_lang: "uk",
        target_lang: "fr",
        translated_text: "Salut",
      },
    });
    await finish();

    await waitFor(() => expect(read("msg-old")).toBeDefined());
    expect(read()).toMatchObject({ translated_text: "Salut", translation_pending: false });
  });
});

describe("my languages changed", () => {
  const framed = (understood: string[]) => ({
    type: "user.updated",
    payload: { user_id: ME, reading_language: "fr", understood_languages: understood },
  });

  it("takes the new list into my session at once", async () => {
    const { emit, queryClient } = await setup([]);

    emit(framed(["pl", "en"]));

    expect((queryClient.getQueryData(SESSION_KEY) as any).understood_languages).toEqual([
      "pl",
      "en",
    ]);
  });

  it("leaves the history alone when the list is the one I already have", async () => {
    const { emit, queryClient } = await setup([message()]);
    queryClient.setQueryData(SESSION_KEY, {
      id: ME,
      display_name: "Me",
      reading_language: "fr",
      understood_languages: ["pl"],
    });

    emit(framed(["pl"]));

    expect(queryClient.getQueryState(messagesKey(CHAT))?.isInvalidated).toBe(false);
  });

  it("reloads the history, since what is shown as a translation depends on the list", async () => {
    const { emit, queryClient } = await setup([message()]);

    emit(framed(["pl"]));

    expect(queryClient.getQueryState(messagesKey(CHAT))?.isInvalidated).toBe(true);
  });
});

describe("message.edited", () => {
  const edited = (lang: string) => ({
    type: "message.edited",
    payload: {
      chat_id: CHAT,
      message_id: "msg-1",
      text: "Нова редакція",
      source_lang: lang,
      edited_at: "2026-07-21T10:10:00Z",
    },
  });

  it("waits for no translation when it was edited into a language I understand", async () => {
    const { emit, read, queryClient } = await setup([message({ translated_text: "Salut" })]);
    queryClient.setQueryData(SESSION_KEY, {
      id: ME,
      display_name: "Me",
      reading_language: "fr",
      understood_languages: ["uk"],
    });

    emit(edited("uk"));

    expect(read()).toMatchObject({ translated_text: null, translation_pending: false });
  });

  it("waits for a translation when it was edited into a language I do not", async () => {
    const { emit, read } = await setup([message({ translated_text: "Salut" })]);

    emit(edited("uk"));

    expect(read()).toMatchObject({ translated_text: null, translation_pending: true });
  });
});

describe("voice transcription frames", () => {
  const audio = { id: "a-1", kind: "audio", duration_ms: 4000, transcript: { status: "pending" } } as any;
  const voiceMessage = () => message({ original_text: "", attachment: audio });
  const transcribed = (chatId = CHAT) => ({
    type: "voice.transcribed",
    payload: {
      chat_id: chatId,
      message_id: "msg-1",
      attachment_id: "a-1",
      status: "done",
      language: "en",
      text: "hello",
      failure: null,
    },
  });
  const chatList = () => [
    { id: CHAT, last_message: { id: "msg-1", sender_id: OTHER, original_text: "", attachment: audio } },
    { id: "chat-2", last_message: { id: "msg-9", sender_id: OTHER, original_text: "x", attachment: audio } },
  ];

  it("turns the bubble over without a reload and fixes the message language", async () => {
    const { emit, read } = await setup([voiceMessage()]);

    emit(transcribed());

    expect(read().attachment.transcript).toMatchObject({ status: "done", language: "en", text: "hello" });
    expect(read().source_lang).toBe("en");
  });

  it("updates the chat list preview as well as the chat", async () => {
    const { emit, queryClient } = await setup([voiceMessage()]);
    queryClient.setQueryData(CHATS_KEY, chatList());

    emit(transcribed());

    const chats = queryClient.getQueryData(CHATS_KEY) as any[];
    expect(chats[0].last_message.attachment.transcript.text).toBe("hello");
    expect(chats[1].last_message.attachment.transcript.status).toBe("pending");
  });

  it("leaves another chat's cache alone", async () => {
    const { emit, read } = await setup([voiceMessage()]);

    emit(transcribed("chat-2"));

    expect(read().attachment.transcript.status).toBe("pending");
  });

  it("records a failure with its reason", async () => {
    const { emit, read } = await setup([voiceMessage()]);

    emit({
      type: "voice.transcription_failed",
      payload: { chat_id: CHAT, message_id: "msg-1", status: "failed", language: null, text: null, failure: "voice_too_long" },
    });

    expect(read().attachment.transcript).toMatchObject({ status: "failed", failure: "voice_too_long" });
    expect(read().source_lang).toBe("uk");
  });

  it("marks a failed translation so the reader can retry it, and clears it on success", async () => {
    const { emit, read } = await setup([voiceMessage()]);

    emit({ type: "message.translation_failed", payload: { message_id: "msg-1", chat_id: CHAT, target_lang: "fr" } });
    expect(read().translation_failed).toBe(true);

    emit({
      type: "message.translated",
      payload: { message_id: "msg-1", chat_id: CHAT, target_lang: "fr", translated_text: "Salut" },
    });
    expect(read().translation_failed).toBe(false);
  });
});
