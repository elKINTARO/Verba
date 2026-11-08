import { apiFetch } from "@/services/api";
import type { UserSummary } from "@/types/user";

export const blocksService = {
  list() {
    return apiFetch<UserSummary[]>("/users/me/blocked", { auth: true });
  },

  block(userId: string) {
    return apiFetch<null>(`/users/${userId}/block`, { method: "POST", auth: true });
  },

  unblock(userId: string) {
    return apiFetch<null>(`/users/${userId}/block`, { method: "DELETE", auth: true });
  },
};
