import type { QueryClient } from "@tanstack/react-query";

import { CHATS_KEY } from "@/hooks/useChats";
import { messagesKey, updateCached, updateMessagePages } from "@/hooks/useMessages";
import type { Attachment, VoiceTranscript } from "@/types/attachment";
import type { Chat, Message } from "@/types/chat";

type Voiced = { attachment?: Attachment | null };
type Change = { transcript?: VoiceTranscript | null; message?: Partial<Message> };

const withTranscript = <T extends Voiced>(item: T, change: Change): T =>
  change.transcript !== undefined && item.attachment
    ? { ...item, attachment: { ...item.attachment, transcript: change.transcript } }
    : item;

export function patchVoiceMessage(
  queryClient: QueryClient,
  chatId: string,
  messageId: string,
  change: (item: Voiced) => Change,
) {
  updateMessagePages(queryClient, messagesKey(chatId), (old) => ({
    ...old,
    pages: old.pages.map((page) => ({
      ...page,
      messages: page.messages.map((m) => {
        if (m.id !== messageId) return m;
        const next = change(m);
        return { ...withTranscript(m, next), ...next.message };
      }),
    })),
  }));

  updateCached<Chat[]>(
    queryClient,
    CHATS_KEY,
    (old) =>
      old.map((chat) =>
        chat.id === chatId && chat.last_message?.id === messageId
          ? { ...chat, last_message: withTranscript(chat.last_message, change(chat.last_message)) }
          : chat,
      ),
    true,
  );
}
