import {
  type InfiniteData,
  type Query,
  type QueryClient,
  type QueryKey,
  useInfiniteQuery,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";

import { messagesService, type MessageWindow } from "@/services/messages";
import type { DeleteScope, Message, MessagePage } from "@/types/chat";

export const MESSAGES_KEY = ["messages"];

export const messagesKey = (chatId: string) => [...MESSAGES_KEY, chatId];

export const messagesWindowKey = (chatId: string, around: string) => [
  ...messagesKey(chatId),
  "around",
  around,
];

type PagesUpdate = (old: InfiniteData<MessagePage>) => InfiniteData<MessagePage>;

export function updateMessagePages(
  queryClient: QueryClient,
  queryKey: QueryKey,
  update: PagesUpdate,
  exact = false,
) {
  updateCached(queryClient, queryKey, update, exact);
}

export function updateCached<T>(
  queryClient: QueryClient,
  queryKey: QueryKey,
  update: (old: T) => T,
  exact = false,
) {
  const cache = queryClient.getQueryCache();
  for (const query of cache.findAll({ queryKey, exact })) {
    queryClient.setQueryData<T>(query.queryKey, (old) => old && update(old));
    if (query.state.fetchStatus === "fetching") reapplyWhenFetched(queryClient, query, update);
  }
}

function reapplyWhenFetched<T>(queryClient: QueryClient, query: Query, update: (old: T) => T) {
  const cache = queryClient.getQueryCache();
  const unsubscribe = cache.subscribe((event) => {
    if (event.query !== query) return;
    if (event.type === "removed") {
      unsubscribe();
      return;
    }
    if (query.state.fetchStatus === "fetching") return;
    unsubscribe();
    queryClient.setQueryData<T>(query.queryKey, (old) => old && update(old));
  });
}

export function useMessages(chatId: string, around?: string | null) {
  return useInfiniteQuery<MessagePage, Error, InfiniteData<MessagePage>, unknown[], MessageWindow>({
    queryKey: around ? messagesWindowKey(chatId, around) : messagesKey(chatId),
    queryFn: ({ pageParam }) => messagesService.list(chatId, pageParam),
    initialPageParam: around ? { around } : {},
    getNextPageParam: (lastPage) =>
      lastPage.next_cursor ? { cursor: lastPage.next_cursor } : undefined,
    getPreviousPageParam: (firstPage) =>
      firstPage.prev_cursor ? { after: firstPage.prev_cursor } : undefined,
    placeholderData: (previous, previousQuery) =>
      previousQuery?.queryKey[1] === chatId ? previous : undefined,
  });
}

export function useDeleteMessage(chatId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ messageId, scope }: { messageId: string; scope: DeleteScope }) =>
      messagesService.remove(chatId, messageId, scope),
    onSuccess: (_data, { messageId, scope }) => {
      if (scope !== "me") return;
      updateMessagePages(queryClient, messagesKey(chatId), (old) => ({
        ...old,
        pages: old.pages.map((page) => ({
          ...page,
          messages: page.messages.filter((m) => m.id !== messageId),
        })),
      }));
    },
  });
}

export const EDIT_WINDOW_MS = 15 * 60 * 1000;

export function canEdit(message: Message, myId: string | undefined, now = Date.now()): boolean {
  if (message.sender_id !== myId || message.deleted_at) return false;
  if (message.attachment?.kind === "audio") return false;
  return now - new Date(message.created_at).getTime() <= EDIT_WINDOW_MS;
}

export function useEditMessage(chatId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ messageId, text }: { messageId: string; text: string }) =>
      messagesService.edit(chatId, messageId, text),
    onSuccess: (edited) => {
      updateMessagePages(queryClient, messagesKey(chatId), (old) => ({
        ...old,
        pages: old.pages.map((page) => ({
          ...page,
          messages: page.messages.map((m) => (m.id === edited.id ? edited : m)),
        })),
      }));
    },
  });
}

export function useRequestTranslation(chatId: string) {
  const queryClient = useQueryClient();
  const setPending = (messageId: string, pending: boolean) =>
    updateMessagePages(queryClient, messagesKey(chatId), (old) => ({
      ...old,
      pages: old.pages.map((page) => ({
        ...page,
        messages: page.messages.map((m) =>
          m.id === messageId
            ? { ...m, translation_pending: pending, ...(pending && { translation_failed: false }) }
            : m,
        ),
      })),
    }));

  return useMutation({
    mutationFn: (messageId: string) => messagesService.requestTranslation(chatId, messageId),
    onMutate: (messageId) => setPending(messageId, true),
    onError: (_err, messageId) => setPending(messageId, false),
  });
}
