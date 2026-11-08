import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react-native";
import React from "react";

const mockRequest = jest.fn();
jest.mock("@/services/attachments", () => ({
  requestDocumentTranslation: (id: string) => mockRequest(id),
}));

import { CHATS_KEY } from "@/hooks/useChats";
import { useDocumentTranslation } from "@/hooks/useDocumentTranslation";
import { messagesKey } from "@/hooks/useMessages";

const CHAT = "chat-1";
const DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";

let active: QueryClient | null = null;
let mounted: { unmount: () => void } | null = null;

async function seeded() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  active = queryClient;
  const attachment = {
    id: "att-doc",
    kind: "file",
    file_name: "Договір.docx",
    content_type: DOCX,
    size_bytes: 42_000,
    translation: null,
  };
  queryClient.setQueryData(messagesKey(CHAT), {
    pages: [{ messages: [{ id: "msg-1", chat_id: CHAT, attachment }], next_cursor: null }],
    pageParams: [null],
  });
  queryClient.setQueryData(CHATS_KEY, [
    { id: CHAT, last_message: { id: "msg-1", attachment } },
  ]);

  const rendered = await renderHook(() => useDocumentTranslation(CHAT), {
    wrapper: ({ children }: { children: React.ReactNode }) => (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    ),
  });

  const onBubble = () =>
    (queryClient.getQueryData(messagesKey(CHAT)) as any).pages[0].messages[0].attachment
      .translation;
  const inList = () => (queryClient.getQueryData(CHATS_KEY) as any)[0].last_message.attachment
    .translation;

  mounted = rendered;
  return { result: rendered.result, onBubble, inList, queryClient };
}

beforeEach(() => jest.clearAllMocks());

afterEach(() => {
  mounted?.unmount();
  mounted = null;
  active?.getMutationCache().clear();
  active?.clear();
  active?.unmount();
  active = null;
});

it("asks about the file and nothing else — never about a language", async () => {
  mockRequest.mockResolvedValue({ status: "pending", target_lang: "uk" });
  const { result } = await seeded();

  result.current.mutate({ messageId: "msg-1", attachmentId: "att-doc" });

  await waitFor(() => expect(mockRequest).toHaveBeenCalledWith("att-doc"));
  expect(mockRequest).toHaveBeenCalledTimes(1);
});

it("shows the state the server reports, on the bubble and in the list", async () => {
  mockRequest.mockResolvedValue({ status: "pending", target_lang: "uk" });
  const { result, onBubble, inList } = await seeded();

  result.current.mutate({ messageId: "msg-1", attachmentId: "att-doc" });

  await waitFor(() => expect(onBubble()).toEqual({ status: "pending", target_lang: "uk" }));
  expect(inList()).toEqual({ status: "pending", target_lang: "uk" });
});

it("shows done at once when somebody else had already asked", async () => {
  mockRequest.mockResolvedValue({
    status: "done",
    target_lang: "uk",
    file_name: "Договір.uk.docx",
    content_type: DOCX,
  });
  const { result, onBubble } = await seeded();

  result.current.mutate({ messageId: "msg-1", attachmentId: "att-doc" });

  await waitFor(() => expect(onBubble().status).toBe("done"));
  expect(onBubble().file_name).toBe("Договір.uk.docx");
});

it("leaves the bubble offering the button when the server refuses", async () => {
  mockRequest.mockRejectedValue(new Error("budget spent"));
  const { result, onBubble } = await seeded();

  result.current.mutate({ messageId: "msg-1", attachmentId: "att-doc" });

  await waitFor(() => expect(result.current.isError).toBe(true));
  expect(onBubble()).toBeNull();
});

it("writes onto the file that was asked about, not another on the same message", async () => {
  mockRequest.mockResolvedValue({ status: "pending", target_lang: "uk" });
  const { result, onBubble, inList } = await seeded();

  result.current.mutate({ messageId: "msg-1", attachmentId: "some-other-file" });

  await waitFor(() => expect(result.current.isSuccess).toBe(true));
  expect(onBubble()).toBeNull();
  expect(inList()).toBeNull();
});
