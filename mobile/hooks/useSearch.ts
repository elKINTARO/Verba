import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { searchService } from "@/services/search";
import type { Chat, SearchResults } from "@/types/chat";

export const SEARCH_KEY = ["search"];

export const MIN_QUERY = 2;
export const MAX_QUERY = 200;
const DEBOUNCE_MS = 250;

export function useDebounced<T>(value: T, ms = DEBOUNCE_MS): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return settled;
}

export function useSearchMessages(query: string) {
  const term = query.trim();
  return useQuery<SearchResults>({
    queryKey: [...SEARCH_KEY, term],
    queryFn: () => searchService.messages(term),
    enabled: term.length >= MIN_QUERY,
    placeholderData: (previous) => previous,
  });
}

export function matchingChats(
  chats: Chat[] | undefined,
  query: string,
  titleOf: (chat: Chat) => string,
): Chat[] {
  const term = query.trim().toLocaleLowerCase();
  if (term.length < MIN_QUERY) return [];
  return (chats ?? []).filter((chat) => titleOf(chat).toLocaleLowerCase().includes(term));
}
