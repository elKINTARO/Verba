import { Stack, useIsFocused, useLocalSearchParams, useRouter } from "expo-router";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ActivityIndicator,
  Animated,
  FlatList,
  Keyboard,
  KeyboardAvoidingView,
  Pressable,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Icon } from "@/components/Icon";
import { BlockedBar } from "@/components/BlockedBar";
import { ChatHeader } from "@/components/ChatHeader";
import { TypingDots } from "@/components/TypingDots";
import { Composer } from "@/components/Composer";
import { buildRows, indexOfMessage, startOfDay, type ChatRow } from "@/components/chatRows";
import { MessageActions, type BubbleRect } from "@/components/MessageActions";
import { previewText } from "@/components/messagePreview";
import { quoteIndex, readerText, resolveQuote } from "@/components/replyQuote";
import { SystemEvent } from "@/components/SystemEvent";
import { HIGHLIGHT_TOTAL_MS, MessageBubble } from "@/components/MessageBubble";
import { MessageRow } from "@/components/MessageRow";
import { bubble, pill, radius, spacing, type, type ThemeColors, font } from "@/constants/theme";
import { ActionSheet } from "@/components/ActionSheet";
import { ReportContentSheet, type ReportedMessage } from "@/components/ReportContentSheet";
import { ReportTranslationSheet } from "@/components/ReportTranslationSheet";
import { StylePicker } from "@/components/StylePicker";
import { useSession } from "@/hooks/useAuth";
import { useGoBack } from "@/hooks/useGoBack";
import { ACK_TIMEOUT_MS, usePending } from "@/hooks/usePending";
import { useAliases } from "@/hooks/useContacts";
import { useBlockUser, useUnblockUser } from "@/hooks/useBlocks";
import { useConfirm } from "@/hooks/useConfirm";
import { chatTitle, useChats, useMarkRead, useSetChatStyle } from "@/hooks/useChats";
import {
  canEdit,
  useDeleteMessage,
  useEditMessage,
  useMessages,
  useRequestTranslation,
} from "@/hooks/useMessages";
import { useVoiceText } from "@/hooks/useVoiceText";
import { useDocumentTranslation } from "@/hooks/useDocumentTranslation";
import { myReaction, quickToggle, useSetReaction } from "@/hooks/useReactions";
import { useIsOnline } from "@/hooks/usePresence";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { useSendTyping, useWhoIsTyping } from "@/hooks/useTyping";
import { useT, useUiLang } from "@/i18n/useT";
import { apiErrorText } from "@/services/api";
import { copyText } from "@/services/clipboard";
import { shareAttachment, shareTranslation } from "@/services/attachments";
import { reportError } from "@/services/errorReporting";
import { readsInOriginal } from "@/services/readsInOriginal";
import { feelPick } from "@/services/haptics";
import { closeChat, openChat } from "@/services/notifications";
import { chatSocket } from "@/services/ws";
import type { Attachment } from "@/types/attachment";
import type { Message, PendingMessage } from "@/types/chat";
import { REPLY_ICON } from "@/services/layoutDirection";

