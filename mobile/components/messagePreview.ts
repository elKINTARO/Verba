import type { TFunc } from "@/i18n/strings";
import { clock } from "@/services/clock";
import type { Attachment } from "@/types/attachment";
import type { Chat, LastMessage } from "@/types/chat";

export function lastMessageText(
  last: LastMessage,
  chat: Pick<Chat, "realtime_translation_enabled">,
  reader: { id: string; realtime_translation_enabled?: boolean } | null | undefined,
): string {
  const translating =
    reader?.realtime_translation_enabled !== false && chat.realtime_translation_enabled !== false;
  const mine = last.sender_id === reader?.id;
  return !mine && translating && last.translated_text ? last.translated_text : last.original_text;
}

export function groupSenderName(
  last: LastMessage,
  chat: Pick<Chat, "type" | "participants">,
  readerId: string | undefined,
  t: TFunc,
  aliases: Map<string, string>,
): string | null {
  if (chat.type !== "group" || last.deleted_at) return null;
  if (last.sender_id === readerId) return t("group_you");
  const alias = aliases.get(last.sender_id);
  if (alias) return alias;
  return chat.participants.find((p) => p.id === last.sender_id)?.display_name ?? null;
}

export function voiceLabel(durationMs: number | null | undefined): string {
  return `🎤 ${clock(durationMs ?? 0)}`;
}

export function previewText(
  message: { text: string; attachment?: Attachment | null; deleted?: boolean },
  t: TFunc,
): string {
  if (message.deleted) return t("message_deleted");
  if (message.text) return message.text;
  if (!message.attachment) return "";
  if (message.attachment.kind === "audio") return voiceLabel(message.attachment.duration_ms);
  return message.attachment.kind === "image"
    ? `📷 ${t("attach_photo")}`
    : `📎 ${message.attachment.file_name}`;
}
