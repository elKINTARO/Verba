import { useEffect, useRef, useState } from "react";

import { chatSocket } from "@/services/ws";

const TYPING_THROTTLE_MS = 2500;
const TYPING_SHOW_MS = 4000;

export function useSendTyping(chatId: string): () => void {
  const lastSentAt = useRef(0);
  return () => {
    const now = Date.now();
    if (now - lastSentAt.current < TYPING_THROTTLE_MS) return;
    lastSentAt.current = now;
    chatSocket.send({ type: "typing", payload: { chat_id: chatId } });
  };
}

export function useWhoIsTyping(chatId: string, myId: string | undefined): string[] {
  const [typing, setTyping] = useState<string[]>([]);

  useEffect(() => {
    const timers = new Map<string, ReturnType<typeof setTimeout>>();
    const stop = (userId: string) => {
      const timer = timers.get(userId);
      if (!timer) return;
      clearTimeout(timer);
      timers.delete(userId);
      setTyping((current) => current.filter((id) => id !== userId));
    };
    const unsubscribe = chatSocket.subscribe((frame) => {
      if (frame.payload?.chat_id !== chatId) return;
      const userId = frame.type === "typing" ? frame.payload.user_id : frame.payload.sender_id;
      if (typeof userId !== "string" || userId === myId) return;
      if (frame.type === "typing") {
        const timer = timers.get(userId);
        if (timer) clearTimeout(timer);
        timers.set(userId, setTimeout(() => stop(userId), TYPING_SHOW_MS));
        setTyping((current) => (current.includes(userId) ? current : [...current, userId]));
        return;
      }
      if (frame.type === "message.new") stop(userId);
    });
    return () => {
      unsubscribe();
      timers.forEach(clearTimeout);
      setTyping([]);
    };
  }, [chatId, myId]);

  return typing;
}
