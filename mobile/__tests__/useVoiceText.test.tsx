import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react-native";
import React from "react";

import { patchVoiceMessage } from "@/hooks/voiceCache";
import { messagesKey } from "@/hooks/useMessages";
import { useVoiceText } from "@/hooks/useVoiceText";
import { ApiError } from "@/services/api";
import type { Message } from "@/types/chat";

const mockRequest = jest.fn();
jest.mock("@/services/voice", () => ({
  voiceService: { requestVoiceText: (...args: unknown[]) => mockRequest(...args) },
}));

const CHAT = "chat-1";

const voiceMessage = (transcript: unknown): Message =>
  ({
    id: "msg-1",
    chat_id: CHAT,
    sender_id: "other",
    source_lang: "en",
    original_text: "",
    translated_text: null,
    attachment: { id: "a-1", kind: "audio", transcript },
  }) as unknown as Message;

async function setup(transcript: unknown) {
  const queryClient = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  queryClient.setQueryData(messagesKey(CHAT), {
    pages: [{ messages: [voiceMessage(transcript)], next_cursor: null }],
    pageParams: [null],
  });
  const hook = await renderHook(() => useVoiceText(CHAT), {
    wrapper: ({ children }: { children: React.ReactNode }) => (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    ),
  });
  const read = (): any =>
    (queryClient.getQueryData(messagesKey(CHAT)) as any).pages[0].messages[0];
  return { hook, read, queryClient };
}

beforeEach(() => mockRequest.mockReset());

describe("useVoiceText", () => {
  it("shows pending at once and stores the server answer", async () => {
    mockRequest.mockResolvedValue({ status: "done", language: "en", text: "hi" });
    const { hook, read } = await setup(null);

    await act(async () => {
      await hook.result.current.mutateAsync("msg-1");
    });

    expect(mockRequest).toHaveBeenCalledWith(CHAT, "msg-1");
    expect(read().attachment.transcript).toMatchObject({ status: "done", text: "hi" });
  });

  it("does not let a late pending answer undo a frame that already finished it", async () => {
    let answer: (value: unknown) => void = () => {};
    mockRequest.mockImplementation(() => new Promise((resolve) => (answer = resolve)));
    const { hook, read, queryClient } = await setup(null);

    await act(async () => {
      hook.result.current.mutate("msg-1");
    });
    await act(async () => {
      patchVoiceMessage(queryClient, CHAT, "msg-1", () => ({
        transcript: { status: "done", language: "en", text: "hi" },
      }));
    });
    await act(async () => {
      answer({ status: "pending" });
    });

    expect(read().attachment.transcript).toMatchObject({ status: "done", text: "hi" });
  });

  it("asks only for the translation when the words are already there", async () => {
    mockRequest.mockImplementation(() => new Promise(() => {}));
    const { hook, read } = await setup({ status: "done", language: "en", text: "hi" });

    await act(async () => {
      hook.result.current.mutate("msg-1");
    });

    expect(read().translation_pending).toBe(true);
    expect(read().attachment.transcript.status).toBe("done");
  });

  it("remembers a spent budget without leaving a stuck spinner", async () => {
    mockRequest.mockRejectedValue(new ApiError(429, "voice_budget_spent", "limit"));
    const { hook, read } = await setup(null);

    await act(async () => {
      await hook.result.current.mutateAsync("msg-1").catch(() => {});
    });

    expect(read().voice_budget_spent).toBe(true);
    expect(read().attachment.transcript).toBeNull();
  });

  it("treats a vanished message as final", async () => {
    mockRequest.mockRejectedValue(new ApiError(404, "not_found", "gone"));
    const { hook, read } = await setup(null);

    await act(async () => {
      await hook.result.current.mutateAsync("msg-1").catch(() => {});
    });

    expect(read().attachment.transcript).toMatchObject({ status: "failed", failure: "message_gone" });
  });

  it("marks the translation failed when ordering it fails after the words are known", async () => {
    mockRequest.mockRejectedValue(new ApiError(503, "service_busy", "busy"));
    const { hook, read } = await setup({ status: "done", language: "en", text: "hi" });

    await act(async () => {
      await hook.result.current.mutateAsync("msg-1").catch(() => {});
    });

    expect(read()).toMatchObject({ translation_pending: false, translation_failed: true });
  });
});
