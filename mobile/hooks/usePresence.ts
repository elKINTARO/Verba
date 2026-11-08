import { type QueryClient, useQuery } from "@tanstack/react-query";

import type { Frame } from "@/services/ws";

export const PRESENCE_KEY = ["presence"];

type PresenceMap = Record<string, boolean>;

export function applyPresenceFrame(queryClient: QueryClient, frame: Frame): boolean {
  if (frame.type === "presence.snapshot") {
    const map: PresenceMap = {};
    for (const id of frame.payload.online ?? []) map[id] = true;
    queryClient.setQueryData<PresenceMap>(PRESENCE_KEY, map);
    return true;
  }
  if (frame.type === "presence.update") {
    queryClient.setQueryData<PresenceMap>(PRESENCE_KEY, (old) => ({
      ...(old ?? {}),
      [frame.payload.user_id]: frame.payload.status === "online",
    }));
    return true;
  }
  return false;
}

export function forgetPresence(queryClient: QueryClient): void {
  queryClient.setQueryData<PresenceMap>(PRESENCE_KEY, {});
}

export function useIsOnline(userId: string | undefined): boolean {
  const { data } = useQuery<PresenceMap, Error, boolean>({
    queryKey: PRESENCE_KEY,
    queryFn: () => ({}),
    enabled: false,
    select: (map) => !!(userId && map?.[userId]),
  });
  return !!data;
}
