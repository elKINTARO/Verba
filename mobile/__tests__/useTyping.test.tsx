import { act, renderHook } from "@testing-library/react-native";

import { useSendTyping, useWhoIsTyping } from "@/hooks/useTyping";
import { chatSocket } from "@/services/ws";

const CHAT = "chat-1";
const ME = "user-me";
const OTHER = "user-other";

const listeners: ((frame: unknown) => void)[] = [];
const sent: unknown[] = [];

jest.mock("@/services/ws", () => ({
  chatSocket: {
    send: jest.fn((frame) => {
      sent.push(frame);
      return true;
    }),
    subscribe: jest.fn((fn) => {
      listeners.push(fn);
      return () => listeners.splice(listeners.indexOf(fn), 1);
    }),
  },
}));

const emit = (frame: unknown) => act(() => listeners.forEach((fn) => fn(frame)));
const advance = (ms: number) => act(() => jest.advanceTimersByTime(ms));
const typingFrame = { type: "typing", payload: { chat_id: CHAT, user_id: OTHER } };

beforeEach(() => {
  jest.useFakeTimers();
  listeners.length = 0;
  sent.length = 0;
  (chatSocket.send as jest.Mock).mockClear();
});

afterEach(() => {
  jest.useRealTimers();
});

describe("useWhoIsTyping", () => {
  it("turns on for a typing frame in this chat and off after the timeout", async () => {
    const { result } = await renderHook(() => useWhoIsTyping(CHAT, ME));
    expect(result.current).toEqual([]);

    await emit(typingFrame);
    expect(result.current).toEqual([OTHER]);

    await advance(4100);
    expect(result.current).toEqual([]);
  });

  it("stays up while frames keep arriving", async () => {
    const { result } = await renderHook(() => useWhoIsTyping(CHAT, ME));

    await emit(typingFrame);
    await advance(2500);
    await emit(typingFrame);
    await advance(2500);
    expect(result.current).toEqual([OTHER]);
  });

  it("ignores typing in a different chat", async () => {
    const { result } = await renderHook(() => useWhoIsTyping(CHAT, ME));
    await emit({ type: "typing", payload: { chat_id: "chat-2", user_id: OTHER } });
    expect(result.current).toEqual([]);
  });

  it("clears when the partner's message arrives", async () => {
    const { result } = await renderHook(() => useWhoIsTyping(CHAT, ME));
    await emit(typingFrame);

    await emit({ type: "message.new", payload: { chat_id: CHAT, sender_id: OTHER } });
    expect(result.current).toEqual([]);
  });

  it("does NOT clear when my own message arrives mid-their-typing", async () => {
    const { result } = await renderHook(() => useWhoIsTyping(CHAT, ME));
    await emit(typingFrame);

    await emit({ type: "message.new", payload: { chat_id: CHAT, sender_id: ME } });
    expect(result.current).toEqual([OTHER]);
  });
});

describe("useSendTyping", () => {
  it("sends one frame per throttle window, not one per keystroke", async () => {
    const { result } = await renderHook(() => useSendTyping(CHAT));

    result.current();
    result.current();
    result.current();
    expect(sent).toHaveLength(1);
    expect(sent[0]).toEqual({ type: "typing", payload: { chat_id: CHAT } });

    await advance(2600);
    result.current();
    expect(sent).toHaveLength(2);
  });
});

describe("who is typing in a group", () => {
  const THIRD = "user-third";
  const typing = (userId: string) => ({ type: "typing", payload: { chat_id: CHAT, user_id: userId } });

  it("keeps everyone who is typing, each on their own clock", async () => {
    const { result } = await renderHook(() => useWhoIsTyping(CHAT, ME));

    await emit(typing(OTHER));
    await advance(2000);
    await emit(typing(THIRD));
    expect(result.current).toEqual([OTHER, THIRD]);

    await advance(2100);
    expect(result.current).toEqual([THIRD]);
  });

  it("drops only the person whose message arrived", async () => {
    const { result } = await renderHook(() => useWhoIsTyping(CHAT, ME));
    await emit(typing(OTHER));
    await emit(typing(THIRD));

    await emit({ type: "message.new", payload: { chat_id: CHAT, sender_id: THIRD } });

    expect(result.current).toEqual([OTHER]);
  });

  it("never lists me, even if my own typing comes back to me", async () => {
    const { result } = await renderHook(() => useWhoIsTyping(CHAT, ME));

    await emit(typing(ME));

    expect(result.current).toEqual([]);
  });
});
