import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { CHATS_KEY } from "@/hooks/useChats";
import { blocksService } from "@/services/blocks";

export const BLOCKED_KEY = ["blocked"];

export function useBlockedUsers() {
  return useQuery({ queryKey: BLOCKED_KEY, queryFn: blocksService.list });
}

export function useIsBlocked(userId: string | undefined): boolean {
  const { data } = useBlockedUsers();
  return !!userId && !!data?.some((person) => person.id === userId);
}

function useRefreshBlocks() {
  const queryClient = useQueryClient();
  return () => {
    queryClient.invalidateQueries({ queryKey: BLOCKED_KEY });
    queryClient.invalidateQueries({ queryKey: CHATS_KEY });
  };
}

export function useBlockUser() {
  const refresh = useRefreshBlocks();
  return useMutation({
    mutationFn: (userId: string) => blocksService.block(userId),
    onSuccess: refresh,
  });
}

export function useUnblockUser() {
  const refresh = useRefreshBlocks();
  return useMutation({
    mutationFn: (userId: string) => blocksService.unblock(userId),
    onSuccess: refresh,
  });
}
