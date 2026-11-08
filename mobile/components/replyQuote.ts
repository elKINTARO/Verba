import type { Attachment } from "@/types/attachment";

export interface QuotableMessage {
  id: string;
  sender_id: string;
  original_text: string;
  translated_text: string | null;
  deleted_at: string | null;
  attachment?: Attachment | null;
}

export type Quote =
  | { kind: "text"; senderId: string; text: string; attachment?: Attachment | null }
  | { kind: "deleted"; senderId: string }
  | { kind: "missing" };

export function readerText(
  message: Pick<QuotableMessage, "sender_id" | "original_text" | "translated_text">,
  reader: { myId?: string; preferOriginal?: boolean },
): string {
  const own = message.sender_id === reader.myId;
  const showTranslation = !own && !!message.translated_text && !reader.preferOriginal;
  return showTranslation ? message.translated_text! : message.original_text;
}

export function quoteIndex(messages: QuotableMessage[]): Map<string, QuotableMessage> {
  return new Map(messages.map((m) => [m.id, m] as const));
}

export function resolveQuote(
  replyToId: string | null | undefined,
  source: QuotableMessage[] | ReadonlyMap<string, QuotableMessage>,
  reader: { myId?: string; preferOriginal?: boolean },
): Quote | null {
  if (!replyToId) return null;

  const target =
    source instanceof Map
      ? source.get(replyToId)
      : (source as QuotableMessage[]).find((m) => m.id === replyToId);
  if (!target) return { kind: "missing" };
  if (target.deleted_at) return { kind: "deleted", senderId: target.sender_id };

  return {
    kind: "text",
    senderId: target.sender_id,
    text: readerText(target, reader),
    attachment: target.attachment,
  };
}
