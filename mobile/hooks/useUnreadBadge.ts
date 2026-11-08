import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { AppState } from "react-native";

import { useSession } from "@/hooks/useAuth";
import { CHATS_KEY } from "@/hooks/useChats";
import { showUnreadOnIcon, unreadTotal } from "@/services/notifications";
import type { Chat } from "@/types/chat";

export function useUnreadBadge() {
  const queryClient = useQueryClient();
  const { data: user } = useSession();
  const userId = user?.id;

  useEffect(() => {
    if (!userId) return;
    let shown: number | null = null;
    const show = () => {
      const chats = queryClient.getQueryData<Chat[]>(CHATS_KEY);
      if (!chats) return;
      const total = unreadTotal(chats);
      if (total === shown) return;
      shown = total;
      void showUnreadOnIcon(total);
    };
    show();
    const unsubscribe = queryClient.getQueryCache().subscribe((event) => {
      if (event.query.queryKey[0] === CHATS_KEY[0]) show();
    });
    const foreground = AppState.addEventListener("change", (state) => {
      if (state !== "active") return;
      shown = null;
      show();
    });
    return () => {
      unsubscribe();
      foreground.remove();
      void showUnreadOnIcon(0);
    };
  }, [userId, queryClient]);
}
