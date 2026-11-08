import { type QueryClient, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";

import { messagesKey } from "@/hooks/useMessages";
import type { TKey } from "@/i18n/strings";
import { chatsService } from "@/services/chats";
import type { Chat, DeleteScope, StylePreference } from "@/types/chat";

export const UNDO_DELETE_MS = 5000;

export const CHATS_KEY = ["chats"];

export const CHAT_LIST_COOLDOWN_MS = 2500;

type Cooldown = { timer: ReturnType<typeof setTimeout> | null; queued: boolean };

const cooldowns = new WeakMap<QueryClient, Cooldown>();

export function refreshChats(queryClient: QueryClient) {
  const cooldown = cooldowns.get(queryClient) ?? { timer: null, queued: false };
  cooldowns.set(queryClient, cooldown);
  if (cooldown.timer) {
    cooldown.queued = true;
    return;
  }
  queryClient.invalidateQueries({ queryKey: CHATS_KEY });
  cooldown.timer = setTimeout(() => {
    cooldown.timer = null;
    if (!cooldown.queued) return;
    cooldown.queued = false;
    refreshChats(queryClient);
  }, CHAT_LIST_COOLDOWN_MS);
}

export function useChats() {
  return useQuery<Chat[]>({ queryKey: CHATS_KEY, queryFn: chatsService.list });
}

export type ChatFilter = "all" | "unread" | "groups" | "archived";

const EMPTY_TEXT: Record<ChatFilter, TKey> = {
  all: "no_chats",
  unread: "no_unread",
  groups: "no_groups",
  archived: "no_archived",
};

export function emptyKey(filter: ChatFilter, failed: boolean): TKey {
  return failed ? "error_load_chats" : EMPTY_TEXT[filter];
}

export function sortChats(chats: Chat[]): Chat[] {
  const activity = (c: Chat) => new Date(c.last_message?.created_at ?? c.created_at).getTime();
  return [...chats].sort((a, b) =>
    a.pinned === b.pinned ? activity(b) - activity(a) : a.pinned ? -1 : 1,
  );
}

export function selectChats(chats: Chat[], filter: ChatFilter): Chat[] {
  const sorted = sortChats(chats);
  if (filter === "archived") return sorted.filter((c) => c.archived);
  const active = sorted.filter((c) => !c.archived);
  if (filter === "unread") return active.filter((c) => c.unread_count > 0);
  if (filter === "groups") return active.filter((c) => c.type === "group");
  return active;
}

export function useOpenDirectChat() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (userId: string) => chatsService.openDirect(userId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: CHATS_KEY }),
  });
}

export function useCreateGroup() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ title, userIds }: { title: string; userIds: string[] }) =>
      chatsService.createGroup(title, userIds),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: CHATS_KEY }),
  });
}

export function useAddMembers(chatId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (userIds: string[]) => chatsService.addMembers(chatId, userIds),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: CHATS_KEY }),
  });
}

export function useRemoveMember(chatId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (userId: string) => chatsService.removeMember(chatId, userId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: CHATS_KEY }),
  });
}

function forgetChat(queryClient: QueryClient, chatId: string) {
  queryClient.setQueryData<Chat[]>(CHATS_KEY, (old) => old?.filter((c) => c.id !== chatId));
  queryClient.removeQueries({ queryKey: messagesKey(chatId) });
}

export function useLeaveGroup(chatId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (myId: string) => chatsService.removeMember(chatId, myId),
    onSuccess: () => forgetChat(queryClient, chatId),
  });
}

export function useRenameGroup(chatId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (title: string) => chatsService.rename(chatId, title),
    onSuccess: (chat) => {
      queryClient.setQueryData<Chat[]>(CHATS_KEY, (old) =>
        old?.map((c) => (c.id === chatId ? { ...c, title: chat.title } : c)),
      );
    },
  });
}

export function useSetChatStyle(chatId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (style: StylePreference) => chatsService.setStyle(chatId, style),
    onSuccess: (data) => {
      queryClient.setQueryData<Chat[]>(CHATS_KEY, (old) =>
        old?.map((chat) =>
          chat.id === chatId ? { ...chat, style_preference: data.style_preference } : chat,
        ),
      );
    },
  });
}

