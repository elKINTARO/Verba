import { useQueryClient } from "@tanstack/react-query";
import { useCallback } from "react";

import { QUICK_REACTION } from "@/constants/reactions";
import { messagesKey, updateMessagePages } from "@/hooks/useMessages";
import { chatSocket } from "@/services/ws";
import type { Reaction } from "@/types/chat";

export function quickToggle(mine: string | null): string | null {
  return mine ? null : QUICK_REACTION;
}

export function myReaction(groups: Reaction[] | undefined, myId: string | undefined) {
  if (!myId) return null;
  return groups?.find((g) => g.user_ids.includes(myId))?.emoji ?? null;
}

export function applyMine(
  groups: Reaction[] | undefined,
  myId: string,
  emoji: string | null,
): Reaction[] {
  const without = (groups ?? [])
    .map((g) => ({ ...g, user_ids: g.user_ids.filter((id) => id !== myId) }))
    .filter((g) => g.user_ids.length > 0);
  if (!emoji) return without;
  const existing = without.find((g) => g.emoji === emoji);
  if (existing) {
    existing.user_ids = [...existing.user_ids, myId];
    return without;
  }
  return [...without, { emoji, user_ids: [myId] }];
}

export function useSetReaction(chatId: string, myId: string | undefined) {
  const queryClient = useQueryClient();

  return useCallback(
    (messageId: string, emoji: string | null) => {
      if (!myId) return false;
      const sent = chatSocket.send({
        type: "reaction.set",
        payload: { message_id: messageId, emoji },
      });
      if (!sent) return false;

      updateMessagePages(queryClient, messagesKey(chatId), (old) => ({
        ...old,
        pages: old.pages.map((page) => ({
          ...page,
          messages: page.messages.map((m) =>
            m.id === messageId ? { ...m, reactions: applyMine(m.reactions, myId, emoji) } : m,
          ),
        })),
      })
      );
      return true;
    },
    [chatId, myId, queryClient],
  );
}
