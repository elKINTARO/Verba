import React from "react";

import { MessageBubble } from "@/components/MessageBubble";
import { VoiceTranscript } from "@/components/VoiceTranscript";
import type { BubbleRect } from "@/components/MessageActions";
import { previewText } from "@/components/messagePreview";
import { type QuotableMessage, resolveQuote } from "@/components/replyQuote";
import { useTheme } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import type { Attachment } from "@/types/attachment";
import type { Message } from "@/types/chat";

export type MessageRowActions = {
  openAttachment: (attachment: Attachment) => void;
  translateDocument: (messageId: string, attachment: Attachment) => void;
  openDocumentTranslation: (attachment: Attachment) => void;
  showDocument: (messageId: string) => void;
  openReaction: (message: Message, emoji: string) => void;
  openActions: (message: Message, rect: BubbleRect | null) => void;
  quickReact: (message: Message) => void;
  requestTranslation: (messageId: string) => void;
  requestVoiceText: (messageId: string) => void;
};

export const MessageRow = React.memo(function MessageRow({
  message,
  quoted,
  own,
  isGroup,
  myId,
  readingLanguage,
  partnerLanguage,
  preferOriginal,
  read,
  highlighted,
  nameOf,
  onJump,
  actions,
}: {
  message: Message;
  quoted: QuotableMessage | null;
  own: boolean;
  isGroup: boolean;
  myId: string | undefined;
  readingLanguage: string | undefined;
  partnerLanguage: string | undefined;
  preferOriginal: boolean;
  read: boolean;
  highlighted: boolean;
  nameOf: (senderId: string) => string;
  onJump: (messageId: string) => void;
  actions: MessageRowActions;
}) {
  const t = useT();
  const { colors } = useTheme();
  const attachment = message.attachment;
  const quote = quoteOf(message, quoted, { myId, preferOriginal }, nameOf, t, onJump);
  const couldTranslate =
    !own &&
    !message.translated_text &&
    message.source_lang !== readingLanguage &&
    attachment?.kind !== "audio";

  return (
    <MessageBubble
      text={message.original_text}
      createdAt={message.created_at}
      own={own}
      translatedText={message.translated_text}
      sourceLang={message.source_lang}
      targetLang={own && !isGroup ? partnerLanguage : undefined}
      senderName={isGroup ? nameOf(message.sender_id) : null}
      deleted={!!message.deleted_at}
      attachment={attachment}
      onOpenAttachment={attachment ? () => actions.openAttachment(attachment) : undefined}
      onTranslateDocument={
        attachment ? () => actions.translateDocument(message.id, attachment) : undefined
      }
      onOpenDocumentTranslation={
        attachment ? () => actions.openDocumentTranslation(attachment) : undefined
      }
      onShowDocument={attachment ? () => actions.showDocument(message.id) : undefined}
      quote={quote}
      extra={
        !own && attachment?.kind === "audio" && !message.deleted_at ? (
          <VoiceTranscript
            transcript={attachment.transcript}
            sourceLang={message.source_lang}
            translatedText={message.translated_text}
            translationPending={!!message.translation_pending}
            translationFailed={!!message.translation_failed}
            budgetSpent={!!message.voice_budget_spent}
            onShow={() => actions.requestVoiceText(message.id)}
            onRetry={() => actions.requestVoiceText(message.id)}
            onTranslate={() => actions.requestTranslation(message.id)}
          />
        ) : null
      }
      highlighted={highlighted}
      edited={!!message.edited_at}
      read={read}
      reactions={message.reactions}
      myId={myId}
      onOpenReaction={(emoji) => actions.openReaction(message, emoji)}
      onOpenActions={
        !message.deleted_at
          ? (rect: BubbleRect | null) => actions.openActions(message, rect)
          : undefined
      }
      onQuickReact={() => actions.quickReact(message)}
      preferOriginal={preferOriginal}
      translating={couldTranslate && !!message.translation_pending && !preferOriginal}
      onTranslate={
        couldTranslate && !message.translation_pending
          ? () => actions.requestTranslation(message.id)
          : undefined
      }
    />
  );
});

function quoteOf(
  message: Message,
  quoted: QuotableMessage | null,
  reader: { myId: string | undefined; preferOriginal: boolean },
  nameOf: (senderId: string) => string,
  t: ReturnType<typeof useT>,
  onJump: (messageId: string) => void,
) {
  const replyToId = message.reply_to_id;
  const quote = resolveQuote(replyToId, quoted ? [quoted] : [], reader);
  if (!quote) return null;
  if (quote.kind === "missing") return { author: "", text: t("reply_unavailable"), muted: true };
  const onPress = replyToId ? () => onJump(replyToId) : undefined;
  if (quote.kind === "deleted") {
    return { author: nameOf(quote.senderId), text: t("message_deleted"), muted: true, onPress };
  }
  return {
    author: nameOf(quote.senderId),
    text: previewText({ text: quote.text, attachment: quote.attachment }, t),
    onPress,
  };
}
