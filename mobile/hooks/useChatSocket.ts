import { type InfiniteData, type QueryClient, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { AppState, Platform } from "react-native";

import { forgetSession, SESSION_KEY, useSession } from "@/hooks/useAuth";
import { patchAttachmentTranslation } from "@/hooks/attachmentTranslationCache";
import { patchVoiceMessage } from "@/hooks/voiceCache";
import { CHATS_KEY, refreshChats } from "@/hooks/useChats";
import { CONTACTS_KEY } from "@/hooks/useContacts";
import { MESSAGES_KEY, messagesKey, updateCached, updateMessagePages } from "@/hooks/useMessages";
import { voiceLabel } from "@/components/messagePreview";
import { applyPresenceFrame, forgetPresence } from "@/hooks/usePresence";
import { isChatOnScreen, notifyInApp } from "@/services/notifications";
import { readsInOriginal } from "@/services/readsInOriginal";
import { clearToken, COOKIE_SESSION, getToken } from "@/services/token";
import { chatSocket, type Frame } from "@/services/ws";
import type { Attachment } from "@/types/attachment";
import type { Chat, ChatEvent, Message, MessagePage } from "@/types/chat";
import type { User } from "@/types/user";

export function useChatSocket() {
  const queryClient = useQueryClient();
  const { data: user } = useSession();
  const userId = user?.id;

  useEffect(() => {
    if (!userId) return;
    let unsubscribe = () => {};
    let unsubscribeReconnect = () => {};
    let unsubscribeUnauthorized = () => {};
    let unsubscribeDown = () => {};
    let cancelled = false;
    let token: string | null = null;

    (async () => {
      token = await getToken();
      if ((!token && !COOKIE_SESSION) || cancelled) return;
      unsubscribe = chatSocket.subscribe((frame) => applyFrame(frame, queryClient, userId));
      unsubscribeReconnect = chatSocket.onReconnect(() => {
        queryClient.invalidateQueries({ queryKey: CHATS_KEY });
        queryClient.invalidateQueries({ queryKey: MESSAGES_KEY });
        queryClient.invalidateQueries({ queryKey: CONTACTS_KEY });
      });
      unsubscribeDown = chatSocket.onDown(() => forgetPresence(queryClient));
      unsubscribeUnauthorized = chatSocket.onUnauthorized(() => {
        void clearToken().catch(noop).finally(() => forgetSession(queryClient));
      });
      chatSocket.connect(token);
    })().catch(() => {
      queryClient.setQueryData(SESSION_KEY, null);
    });

    const appState = AppState.addEventListener("change", (state) => {
      if (state === "active") {
        if (token) chatSocket.connect(token);
        else chatSocket.reconnectNow();
        queryClient.invalidateQueries({ queryKey: CHATS_KEY });
        queryClient.invalidateQueries({ queryKey: MESSAGES_KEY });
        queryClient.invalidateQueries({ queryKey: CONTACTS_KEY });
        return;
      }
      if (state === "background" && Platform.OS !== "web") {
        chatSocket.disconnect();
      }
    });

    return () => {
      cancelled = true;
      appState.remove();
      unsubscribe();
      unsubscribeReconnect();
      unsubscribeUnauthorized();
      unsubscribeDown();
      chatSocket.disconnect();
      [...waitingBanners.keys()].forEach(forgetBanner);
    };
  }, [userId, queryClient]);
}

function noop() {}

export const TRANSLATION_WAIT_MS = 10_000;

type WaitingBanner = {
  title: string;
  original: string;
  chatId: string;
  timer: ReturnType<typeof setTimeout> | null;
};

const waitingBanners = new Map<string, WaitingBanner>();

function forgetBanner(messageId: string): WaitingBanner | undefined {
  const waiting = waitingBanners.get(messageId);
  if (!waiting) return undefined;
  waitingBanners.delete(messageId);
  if (waiting.timer) clearTimeout(waiting.timer);
  return waiting;
}

function settleBanner(messageId: string, text?: string) {
  const waiting = forgetBanner(messageId);
  if (!waiting || isChatOnScreen(waiting.chatId)) return;
  void notifyInApp(waiting.title, text ?? waiting.original, waiting.chatId);
}

function bannerFor(attachment: Attachment | null | undefined): string {
  return attachment?.kind === "audio" ? voiceLabel(attachment.duration_ms) : "";
}

function waitForTranslation(messageId: string, title: string, original: string, chatId: string) {
  if (Platform.OS === "web") {
    waitingBanners.set(messageId, { title, original, chatId, timer: null });
    void notifyInApp(title, "…", chatId);
    return;
  }
  const timer = setTimeout(() => settleBanner(messageId), TRANSLATION_WAIT_MS);
  waitingBanners.set(messageId, { title, original, chatId, timer });
}

function applyFrame(frame: Frame, queryClient: QueryClient, userId: string) {
  if (frame.type === "session.revoked") {
    void clearToken().catch(noop).finally(() => forgetSession(queryClient));
    return;
  }
  if (applyPresenceFrame(queryClient, frame)) return;
  if (frame.type === "user.updated") {
    refreshChats(queryClient);
    queryClient.invalidateQueries({ queryKey: CONTACTS_KEY });
    if (frame.payload.user_id === userId) {
      adoptUnderstoodLanguages(queryClient, frame.payload.understood_languages);
      adoptReadingLanguage(queryClient, frame.payload.reading_language);
      queryClient.invalidateQueries({ queryKey: SESSION_KEY });
    }
    return;
  }
  if (frame.type === "message.deleted") {
    forgetBanner(frame.payload.message_id);
    patchMessage(queryClient, frame.payload.chat_id, frame.payload.message_id, {
      deleted_at: new Date().toISOString(),
      original_text: "",
      translated_text: null,
      translation_pending: false,
      attachment: null,
    });
    refreshChats(queryClient);
    return;
  }
  if (frame.type === "message.edited") {
    patchMessage(queryClient, frame.payload.chat_id, frame.payload.message_id, {
      original_text: frame.payload.text,
      source_lang: frame.payload.source_lang,
      edited_at: frame.payload.edited_at,
      translated_text: null,
      translation_pending:
        !!frame.payload.text &&
        !readsInOriginal(
          queryClient.getQueryData<User>(SESSION_KEY),
          frame.payload.source_lang,
        ),
      reactions: [],
    });
    refreshChats(queryClient);
    return;
  }
  if (frame.type === "chat.read") {
    queryClient.setQueryData<Chat[]>(CHATS_KEY, (old) =>
      old?.map((c) =>
        c.id === frame.payload.chat_id ? { ...c, others_read_at: frame.payload.read_at } : c,
      ),
    );
    return;
  }
  if (frame.type === "reaction.update") {
    patchMessage(queryClient, frame.payload.chat_id, frame.payload.message_id, {
      reactions: frame.payload.reactions ?? [],
    });
    return;
  }
  if (frame.type === "message.translation_failed") {
    settleBanner(frame.payload.message_id);
    patchMessage(queryClient, frame.payload.chat_id, frame.payload.message_id, {
      translation_pending: false,
      translation_failed: true,
    });
    return;
  }
  if (frame.type === "message.translated") {
    const me = queryClient.getQueryData<User>(SESSION_KEY);
    if (me && frame.payload.target_lang !== me.reading_language) {
      patchMessage(queryClient, frame.payload.chat_id, frame.payload.message_id, {
        translation_pending: false,
      });
      return;
    }
    patchMessage(queryClient, frame.payload.chat_id, frame.payload.message_id, {
      translated_text: frame.payload.translated_text,
      translation_pending: false,
      translation_failed: false,
    });
    patchLastMessage(queryClient, frame.payload.message_id, frame.payload.translated_text);
    settleBanner(frame.payload.message_id, frame.payload.translated_text);
    return;
  }
  if (frame.type === "voice.transcribed" || frame.type === "voice.transcription_failed") {
    const { chat_id, message_id, status, language, text, failure } = frame.payload;
    patchVoiceMessage(queryClient, chat_id, message_id, () => ({
      transcript: { status, language, text, failure },
      message: language ? { source_lang: language } : undefined,
    }));
    return;
  }
  if (frame.type === "document.translated" || frame.type === "document.translation_failed") {
    const me = queryClient.getQueryData<User>(SESSION_KEY);
    if (me && frame.payload.target_lang !== me.reading_language) return;
    patchAttachmentTranslation(
      queryClient,
      frame.payload.chat_id,
      frame.payload.message_id,
      frame.payload.attachment_id,
      {
        status: frame.type === "document.translated" ? "done" : "failed",
        target_lang: frame.payload.target_lang,
        file_name: frame.payload.file_name ?? null,
        content_type: frame.payload.content_type ?? null,
        failure: frame.payload.failure ?? null,
      },
    );
    return;
  }
  if (frame.type === "user.deleted") {
    refreshChats(queryClient);
    queryClient.invalidateQueries({ queryKey: CONTACTS_KEY });
    queryClient.invalidateQueries({ queryKey: MESSAGES_KEY });
    return;
  }
  if (frame.type === "chat.created" || frame.type === "chat.updated") {
    refreshChats(queryClient);
    return;
  }
  if (frame.type === "chat.deleted") {
    const chatId = frame.payload.chat_id as string;
    queryClient.setQueryData<Chat[]>(CHATS_KEY, (old) => old?.filter((c) => c.id !== chatId));
    queryClient.removeQueries({ queryKey: messagesKey(chatId) });
    return;
  }
  if (frame.type === "chat.event") {
    prependEvent(queryClient, frame.payload as ChatEvent);
    return;
  }
  if (frame.type !== "message.new") return;
  const p = frame.payload;
  if (p.sender_id !== userId && !isChatOnScreen(p.chat_id)) {
    const chat = queryClient.getQueryData<Chat[]>(CHATS_KEY)?.find((c) => c.id === p.chat_id);
    const sender = chat?.participants.find((u) => u.id === p.sender_id);
    const reader = queryClient.getQueryData<User>(SESSION_KEY);
    const translating =
      reader?.realtime_translation_enabled !== false &&
      chat?.realtime_translation_enabled !== false;
    const asSent = !translating || readsInOriginal(reader, p.source_lang);
    const name = sender?.display_name ?? "Verba";
    const title = chat?.type === "group" && chat.title ? `${name} · ${chat.title}` : name;
    if (asSent || !p.text) void notifyInApp(title, p.text || bannerFor(p.attachment), p.chat_id);
    else waitForTranslation(p.message_id, title, p.text, p.chat_id);
  }
  const message: Message = {
    id: p.message_id,
    chat_id: p.chat_id,
    sender_id: p.sender_id,
    source_lang: p.source_lang,
    original_text: p.text,
    style: p.style ?? "auto",
    reply_to_id: p.reply_to_id ?? null,
    created_at: p.created_at,
    translated_text: null,
    translation_pending:
      !!p.text && !readsInOriginal(queryClient.getQueryData<User>(SESSION_KEY), p.source_lang),
    deleted_at: null,
    reactions: [],
    attachment: p.attachment ?? null,
  };
  prependMessage(queryClient, message);
  refreshChats(queryClient);
}

function adoptUnderstoodLanguages(queryClient: QueryClient, languages: string[] | undefined) {
  const me = queryClient.getQueryData<User>(SESSION_KEY);
  if (!me || !languages) return;
  const saving = queryClient.isMutating({ predicate: (m) => m.options.scope?.id === "profile" });
  if (saving > 0 || (me.understood_languages ?? []).join() === languages.join()) return;
  queryClient.setQueryData<User>(SESSION_KEY, { ...me, understood_languages: languages });
  queryClient.invalidateQueries({ queryKey: MESSAGES_KEY });
  refreshChats(queryClient);
}

function adoptReadingLanguage(queryClient: QueryClient, lang: string | null | undefined) {
  const me = queryClient.getQueryData<User>(SESSION_KEY);
  if (!me || !lang || me.reading_language === lang) return;
  queryClient.setQueryData<User>(SESSION_KEY, { ...me, reading_language: lang });
  queryClient.invalidateQueries({ queryKey: MESSAGES_KEY });
  refreshChats(queryClient);
}

function patchMessage(
  queryClient: QueryClient,
  chatId: string,
  messageId: string,
  patch: Partial<Message>,
) {
  updateMessagePages(queryClient, messagesKey(chatId), (old) => ({
    ...old,
    pages: old.pages.map((page) => ({
      ...page,
      messages: page.messages.map((m) => (m.id === messageId ? { ...m, ...patch } : m)),
    })),
  }));
}

function patchLastMessage(queryClient: QueryClient, messageId: string, translatedText: string) {
  updateCached<Chat[]>(
    queryClient,
    CHATS_KEY,
    (old) =>
      old.map((chat) =>
        chat.last_message?.id === messageId
          ? { ...chat, last_message: { ...chat.last_message, translated_text: translatedText } }
          : chat,
      ),
    true,
  );
}

function prependMessage(queryClient: QueryClient, message: Message) {
  const key = messagesKey(message.chat_id);
  const cached = queryClient.getQueryData<InfiniteData<MessagePage>>(key);
  if (!cached) {
    queryClient.invalidateQueries({ queryKey: key });
    return;
  }
  updateMessagePages(
    queryClient,
    key,
    (old) => {
      const known = old.pages.some((page) => page.messages.some((m) => m.id === message.id));
      if (known) return old;
      const [first, ...rest] = old.pages;
      return { ...old, pages: [{ ...first, messages: [message, ...first.messages] }, ...rest] };
    },
    true,
  );
}

function prependEvent(queryClient: QueryClient, event: ChatEvent) {
  const key = messagesKey(event.chat_id);
  const cached = queryClient.getQueryData<InfiniteData<MessagePage>>(key);
  if (!cached) return;
  updateMessagePages(
    queryClient,
    key,
    (old) => {
      const known = old.pages.some((page) => page.events?.some((e) => e.id === event.id));
      if (known) return old;
      const [first, ...rest] = old.pages;
      return {
        ...old,
        pages: [{ ...first, events: [event, ...(first.events ?? [])] }, ...rest],
      };
    },
    true,
  );
}
