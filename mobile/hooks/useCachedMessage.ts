import { type InfiniteData, useQueryClient } from "@tanstack/react-query";
import { useCallback, useSyncExternalStore } from "react";

import { messagesKey } from "@/hooks/useMessages";
import type { Message, MessagePage } from "@/types/chat";

// One message out of whatever pages of its chat are already loaded, kept live:
// the socket patches those pages when a translation finishes, and this follows.
// Nothing is fetched; a screen opened from a message always has it cached.
export function useCachedMessage(chatId: string, messageId: string): Message | null {
  const queryClient = useQueryClient();
  const cache = queryClient.getQueryCache();

  const read = useCallback(() => {
    for (const [, data] of queryClient.getQueriesData<InfiniteData<MessagePage>>({
      queryKey: messagesKey(chatId),
    })) {
      for (const page of data?.pages ?? []) {
        const found = page.messages.find((message) => message.id === messageId);
        if (found) return found;
      }
    }
    return null;
  }, [queryClient, chatId, messageId]);

  // Only changes to this chat's pages: observers coming and going elsewhere fire
  // during other components' renders, and re-rendering on those is an error.
  const subscribe = useCallback(
    (notify: () => void) =>
      cache.subscribe((event) => {
        const [root, chat] = event.query.queryKey;
        if (event.type === "observerAdded" || event.type === "observerRemoved") return;
        if (root === messagesKey(chatId)[0] && chat === chatId) notify();
      }),
    [cache, chatId],
  );

  return useSyncExternalStore(subscribe, read, read);
}