function newClientMsgId() {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

const MS_PER_DAY = 86_400_000;
const SCROLL_RETRY_MS = 120;
const NEWER_EDGE_PX = 240;
const SHOW_LATEST_PX = 400;
const SWAP_AFTER_SCROLL_MS = 300;
const NOTICE_HOLD_MS = 1200;
const NOTICE_FADE_MS = 600;

const WINDOW_SCREENS = 9;

const ABOVE_THE_COMPOSER = 96;

const KEEP_THE_READERS_PLACE = {
  minIndexForVisible: 0,
  autoscrollToTopThreshold: SHOW_LATEST_PX,
};

const FIRST_BATCH = 15;

function FadingNotice({ text, onDone }: { text: string; onDone: () => void }) {
  const styles = useThemedStyles(makeStyles);
  const opacity = useRef(new Animated.Value(1)).current;

  useEffect(() => {
    const fade = Animated.timing(opacity, {
      toValue: 0,
      duration: NOTICE_FADE_MS,
      delay: NOTICE_HOLD_MS,
      useNativeDriver: true,
    });
    fade.start(({ finished }) => {
      if (finished) onDone();
    });
    return () => fade.stop();
  }, [opacity]);

  return <Animated.Text style={[styles.notice, { opacity }]}>{text}</Animated.Text>;
}

function DateDivider({ iso }: { iso: string }) {
  const t = useT();
  const uiLang = useUiLang();
  const styles = useThemedStyles(makeStyles);
  const today = startOfDay(new Date().toISOString());
  const daysAgo = Math.round((today - startOfDay(iso)) / MS_PER_DAY);
  const label =
    daysAgo === 0
      ? t("today")
      : daysAgo === 1
        ? t("yesterday")
        : new Date(iso).toLocaleDateString(uiLang, { day: "numeric", month: "long" });

  return (
    <View style={styles.dividerWrap}>
      <Text style={styles.dividerText}>{label}</Text>
    </View>
  );
}

export default function ChatScreen() {
  const { chatId, around } = useLocalSearchParams<{ chatId: string; around?: string }>();
  return <ChatView chatId={chatId} around={around} />;
}

// The conversation itself. On a phone it is a route of its own; on a wide
// screen the chat list shows it beside itself, passing onClose so "back"
// and "the chat is gone" clear the pane instead of leaving the list.
export function ChatView({
  chatId,
  around,
  onClose,
  onLeaveAround,
}: {
  chatId: string;
  around?: string;
  onClose?: () => void;
  // Embedded only: drop the jump-to-message anchor and show the latest
  // messages, the way the route does it by replacing its own URL.
  onLeaveAround?: () => void;
}) {
  const { data: user } = useSession();
  const { data: chats, isFetching: chatsFetching } = useChats();
  const routeBack = useGoBack("/");
  const goBack = onClose ?? routeBack;
  const router = useRouter();
  const leaveAround = useCallback(() => {
    if (onLeaveAround) onLeaveAround();
    else router.replace(`/chat/${chatId}`);
  }, [onLeaveAround, router, chatId]);
  const {
    data,
    isLoading,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
    fetchPreviousPage,
    hasPreviousPage,
    isFetchingPreviousPage,
  } = useMessages(chatId, around);
  const markRead = useMarkRead();
  const [pending, setPending] = usePending(chatId);
  const [sendError, setSendError] = useState<string | null>(null);
  const [stylePickerOpen, setStylePickerOpen] = useState(false);
  const setChatStyle = useSetChatStyle(chatId);
  const requestTranslation = useRequestTranslation(chatId);
  const voiceText = useVoiceText(chatId);
  const deleteMessage = useDeleteMessage(chatId);
  const editMessage = useEditMessage(chatId);
  const setReaction = useSetReaction(chatId, user?.id);
  const [deleteTarget, setDeleteTarget] = useState<string | null>(null);
  const [contentReportTarget, setContentReportTarget] = useState<ReportedMessage | null>(null);
  const [reportTarget, setReportTarget] = useState<string | null>(null);
  const [actionTarget, setActionTarget] = useState<Message | null>(null);
  const [actionRect, setActionRect] = useState<BubbleRect | null>(null);
  const [reactionTarget, setReactionTarget] = useState<{
    emoji: string;
    userIds: string[];
    messageId: string;
  } | null>(null);
  const [replyTo, setReplyTo] = useState<Message | null>(null);
  const [editing, setEditing] = useState<Message | null>(null);
  const [highlightId, setHighlightId] = useState<string | null>(null);
  const [scrolledUp, setScrolledUp] = useState(false);
  const [notice, setNotice] = useState<{ text: string; seq: number } | null>(null);
  const listRef = useRef<FlatList<ChatRow>>(null);
  const highlightTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const swapTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const scrollRetry = useRef<ReturnType<typeof setTimeout> | null>(null);
  const noticeSeq = useRef(0);
  const aliases = useAliases();
  const rowsRef = useRef<ChatRow[]>([]);
  const jumpedTo = useRef<string | null>(null);

  useEffect(() => {
    if (!around || jumpedTo.current === around) return;
    const index = indexOfMessage(rowsRef.current, around);
    if (index < 0) return;
    jumpedTo.current = around;
    listRef.current?.scrollToIndex({ index, viewPosition: 0.5, animated: false });
    setHighlightId(around);
    if (highlightTimer.current) clearTimeout(highlightTimer.current);
    highlightTimer.current = setTimeout(() => setHighlightId(null), HIGHLIGHT_TOTAL_MS);
  }, [around, data]);

  useEffect(() => {
    return () => {
      if (highlightTimer.current) clearTimeout(highlightTimer.current);
      if (swapTimer.current) clearTimeout(swapTimer.current);
      if (scrollRetry.current) clearTimeout(scrollRetry.current);
    };
  }, []);

  const flashNotice = useCallback((text: string) => {
    setNotice({ text, seq: (noticeSeq.current += 1) });
  }, []);
  const t = useT();
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);

  const [keyboardUp, setKeyboardUp] = useState(false);
  useEffect(() => {
    const show = Keyboard.addListener("keyboardDidShow", () => setKeyboardUp(true));
    const hide = Keyboard.addListener("keyboardDidHide", () => setKeyboardUp(false));
    return () => {
      show.remove();
      hide.remove();
    };
  }, []);

  const myId = user?.id;
  const typingIds = useWhoIsTyping(chatId, myId);
  const sendTyping = useSendTyping(chatId);
  const chat = chats?.find((c) => c.id === chatId);
  const title = chat ? chatTitle(chat, user?.id, t, aliases) : t("chat_fallback_title");

  const focused = useIsFocused();
  const chatGone = chats !== undefined && !chatsFetching && chat === undefined;
  useEffect(() => {
    if (chatGone && focused) goBack();
  }, [chatGone, focused, goBack]);

  const partner = chat?.participants.find((p) => p.id !== myId);
  const isGroup = chat?.type === "group";
  const blockedPartner = !isGroup && chat?.blocked_by_me ? partner : undefined;
  const unblock = useUnblockUser();
  const block = useBlockUser();
  const confirm = useConfirm();
  const [partnerMenuOpen, setPartnerMenuOpen] = useState(false);
  const partnerOnline = useIsOnline(partner?.id);

  const markReadRef = useRef(markRead.mutate);
  markReadRef.current = markRead.mutate;

  useEffect(() => {
    if (chatId && !around) markReadRef.current(chatId);
  }, [chatId, around]);

  useEffect(() => {
    openChat(chatId);
    return () => closeChat(chatId);
  }, [chatId]);

  useEffect(() => {
    return chatSocket.subscribe((frame) => {
      if (frame.type === "error") {
        const failedId = frame.payload.client_msg_id;
        if (!failedId) return;
        setPending((prev) =>
          prev.map((p) => (p.client_msg_id === failedId ? { ...p, failed: true } : p)),
        );
        setSendError(t("error_message_not_sent"));
        return;
      }
      if (frame.type !== "message.new") return;
      const clientMsgId = frame.payload.client_msg_id;
      if (clientMsgId) {
        setPending((prev) => prev.filter((p) => p.client_msg_id !== clientMsgId));
      }
      if (frame.payload.chat_id === chatId && frame.payload.sender_id !== myId && !around) {
        markReadRef.current(chatId);
      }
    });
  }, [chatId, myId, t, around]);

  const messages = useMemo(() => data?.pages.flatMap((page) => page.messages) ?? [], [data]);
  const events = useMemo(() => data?.pages.flatMap((page) => page.events ?? []) ?? [], [data]);

  const formerSenders = useMemo(
    () =>
      new Map(
        (data?.pages ?? []).flatMap((page) => page.senders ?? []).map((u) => [u.id, u.display_name]),
      ),
    [data],
  );
  const formerSendersRef = useRef(formerSenders);
  formerSendersRef.current = formerSenders;

  const rows = useMemo(() => buildRows(pending, messages, events), [pending, messages, events]);

  const showMine = useRef(false);
  useEffect(() => {
    if (!showMine.current) return;
    showMine.current = false;
    listRef.current?.scrollToOffset({ offset: 0, animated: true });
  }, [rows]);
  const quoteById = useMemo(() => quoteIndex(messages), [messages]);

  const translatedFrom = useMemo(() => {
    const incoming = messages.find(
      (m: Message) => m.sender_id !== myId && !m.deleted_at && !readsInOriginal(user, m.source_lang),
    );
    return incoming?.source_lang;
  }, [messages, myId, user]);

  const submit = useCallback(
    (
      text: string,
      clientMsgId: string,
      replyToId?: string | null,
      attachmentId?: string | null,
    ) => {
      const sent = chatSocket.send({
        type: "message.send",
        payload: {
          chat_id: chatId,
          text,
          client_msg_id: clientMsgId,
          reply_to_id: replyToId ?? null,
          attachment_id: attachmentId ?? null,
        },
      });
      if (!sent) {
        setSendError(t("error_no_connection_send"));
        return false;
      }
      setSendError(null);
      return true;
    },
    [chatId, t],
  );

  const send = useCallback(
    (text: string, attachment?: Attachment | null) => {
      const clientMsgId = newClientMsgId();
      const replyToId = replyTo?.id ?? null;
      if (!submit(text, clientMsgId, replyToId, attachment?.id ?? null)) return false;
      const now = new Date().toISOString();
      setPending((prev) => [
        {
          client_msg_id: clientMsgId,
          text,
          created_at: now,
          attempted_at: now,
          reply_to_id: replyToId,
          attachment: attachment ?? null,
        },
        ...prev,
      ]);
      setReplyTo(null);
      if (around) leaveAround();
      else showMine.current = true;
      return true;
    },
    [replyTo, submit, around, leaveAround, setPending],
  );

  const routerRef = useRef(router);
  routerRef.current = router;

  const openAttachment = useCallback(
    (attachment: Attachment) => {
      if (attachment.kind === "image") {
        routerRef.current.push({
          pathname: "/attachment/[id]",
          params: { id: attachment.id, name: attachment.file_name, type: attachment.content_type },
        });
        return;
      }
      shareAttachment(attachment).catch((error) => {
        reportError(error, { kind: "attachment_share" });
        flashNotice(t("error_network"));
      });
    },
    [flashNotice, t],
  );

  const documentTranslation = useDocumentTranslation(chatId);
  const askRef = useRef(documentTranslation.mutate);
  askRef.current = documentTranslation.mutate;
  const translateRef = useRef(requestTranslation.mutate);
  translateRef.current = requestTranslation.mutate;
  const voiceTextRef = useRef(voiceText.mutate);
  voiceTextRef.current = voiceText.mutate;

  const openTranslation = useCallback(
    (attachment: Attachment) => {
      shareTranslation(attachment).catch((error) => {
        reportError(error, { kind: "document_translation_open" });
        flashNotice(t("error_network"));
      });
    },
    [flashNotice, t],
  );

  const showDocument = useCallback(
    (messageId: string) =>
      routerRef.current.push({ pathname: "/document/[messageId]", params: { messageId, chatId } }),
    [chatId],
  );

  const askForTranslation = useCallback(
    (messageId: string, attachment: Attachment) => {
      askRef.current(
        { messageId, attachmentId: attachment.id },
        {
          onError: (error: unknown) =>
            flashNotice(apiErrorText(error, t, "doc_failed_retry") ?? ""),
        },
      );
    },
    [flashNotice, t],
  );

  const pendingRef = useRef(pending);
  pendingRef.current = pending;

  useEffect(() => {
    return chatSocket.onReconnect(() => {
      setSendError(null);
      const resent = pendingRef.current.filter((p) => !p.failed);
      if (resent.length === 0) return;
      const unsent = new Set(
        resent
          .filter((p) => !submit(p.text, p.client_msg_id, p.reply_to_id, p.attachment?.id ?? null))
          .map((p) => p.client_msg_id),
      );
      const attempted = new Date().toISOString();
      setPending((prev) =>
        prev.map((p) =>
          p.failed || !resent.some((x) => x.client_msg_id === p.client_msg_id)
            ? p
            : { ...p, failed: unsent.has(p.client_msg_id), attempted_at: attempted },
        ),
      );
    });
  }, [submit, setPending]);

  const retry = useCallback(
    (p: PendingMessage) => {
      if (!submit(p.text, p.client_msg_id, p.reply_to_id, p.attachment?.id ?? null)) return;
      setPending((prev) =>
        prev.map((x) =>
          x.client_msg_id === p.client_msg_id
            ? { ...x, failed: false, attempted_at: new Date().toISOString() }
            : x,
        ),
      );
    },
    [submit, setPending],
  );

  useEffect(() => {
    const waiting = pending.filter((p) => !p.failed);
    if (waiting.length === 0) return;
    const due = Math.min(
      ...waiting.map((p) => new Date(p.attempted_at ?? p.created_at).getTime() + ACK_TIMEOUT_MS),
    );
    const timer = setTimeout(
      () =>
        setPending((prev) =>
          prev.map((p) =>
            !p.failed && new Date(p.attempted_at ?? p.created_at).getTime() + ACK_TIMEOUT_MS <= Date.now()
              ? { ...p, failed: true }
              : p,
          ),
        ),
      Math.max(due - Date.now(), 0),
    );
    return () => clearTimeout(timer);
  }, [pending, setPending]);

  const preferOriginal =
    user?.realtime_translation_enabled === false || chat?.realtime_translation_enabled === false;
  const readUpTo = chat?.others_read_at ?? null;

  const nameOf = useCallback(
    (senderId: string) => {
      if (senderId === myId) return user?.display_name ?? "";
      const alias = aliases.get(senderId);
      if (alias) return alias;
      const member = chat?.participants.find((p) => p.id === senderId)?.display_name;
      return member ?? formerSendersRef.current.get(senderId) ?? t("deleted_user");
    },
    [myId, user?.display_name, aliases, chat?.participants, t],
  );

  const typingLabel = !typingIds.length
    ? null
    : !isGroup
      ? t("typing")
      : typingIds.length === 1
        ? t("typing_someone").replace("{name}", nameOf(typingIds[0]))
        : t("typing_several").replace("{names}", typingIds.map(nameOf).join(", "));

  const jumpTo = useCallback((messageId: string) => {
    const index = indexOfMessage(rowsRef.current, messageId);
    if (index < 0) return;
    listRef.current?.scrollToIndex({ index, viewPosition: 0.5, animated: true });
    setHighlightId(messageId);
    if (highlightTimer.current) clearTimeout(highlightTimer.current);
    highlightTimer.current = setTimeout(() => setHighlightId(null), HIGHLIGHT_TOTAL_MS);
  }, []);

  const quoteFor = useCallback(
    (replyToId: string | null | undefined) => {
      const quote = resolveQuote(replyToId, quoteById, { myId, preferOriginal });
      if (!quote) return null;
      if (quote.kind === "missing") return { author: "", text: t("reply_unavailable"), muted: true };
      const onPress = replyToId ? () => jumpTo(replyToId) : undefined;
      if (quote.kind === "deleted") {
        return { author: nameOf(quote.senderId), text: t("message_deleted"), muted: true, onPress };
      }
      return {
        author: nameOf(quote.senderId),
        text: previewText({ text: quote.text, attachment: quote.attachment }, t),
        onPress,
      };
    },
    [quoteById, myId, preferOriginal, nameOf, jumpTo, t],
  );

  const react = useCallback(
    (message: Message, emoji: string | null) => {
      setActionTarget(null);
      feelPick();
      if (!setReaction(message.id, emoji)) flashNotice(t("error_no_connection_send"));
    },
    [setReaction, flashNotice, t],
  );

  const rowActions = useMemo(
    () => ({
      openAttachment,
      // The document screen follows the translation while it runs.
      translateDocument: (messageId: string, attachment: Attachment) => {
        askForTranslation(messageId, attachment);
        showDocument(messageId);
      },
      openDocumentTranslation: openTranslation,
      showDocument,
      openReaction: (message: Message, emoji: string) => {
        const group = message.reactions?.find((g) => g.emoji === emoji);
        if (group) setReactionTarget({ emoji, userIds: group.user_ids, messageId: message.id });
      },
      openActions: (message: Message, rect: BubbleRect | null) => {
        setActionRect(rect);
        setActionTarget(message);
      },
      quickReact: (message: Message) =>
        react(message, quickToggle(myReaction(message.reactions, myId))),
      requestTranslation: (messageId: string) => translateRef.current(messageId),
      requestVoiceText: (messageId: string) => voiceTextRef.current(messageId),
    }),
    [openAttachment, askForTranslation, openTranslation, showDocument, react, myId],
  );

  if (isLoading) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator />
      </View>
    );
  }

  rowsRef.current = rows;

  const backToLatest = () => {
    listRef.current?.scrollToOffset({ offset: 0, animated: true });
    if (!around) return;
    if (swapTimer.current) clearTimeout(swapTimer.current);
    swapTimer.current = setTimeout(leaveAround, SWAP_AFTER_SCROLL_MS);
  };

  const saveEdit = (text: string) => {
    if (!editing) return;
    const messageId = editing.id;
    setEditing(null);
    editMessage.mutate(
      { messageId, text },
      { onError: () => flashNotice(t("error_edit_failed")) },
    );
  };

  const reactionSheetActions = reactionTarget
    ? [
        ...reactionTarget.userIds.map((id) => ({
          key: id,
          label: nameOf(id),
          onPress: () => setReactionTarget(null),
        })),
        ...(myId && reactionTarget.userIds.includes(myId)
          ? [
              {
                key: "remove",
                label: t("action_remove_reaction"),
                destructive: true,
                onPress: () => {
                  setReaction(reactionTarget.messageId, null);
                  setReactionTarget(null);
                },
              },
            ]
          : []),
      ]
    : [];

  return (
    <KeyboardAvoidingView
      style={styles.flex}
      behavior="padding"
      keyboardVerticalOffset={0}
    >
      {onClose ? null : <Stack.Screen options={{ headerShown: false }} />}
      <View style={{ paddingTop: insets.top }}>
        <ChatHeader
          title={title}
          onBack={onClose}
          avatarPreset={isGroup ? undefined : (partner?.avatar_preset ?? undefined)}
          translatedFrom={isGroup ? undefined : translatedFrom}
          readingLanguage={user?.reading_language}
          typing={typingLabel}
          online={partnerOnline}
          memberCount={isGroup ? (chat?.participants.length ?? null) : null}
          onOpenProfile={
            isGroup
              ? () => router.push(`/group/${chatId}`)
              : partner
                ? () => setPartnerMenuOpen(true)
                : undefined
          }
        />
      </View>
      {partner ? (
        <ActionSheet
          visible={partnerMenuOpen}
          onClose={() => setPartnerMenuOpen(false)}
          actions={[
            {
              key: "profile",
              label: t("action_open_profile"),
              onPress: () => {
                setPartnerMenuOpen(false);
                router.push(`/contact/${partner.id}`);
              },
            },
            blockedPartner
              ? {
                  key: "unblock",
                  label: t("action_unblock"),
                  onPress: () => {
                    setPartnerMenuOpen(false);
                    unblock.mutate(partner.id);
                  },
                }
              : {
                  key: "block",
                  label: t("action_block"),
                  destructive: true,
                  onPress: () => {
                    setPartnerMenuOpen(false);
                    confirm(
                      t("block_confirm").replace("{name}", () => nameOf(partner.id)),
                      () => block.mutate(partner.id),
                      "action_block",
                    );
                  },
                },
          ]}
        />
      ) : null}
      <StylePicker
        visible={stylePickerOpen}
        value={chat?.style_preference ?? "auto"}
        onSelect={(style) => {
          setChatStyle.mutate(style);
          setStylePickerOpen(false);
        }}
        onClose={() => setStylePickerOpen(false)}
      />
      <MessageActions
        visible={actionTarget !== null}
        rect={actionRect}
        own={actionTarget?.sender_id === myId}
        chosen={myReaction(actionTarget?.reactions, myId)}
        onReact={(emoji) => actionTarget && react(actionTarget, emoji)}
        onClose={() => setActionTarget(null)}
        actions={[
          {
            key: "reply",
            icon: REPLY_ICON,
            label: t("action_reply"),
            onPress: () => {
              setReplyTo(actionTarget);
              setActionTarget(null);
            },
          },
          ...(actionTarget?.attachment?.kind === "audio"
            ? []
            : [
                {
                  key: "copy",
                  icon: "copy" as const,
                  label: t("action_copy"),
                  onPress: () => {
                    const copied =
                      !!actionTarget &&
                      copyText(readerText(actionTarget, { myId, preferOriginal }));
                    setActionTarget(null);
                    flashNotice(t(copied ? "copied" : "copy_failed"));
                  },
                },
              ]),
          ...(actionTarget && actionTarget.sender_id !== myId && actionTarget.translated_text
            ? [
                {
                  key: "report",
                  icon: "flag" as const,
                  label: t("action_report_translation"),
                  onPress: () => {
                    setReportTarget(actionTarget.id);
                    setActionTarget(null);
                  },
                },
              ]
            : []),
          ...(actionTarget && actionTarget.sender_id !== myId
            ? [
                {
                  key: "report-content",
                  icon: "warning" as const,
                  label: t("action_report_content"),
                  onPress: () => {
                    setContentReportTarget({
                      chatId: actionTarget.chat_id,
                      messageId: actionTarget.id,
                      authorId: actionTarget.sender_id,
                      authorName: nameOf(actionTarget.sender_id),
                    });
                    setActionTarget(null);
                  },
                },
              ]
            : []),
          ...(actionTarget && canEdit(actionTarget, myId)
            ? [
                {
                  key: "edit",
                  icon: "edit" as const,
                  label: t("action_edit"),
                  onPress: () => {
                    setReplyTo(null);
                    setEditing(actionTarget);
                    setActionTarget(null);
                  },
                },
              ]
            : []),
          ...(actionTarget?.sender_id === myId
            ? [
                {
                  key: "delete",
                  icon: "trash" as const,
                  label: t("action_delete"),
                  destructive: true,
                  onPress: () => {
                    setDeleteTarget(actionTarget?.id ?? null);
                    setActionTarget(null);
                  },
                },
              ]
            : []),
        ]}
      />
      <ActionSheet
        visible={reactionTarget !== null}
        title={reactionTarget?.emoji}
        onClose={() => setReactionTarget(null)}
        actions={reactionSheetActions}
      />
      <ReportContentSheet
        target={contentReportTarget}
        onClose={() => setContentReportTarget(null)}
        onSent={(blockFailed) => {
          setContentReportTarget(null);
          flashNotice(t(blockFailed ? "report_content_sent_not_blocked" : "report_content_sent"));
        }}
      />
      <ReportTranslationSheet
        messageId={reportTarget}
        onClose={() => setReportTarget(null)}
        onSent={() => {
          setReportTarget(null);
          flashNotice(t("report_translation_sent"));
        }}
      />
      <ActionSheet
        visible={deleteTarget !== null}
        title={t("delete_title")}
        onClose={() => setDeleteTarget(null)}
        actions={[
          {
            key: "me",
            label: t("delete_for_me"),
            onPress: () => {
              if (deleteTarget) deleteMessage.mutate({ messageId: deleteTarget, scope: "me" });
              setDeleteTarget(null);
            },
          },
          {
            key: "everyone",
            label: t("delete_for_everyone"),
            destructive: true,
            onPress: () => {
              if (deleteTarget)
                deleteMessage.mutate({ messageId: deleteTarget, scope: "everyone" });
              setDeleteTarget(null);
            },
          },
        ]}
      />
      <FlatList
        ref={listRef}
        testID="message-list"
        inverted
        style={styles.list}
        data={rows}
        keyExtractor={(row) => row.key}
        windowSize={WINDOW_SCREENS}
        initialNumToRender={FIRST_BATCH}
        maintainVisibleContentPosition={KEEP_THE_READERS_PLACE}
        onEndReached={() => hasNextPage && !isFetchingNextPage && fetchNextPage()}
        onEndReachedThreshold={0.4}
        scrollEventThrottle={16}
        onScroll={({ nativeEvent }) => {
          const y = nativeEvent.contentOffset.y;
          setScrolledUp(y > SHOW_LATEST_PX);
          if (!hasPreviousPage || isFetchingPreviousPage) return;
          if (y < NEWER_EDGE_PX) fetchPreviousPage();
        }}
        onScrollToIndexFailed={({ index, averageItemLength }) => {
          listRef.current?.scrollToOffset({ offset: index * averageItemLength, animated: false });
          if (scrollRetry.current) clearTimeout(scrollRetry.current);
          scrollRetry.current = setTimeout(() => {
            scrollRetry.current = null;
            listRef.current?.scrollToIndex({ index, viewPosition: 0.5, animated: true });
          }, SCROLL_RETRY_MS);
        }}
        ListHeaderComponent={
          // The list is inverted, so its header sits under the newest message:
          // where the next one will appear. Not while reading far back (around),
          // where the end of the list is not the end of the chat.
          typingIds.length && !around ? (
            <View testID="typing-bubble" style={styles.typingWrap}>
              <View style={styles.typingBubble}>
                <TypingDots />
              </View>
            </View>
          ) : null
        }
        ListFooterComponent={isFetchingNextPage ? <ActivityIndicator style={styles.more} /> : null}
        contentContainerStyle={rows.length ? undefined : styles.emptyList}
        ListEmptyComponent={
          <View style={styles.emptyChat}>
            <Icon name="translate" size={32} color={colors.textMuted} />
            <Text testID="chat-empty" style={styles.emptyChatText}>
              {isGroup
                ? t("chat_empty_group")
                : t("chat_empty_direct").replace("{name}", title)}
            </Text>
          </View>
        }
        renderItem={({ item }) => {
          if (item.kind === "pending") {
            return (
              <MessageBubble
                text={item.data.text}
                createdAt={item.data.created_at}
                own
                attachment={item.data.attachment}
                onOpenAttachment={
                  item.data.attachment ? () => openAttachment(item.data.attachment!) : undefined
                }
                quote={quoteFor(item.data.reply_to_id)}
                pending={!item.data.failed}
                failed={item.data.failed}
                onRetry={item.data.failed ? () => retry(item.data) : undefined}
              />
            );
          }
          if (item.kind === "divider") return <DateDivider iso={item.data} />;
          if (item.kind === "event") return <SystemEvent event={item.data} />;
          const m = item.data;
          return (
            <MessageRow
              message={m}
              quoted={m.reply_to_id ? (quoteById.get(m.reply_to_id) ?? null) : null}
              own={m.sender_id === myId}
              isGroup={!!isGroup}
              myId={myId}
              readingLanguage={user?.reading_language}
              partnerLanguage={partner?.reading_language}
              preferOriginal={preferOriginal}
              read={readUpTo !== null && m.created_at <= readUpTo}
              highlighted={m.id === highlightId}
              nameOf={nameOf}
              onJump={jumpTo}
              actions={rowActions}
            />
          );
        }}
      />

      {around || scrolledUp ? (
        <Pressable testID="jump-to-latest" style={styles.toLatest} onPress={backToLatest}>
          <Icon name="arrow-down" size={16} color={colors.onAccent} />
          <Text style={styles.toLatestText}>{t("jump_to_latest")}</Text>
        </Pressable>
      ) : null}

      {sendError ? <Text style={styles.sendError}>{sendError}</Text> : null}
      {notice ? (
        <FadingNotice key={notice.seq} text={notice.text} onDone={() => setNotice(null)} />
      ) : null}

      {editing ? (
        <View testID="edit-bar" style={styles.replyBar}>
          <View style={styles.replyBarBody}>
            <Text style={styles.replyBarAuthor} numberOfLines={1}>
              {t("editing_label")}
            </Text>
            <Text style={styles.replyBarText} numberOfLines={1}>
              {editing.original_text}
            </Text>
          </View>
          <Pressable testID="cancel-edit" onPress={() => setEditing(null)} hitSlop={10}>
            <Icon name="close" size={20} color={colors.textMuted} />
          </Pressable>
        </View>
      ) : null}

      {replyTo && !editing ? (
        <View style={styles.replyBar}>
          <View style={styles.replyBarBody}>
            <Text style={styles.replyBarAuthor} numberOfLines={1}>
              {nameOf(replyTo.sender_id)}
            </Text>
            <Text style={styles.replyBarText} numberOfLines={1}>
              {quoteFor(replyTo.id)?.text ?? ""}
            </Text>
          </View>
          <Pressable onPress={() => setReplyTo(null)} hitSlop={10}>
            <Icon name="close" size={20} color={colors.textMuted} />
          </Pressable>
        </View>
      ) : null}

      {blockedPartner ? (
        <BlockedBar
          name={nameOf(blockedPartner.id)}
          onUnblock={() => unblock.mutate(blockedPartner.id)}
          busy={unblock.isPending}
          bottomInset={keyboardUp ? 0 : insets.bottom}
        />
      ) : (
        <Composer
          onSend={send}
          onTyping={sendTyping}
          bottomInset={keyboardUp ? 0 : insets.bottom}
          editing={editing ? { id: editing.id, text: editing.original_text } : null}
          onEdit={saveEdit}
          onCancelEdit={() => setEditing(null)}
          chatStyle={chat?.style_preference ?? "auto"}
          onOpenStyle={() => setStylePickerOpen(true)}
          preview={
            !isGroup && partner && partner.reading_language !== user?.reading_language
              ? { chatId, partnerName: title }
              : undefined
          }
        />
      )}
    </KeyboardAvoidingView>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    flex: { flex: 1, backgroundColor: colors.screen },
    list: { flex: 1 },
    centered: { flex: 1, alignItems: "center", justifyContent: "center" },
    more: { marginVertical: spacing.md },
    emptyList: { flexGrow: 1 },
    emptyChat: {
      flex: 1,
      alignItems: "center",
      justifyContent: "center",
      gap: spacing.sm,
      paddingHorizontal: spacing.xl,
    },
    emptyChatText: {
      textAlign: "center",
      fontSize: type.body,
      lineHeight: bubble.line,
      color: colors.textSecondary,
    },

    dividerWrap: { alignItems: "center", marginVertical: spacing.sm },
    typingWrap: { paddingHorizontal: spacing.md, paddingVertical: spacing.xs, alignItems: "flex-start" },
    typingBubble: {
      paddingHorizontal: bubble.paddingX,
      paddingVertical: bubble.paddingY,
      borderRadius: bubble.radius,
      borderBottomStartRadius: bubble.tail,
      backgroundColor: colors.bubbleOther,
      borderWidth: StyleSheet.hairlineWidth,
      borderColor: colors.bubbleOtherBorder,
    },
    dividerText: {
      fontSize: type.caption,
      color: colors.textSecondary,
      backgroundColor: colors.field,
      paddingHorizontal: pill.paddingX,
      paddingVertical: pill.paddingY,
      borderRadius: pill.radius,
      overflow: "hidden",
    },

    sendError: {
      color: colors.danger,
      fontSize: type.caption,
      paddingHorizontal: spacing.md,
      paddingBottom: spacing.xs,
    },
    toLatest: {
      position: "absolute",
      alignSelf: "center",
      bottom: ABOVE_THE_COMPOSER,
      flexDirection: "row",
      alignItems: "center",
      gap: bubble.tail,
      paddingHorizontal: bubble.paddingX,
      paddingVertical: spacing.sm,
      borderRadius: bubble.radius,
      backgroundColor: colors.accent,
    },
    toLatestText: { color: colors.onAccent, fontSize: type.caption, fontFamily: font.bold },
    notice: {
      position: "absolute",
      top: spacing.sm,
      alignSelf: "center",
      color: colors.text,
      fontSize: type.caption,
      backgroundColor: colors.field,
      paddingHorizontal: pill.paddingX,
      paddingVertical: bubble.tail,
      borderRadius: radius.field,
      overflow: "hidden",
    },
    replyBar: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.sm,
      paddingHorizontal: spacing.md,
      paddingVertical: spacing.sm,
      backgroundColor: colors.field,
      borderStartWidth: 3,
      borderStartColor: colors.accent,
    },
    replyBarBody: { flex: 1, minWidth: 0 },
    replyBarAuthor: { fontSize: type.caption, fontFamily: font.bold, color: colors.accent },
    replyBarText: { fontSize: type.caption, color: colors.textSecondary },

  });
