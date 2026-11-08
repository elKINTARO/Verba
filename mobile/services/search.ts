import { apiFetch } from "@/services/api";
import type { SearchResults } from "@/types/chat";

export const searchService = {
  messages(query: string) {
    return apiFetch<SearchResults>(`/chats/search?q=${encodeURIComponent(query)}`, { auth: true });
  },
};
