import type { Message } from "@/types/chat";

const base = {
  chat_id: "c1",
  sender_id: "partner",
  source_lang: "uk",
  style: "auto" as const,
  reply_to_id: null,
  created_at: "2026-08-04T10:00:00Z",
  translated_text: null,
  translation_pending: false,
  deleted_at: null,
  reactions: [],
  attachment: null,
};

export const first: Message = { ...base, id: "m-1", original_text: "перше" };
export const second: Message = { ...base, id: "m-2", original_text: "друге" };
