import type { QueryClient } from "@tanstack/react-query";

import { CHATS_KEY } from "@/hooks/useChats";
import { messagesKey, updateMessagePages } from "@/hooks/useMessages";
import type { DocumentTranslation } from "@/types/attachment";
import type { Chat } from "@/types/chat";

export function patchAttachmentTranslation(
  queryClient: QueryClient,
  chatId: string,
  messageId: string,
  attachmentId: string,
  translation: DocumentTranslation | null,
) {
  updateMessagePages(queryClient, messagesKey(chatId), (old) => ({
    ...old,
    pages: old.pages.map((page) => ({
      ...page,
      messages: page.messages.map((message) =>
        message.id === messageId && message.attachment?.id === attachmentId
          ? { ...message, attachment: { ...message.attachment, translation } }
          : message,
      ),
    })),
  }));

  queryClient.setQueryData<Chat[]>(CHATS_KEY, (old) => {
    if (!old) return old;
    return old.map((chat) => {
      const last = chat.last_message;
      if (chat.id !== chatId || last?.id !== messageId) return chat;
      if (last.attachment?.id !== attachmentId) return chat;
      return { ...chat, last_message: { ...last, attachment: { ...last.attachment, translation } } };
    });
  });
}
