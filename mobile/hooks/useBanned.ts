import { useSyncExternalStore } from "react";

import { isBanned, subscribeBanned } from "@/services/banned";

export function useBanned(): boolean {
  return useSyncExternalStore(subscribeBanned, isBanned, isBanned);
}
