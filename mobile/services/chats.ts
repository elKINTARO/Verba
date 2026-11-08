import { apiFetch } from "@/services/api";
import type { Chat, DeleteScope, StylePreference } from "@/types/chat";

export const chatsService = {
  list() {
    return apiFetch<Chat[]>("/chats", { auth: true });
  },

  openDirect(userId: string) {
    return apiFetch<Chat>("/chats", { method: "POST", body: { user_id: userId }, auth: true });
  },

  createGroup(title: string, userIds: string[]) {
    return apiFetch<Chat>("/chats/group", {
      method: "POST",
      body: { title, user_ids: userIds },
      auth: true,
    });
  },

  addMembers(chatId: string, userIds: string[]) {
    return apiFetch<Chat>(`/chats/${chatId}/members`, {
      method: "POST",
      body: { user_ids: userIds },
      auth: true,
    });
  },

  removeMember(chatId: string, userId: string) {
    return apiFetch<null>(`/chats/${chatId}/members/${userId}`, {
      method: "DELETE",
      auth: true,
    });
  },

  rename(chatId: string, title: string) {
    return apiFetch<Chat>(`/chats/${chatId}/title`, {
      method: "PATCH",
      body: { title },
      auth: true,
    });
  },

  remove(chatId: string, scope: DeleteScope) {
    return apiFetch<null>(`/chats/${chatId}?scope=${scope}`, { method: "DELETE", auth: true });
  },

  setPinned(chatId: string, pinned: boolean) {
    return apiFetch<{ pinned: boolean }>(`/chats/${chatId}/pin`, {
      method: "PATCH",
      body: { pinned },
      auth: true,
    });
  },

  setArchived(chatId: string, archived: boolean) {
    return apiFetch<{ archived: boolean }>(`/chats/${chatId}/archive`, {
      method: "PATCH",
      body: { archived },
      auth: true,
    });
  },

  markRead(chatId: string) {
    return apiFetch<null>(`/chats/${chatId}/read`, { method: "POST", auth: true });
  },

  setTranslation(chatId: string, enabled: boolean) {
    return apiFetch<{ realtime_translation_enabled: boolean }>(`/chats/${chatId}/translation`, {
      method: "PATCH",
      body: { realtime_translation_enabled: enabled },
      auth: true,
    });
  },

  setStyle(chatId: string, style: StylePreference) {
    return apiFetch<{ style_preference: StylePreference }>(`/chats/${chatId}/style`, {
      method: "PATCH",
      body: { style_preference: style },
      auth: true,
    });
  },
};