export function useSetChatTranslation(chatId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (enabled: boolean) => chatsService.setTranslation(chatId, enabled),
    onMutate: (enabled) => {
      queryClient.setQueryData<Chat[]>(CHATS_KEY, (old) =>
        old?.map((c) => (c.id === chatId ? { ...c, realtime_translation_enabled: enabled } : c)),
      );
    },
    onError: () => queryClient.invalidateQueries({ queryKey: CHATS_KEY }),
  });
}

export function useDeleteChat() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ chatId, scope }: { chatId: string; scope: DeleteScope }) =>
      chatsService.remove(chatId, scope),
    onMutate: ({ chatId }) => forgetChat(queryClient, chatId),
    onError: () => queryClient.invalidateQueries({ queryKey: CHATS_KEY }),
  });
}

export function useUndoableDeleteChat(windowMs = UNDO_DELETE_MS) {
  const queryClient = useQueryClient();
  const deleteChat = useDeleteChat();
  const [pendingIds, setPendingIds] = useState<string[]>([]);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const idsRef = useRef<string[]>([]);
  const scopeRef = useRef<DeleteScope>("everyone");

  const clearTimer = () => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
  };

  const commitNow = useCallback(() => {
    clearTimer();
    const scope = scopeRef.current;
    idsRef.current.forEach((chatId) => {
      forgetChat(queryClient, chatId);
      deleteChat.mutate({ chatId, scope });
    });
    idsRef.current = [];
    setPendingIds([]);
  }, [deleteChat, queryClient]);

  const schedule = useCallback(
    (chatIds: string[], scope: DeleteScope) => {
      commitNow();
      idsRef.current = chatIds;
      scopeRef.current = scope;
      setPendingIds(chatIds);
      timer.current = setTimeout(commitNow, windowMs);
    },
    [commitNow, windowMs],
  );

  const undo = useCallback(() => {
    clearTimer();
    idsRef.current = [];
    setPendingIds([]);
  }, []);

  const commitRef = useRef(commitNow);
  commitRef.current = commitNow;
  useEffect(() => () => commitRef.current(), []);

  return { pendingIds, schedule, undo };
}

export function useSetChatPinned() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ chatId, pinned }: { chatId: string; pinned: boolean }) =>
      chatsService.setPinned(chatId, pinned),
    onMutate: ({ chatId, pinned }) => {
      queryClient.setQueryData<Chat[]>(CHATS_KEY, (old) =>
        old?.map((c) => (c.id === chatId ? { ...c, pinned } : c)),
      );
    },
    onError: () => queryClient.invalidateQueries({ queryKey: CHATS_KEY }),
  });
}

export function useSetChatArchived() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ chatId, archived }: { chatId: string; archived: boolean }) =>
      chatsService.setArchived(chatId, archived),
    onMutate: ({ chatId, archived }) => {
      queryClient.setQueryData<Chat[]>(CHATS_KEY, (old) =>
        old?.map((c) => (c.id === chatId ? { ...c, archived } : c)),
      );
    },
    onError: () => queryClient.invalidateQueries({ queryKey: CHATS_KEY }),
  });
}

export function useMarkRead() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (chatId: string) => chatsService.markRead(chatId),
    onSuccess: (_data, chatId) => {
      queryClient.setQueryData<Chat[]>(CHATS_KEY, (old) =>
        old?.map((chat) => (chat.id === chatId ? { ...chat, unread_count: 0 } : chat)),
      );
    },
  });
}

export function chatTitle(
  chat: { title: string | null; type: string; participants: { id: string; display_name: string }[] },
  myId: string | undefined,
  t: (key: "chat_fallback_title" | "deleted_user") => string,
  aliases?: Map<string, string>,
): string {
  if (chat.title) return chat.title;
  if (chat.type !== "direct") return t("chat_fallback_title");
  const other = chat.participants.find((p) => p.id !== myId);
  if (other) return aliases?.get(other.id) ?? other.display_name;
  return t("deleted_user");
}
