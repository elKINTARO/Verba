import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback } from "react";

import type { PendingMessage } from "@/types/chat";

export const ACK_TIMEOUT_MS = 20_000;

export const pendingKey = (chatId: string) => ["pending", chatId];

type Update = PendingMessage[] | ((old: PendingMessage[]) => PendingMessage[]);

export function usePending(chatId: string) {
  const queryClient = useQueryClient();
  const { data } = useQuery<PendingMessage[]>({
    queryKey: pendingKey(chatId),
    queryFn: () => [],
    enabled: false,
    initialData: [],
    gcTime: Infinity,
  });

  const setPending = useCallback(
    (update: Update) => {
      queryClient.setQueryData<PendingMessage[]>(pendingKey(chatId), (old) => {
        const current = old ?? [];
        return typeof update === "function" ? update(current) : update;
      });
    },
    [queryClient, chatId],
  );

  return [data ?? [], setPending] as const;
}
