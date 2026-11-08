import { apiFetch } from "@/services/api";
import type { DeleteScope, Message, MessagePage } from "@/types/chat";

export type MessageWindow = {
  cursor?: string | null;
  around?: string | null;
  after?: string | null;
};

export const messagesService = {
  list(chatId: string, window: MessageWindow = {}) {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(window)) {
      if (value) params.set(key, value);
    }
    const query = params.toString();
    return apiFetch<MessagePage>(
      `/chats/${chatId}/messages${query ? `?${query}` : ""}`,
      { auth: true },
    );
  },

  edit(chatId: string, messageId: string, text: string) {
    return apiFetch<Message>(`/chats/${chatId}/messages/${messageId}`, {
      method: "PATCH",
      body: { text },
      auth: true,
    });
  },

  remove(chatId: string, messageId: string, scope: DeleteScope) {
    return apiFetch<null>(`/chats/${chatId}/messages/${messageId}?scope=${scope}`, {
      method: "DELETE",
      auth: true,
    });
  },

  reportTranslation(messageId: string, comment: string | null) {
    return apiFetch<null>(`/messages/${messageId}/translation-report`, {
      method: "POST",
      body: { comment },
      auth: true,
    });
  },

  requestTranslation(chatId: string, messageId: string) {
    return apiFetch<null>(`/chats/${chatId}/messages/${messageId}/translate`, {
      method: "POST",
      auth: true,
    });
  },
};
