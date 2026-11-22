import { Icon } from "@/components/Icon";
import { LinearGradient } from "expo-linear-gradient";
import { type ReactNode, useEffect, useRef } from "react";
import { Animated, Pressable, StyleSheet, Text, View } from "react-native";

import { AttachmentView } from "@/components/AttachmentView";
import { Linkified } from "@/components/Linkified";
import type { BubbleRect } from "@/components/MessageActions";
import { bubble, pill, radius, spacing, type, type ThemeColors, font } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { languageName } from "@/i18n/languageNames";
import { useT, useUiLang } from "@/i18n/useT";
import { feelHold } from "@/services/haptics";
import { contentDirection } from "@/services/layoutDirection";
import { measureInWindow } from "@/services/measure";
import type { Attachment } from "@/types/attachment";
import type { Reaction } from "@/types/chat";

function timeLabel(iso: string, lang: string) {
  return new Date(iso).toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit" });
}


const HIGHLIGHT_HOLD_MS = 900;
const HIGHLIGHT_FADE_MS = 700;

export const HIGHLIGHT_TOTAL_MS = HIGHLIGHT_HOLD_MS + HIGHLIGHT_FADE_MS;

export const DOUBLE_TAP_MS = 260;

function HighlightBand() {
  const styles = useThemedStyles(makeStyles);
  const opacity = useRef(new Animated.Value(1)).current;

  useEffect(() => {
    const fade = Animated.timing(opacity, {
      toValue: 0,
      duration: HIGHLIGHT_FADE_MS,
      delay: HIGHLIGHT_HOLD_MS,
      useNativeDriver: true,
    });
    fade.start();
    return () => fade.stop();
  }, [opacity]);

  return (
    <Animated.View
      testID="message-row-highlight"
      pointerEvents="none"
      style={[StyleSheet.absoluteFill, styles.rowHighlighted, { opacity }]}
    />
  );
}

export function MessageBubble({
  text,
  createdAt,
  own,
  pending = false,
  translatedText = null,
  sourceLang,
  targetLang,
  translating = false,
  onTranslate,
  deleted = false,
  onOpenActions,
  onQuickReact,
  reactions,
  myId,
  onOpenReaction,
  failed = false,
  onRetry,
  preferOriginal = false,
  quote = null,
  highlighted = false,
  edited = false,
  read = false,
  senderName = null,
  attachment = null,
  onOpenAttachment,
  onTranslateDocument,
  onOpenDocumentTranslation,
  onShowDocument,
  extra,
}: {
  text: string;
  createdAt: string;
  own: boolean;
  pending?: boolean;
  translatedText?: string | null;
  sourceLang?: string;
  targetLang?: string;
  translating?: boolean;
  onTranslate?: () => void;
  deleted?: boolean;
  onOpenActions?: (rect: BubbleRect | null) => void;
  onQuickReact?: () => void;
  reactions?: Reaction[];
  myId?: string;
  onOpenReaction?: (emoji: string) => void;
  failed?: boolean;
  onRetry?: () => void;
  preferOriginal?: boolean;
  quote?: { author: string; text: string; muted?: boolean; onPress?: () => void } | null;
  highlighted?: boolean;
  edited?: boolean;
  read?: boolean;
  senderName?: string | null;
  attachment?: Attachment | null;
  onOpenAttachment?: () => void;
  onTranslateDocument?: () => void;
  onOpenDocumentTranslation?: () => void;
  onShowDocument?: () => void;
  extra?: ReactNode;
}) {
  const t = useT();
  const uiLang = useUiLang();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  const bubbleRef = useRef<View>(null);
  const pendingOpen = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => () => {
    if (pendingOpen.current) clearTimeout(pendingOpen.current);
  }, []);

  const openActions = () => {
    if (pendingOpen.current) clearTimeout(pendingOpen.current);
    pendingOpen.current = null;
    measureInWindow(bubbleRef.current, onOpenActions!);
  };

  const holdToOpen = () => {
    feelHold();
    openActions();
  };

  const tapWithin = () => {
    if (pendingOpen.current) {
      clearTimeout(pendingOpen.current);
      pendingOpen.current = null;
      onQuickReact!();
      return;
    }
    pendingOpen.current = setTimeout(() => {
      pendingOpen.current = null;
      measureInWindow(bubbleRef.current, onOpenActions!);
    }, DOUBLE_TAP_MS);
  };

  const tapped = onQuickReact ? tapWithin : openActions;

  const hasTranslation = !deleted && !own && !!translatedText;
  const bubbleShowsTranslation = hasTranslation && !preferOriginal;
  const body = bubbleShowsTranslation ? translatedText! : text;
  const altText = (preferOriginal ? translatedText : text) ?? "";

  if (deleted) {
    return (
      <View testID="message-row" style={[styles.wrap, own ? styles.wrapOwn : styles.wrapOther]}>
        {highlighted ? <HighlightBand /> : null}
        <View style={[styles.bubble, styles.tombstone]}>
          <Text style={styles.tombstoneText}>{t("message_deleted")}</Text>
        </View>
        <Text style={styles.metaText}>{timeLabel(createdAt, uiLang)}</Text>
      </View>
    );
  }

  // A translated message carries its other version on a strip under the text,
  // always in view: who wrote what is never one tap away.
  const stripLang = preferOriginal
    ? t("translated_label")
    : sourceLang
      ? sourceLang.toUpperCase()
      : t("original_label");
  const stripName = preferOriginal
    ? t("translated_label")
    : `${t("original_label")}${sourceLang ? ` · ${languageName(sourceLang, uiLang)}` : ""}`;

  let chip: { label: string; onPress?: () => void } | null = null;
  if (hasTranslation) {
    chip = null;
  } else if (translating) {
    chip = { label: t("translating") };
  } else if (onTranslate) {
    chip = {
      label: t("action_translate"),
      onPress: onTranslate,
    };
  } else if (own && targetLang && targetLang !== sourceLang) {
    chip = { label: `→ ${languageName(targetLang, uiLang)}` };
  }

  return (
    <Pressable
      testID="message-row"
      accessible={false}
      onPress={onOpenActions ? tapped : undefined}
      onLongPress={onOpenActions ? holdToOpen : undefined}
      delayLongPress={350}
      style={[styles.wrap, own ? styles.wrapOwn : styles.wrapOther]}
    >
      {highlighted ? <HighlightBand /> : null}
      <Pressable
        testID="message-bubble"
        ref={bubbleRef}
        onPress={onOpenActions ? tapped : undefined}
        onLongPress={onOpenActions ? holdToOpen : undefined}
        delayLongPress={350}
        style={({ pressed }) => [
          styles.bubble,
          own ? styles.own : styles.other,
          attachment?.kind === "image" && styles.bubblePhoto,
          pending && styles.pending,
          failed && styles.failed,
          pressed && onOpenActions && styles.bubblePressed,
        ]}
      >
        {own ? (
          <LinearGradient
            pointerEvents="none"
            colors={[colors.bubbleOwnGlow, "transparent"]}
            start={{ x: 1, y: 1 }}
            end={{ x: 0.35, y: 0.2 }}
            style={[StyleSheet.absoluteFill, styles.glow]}
          />
        ) : null}
        {senderName && !own ? (
          <Text
            testID="bubble-sender"
            style={[styles.senderName, attachment?.kind === "image" && styles.senderNamePhoto]}
            numberOfLines={1}
          >
            {senderName}
          </Text>
        ) : null}
        {quote ? (
          <Pressable
            onPress={quote.onPress}
            disabled={!quote.onPress}
            style={[styles.quote, own ? styles.quoteOwn : styles.quoteOther]}
          >
            <Text style={own ? styles.quoteAuthorOwn : styles.quoteAuthor} numberOfLines={1}>
              {quote.author}
            </Text>
            <Text
              style={[
                own ? styles.quoteTextOwn : styles.quoteText,
                quote.muted && styles.quoteMuted,
              ]}
              numberOfLines={2}
            >
              {quote.text}
            </Text>
          </Pressable>
        ) : null}
        {attachment ? (
          <AttachmentView
            attachment={attachment}
            own={own}
            onOpen={onOpenAttachment}
            onLongPress={onOpenActions ? holdToOpen : undefined}
            onMore={onOpenActions ? openActions : undefined}
            onTranslate={onTranslateDocument}
            onOpenTranslation={onOpenDocumentTranslation}
            onShowDocument={onShowDocument}
          />
        ) : null}
        {body ? (
          <Text
            style={[
              own ? styles.textOwn : styles.textOther,
              attachment && styles.caption,
              attachment?.kind === "image" && styles.captionPhoto,
              contentDirection(body),
            ]}
          >
            <Linkified text={body} onLongPress={onOpenActions ? holdToOpen : undefined} />
          </Text>
        ) : null}
        {chip ? (
          <Pressable
            testID="translation-chip"
            onPress={chip.onPress}
            disabled={!chip.onPress}
            hitSlop={6}
            style={[styles.translationChip, own && styles.translationChipOwn]}
          >
            <Icon name="translate" size={14} color={own ? colors.onBubbleOwn : colors.accent} />
            <Text style={[styles.translationChipText, own && styles.translationChipTextOwn]}>
              {chip.label}
            </Text>
          </Pressable>
        ) : null}
        {hasTranslation ? (
          <LinearGradient
            testID="original-strip"
            colors={[colors.stripFrom, colors.stripTo]}
            start={{ x: 0, y: 0 }}
            end={{ x: 1, y: 0 }}
            style={styles.strip}
            accessible
            accessibilityLabel={`${stripName}: ${altText}`}
          >
            <Text style={styles.stripLang}>{stripLang}</Text>
            <Text style={[styles.stripText, contentDirection(altText)]}>
              <Linkified text={altText} />
            </Text>
          </LinearGradient>
        ) : null}
      </Pressable>

      {extra}


      {reactions?.length ? (
        <View testID="reaction-chips" style={[styles.chips, own && styles.chipsOwn]}>
          {reactions.map((group) => {
            const mine = !!myId && group.user_ids.includes(myId);
            return (
              <Pressable
                key={group.emoji}
                testID={`reaction-chip-${group.emoji}`}
                onPress={onOpenReaction ? () => onOpenReaction(group.emoji) : undefined}
                disabled={!onOpenReaction}
                style={[styles.chip, mine && styles.chipMine]}
              >
                <Text style={styles.chipEmoji}>{group.emoji}</Text>
                {/* Only past one: "👍 1" is noise, and in a two-person chat that is
                    almost every reaction there will ever be. */}
                {group.user_ids.length > 1 ? (
                  <Text style={styles.chipCount}>{group.user_ids.length}</Text>
                ) : null}
              </Pressable>
            );
          })}
        </View>
      ) : null}

      <View style={[styles.metaRow, own && styles.metaRowOwn]}>
        <Text style={styles.metaText}>{failed ? t("not_sent") : pending ? t("sending") : timeLabel(createdAt, uiLang)}</Text>
        {edited && !pending && !failed ? (
          <Text testID="edited-mark" style={styles.metaText}>
            · {t("edited_label")}
          </Text>
        ) : null}
        {own && !pending && !failed ? (
          <Icon
            testID={read ? "tick-read" : "tick-sent"}
            name={read ? "check-all" : "check"}
            size={15}
            color={read ? colors.accent : colors.textMuted}
          />
        ) : null}
        {failed && onRetry ? (
          <Pressable onPress={onRetry} hitSlop={6}>
            <Text style={styles.retryAction}>{t("action_retry")}</Text>
          </Pressable>
        ) : null}
      </View>
    </Pressable>
  );
}

const makeStyles = (colors: ThemeColors) => StyleSheet.create({
  wrap: { paddingHorizontal: spacing.md, paddingVertical: spacing.xs, maxWidth: "100%" },
  wrapOwn: { alignItems: "flex-end" },
  wrapOther: { alignItems: "flex-start" },

  bubble: {
    maxWidth: "82%",
    borderRadius: bubble.radius,
    paddingHorizontal: bubble.paddingX,
    paddingVertical: bubble.paddingY,
    userSelect: "none",
    overflow: "hidden",
    zIndex: 0,
  },
  // Behind the text: the bubble's zIndex 0 keeps the -1 inside the bubble.
  glow: { zIndex: -1 },
  bubblePressed: { opacity: 0.72 },


  bubblePhoto: { paddingHorizontal: spacing.xs, paddingVertical: spacing.xs },
  caption: { paddingTop: spacing.xs },
  captionPhoto: { paddingHorizontal: spacing.sm, paddingBottom: spacing.xs },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 4, marginTop: 4 },
  chipsOwn: { justifyContent: "flex-end" },
  chip: {
    flexDirection: "row",
    alignItems: "center",
    gap: 3,
    paddingHorizontal: spacing.sm,
    paddingVertical: 3,
    borderRadius: pill.radius,
    backgroundColor: colors.field,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: "transparent",
  },
  chipMine: { borderColor: colors.accent },
  chipEmoji: { fontSize: type.caption },
  chipCount: { fontSize: type.caption, color: colors.textSecondary },

  own: { backgroundColor: colors.bubbleOwn, borderBottomEndRadius: bubble.tail },
  other: {
    backgroundColor: colors.bubbleOther,
    borderBottomStartRadius: bubble.tail,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: colors.bubbleOtherBorder,
  },
  quote: {
    borderStartWidth: 3,
    paddingStart: spacing.sm,
    paddingVertical: bubble.hairline,
    marginBottom: bubble.tail,
    borderRadius: bubble.hairline,
  },
  quoteOther: { borderStartColor: colors.accent },
  quoteOwn: { borderStartColor: colors.onBubbleOwn },
  senderName: { fontSize: type.caption, fontFamily: font.extraBold, color: colors.accent, marginBottom: 2 },
  senderNamePhoto: { paddingHorizontal: spacing.sm, paddingTop: spacing.xs, marginBottom: spacing.xs },
  quoteAuthor: { fontSize: type.caption, fontFamily: font.bold, color: colors.accent },
  quoteAuthorOwn: { fontSize: type.caption, fontFamily: font.bold, color: colors.onBubbleOwn },
  quoteText: { fontSize: type.caption, color: colors.textSecondary },
  quoteTextOwn: { fontSize: type.caption, color: colors.onBubbleOwn, opacity: 0.9 },
  quoteMuted: { fontStyle: "italic", opacity: 0.7 },
  rowHighlighted: { backgroundColor: colors.accentSoft },

  tombstone: { backgroundColor: colors.field },
  tombstoneText: { color: colors.textMuted, fontSize: type.body, fontStyle: "italic" },
  pending: { opacity: 0.6 },
  failed: { opacity: 0.85, borderWidth: 1, borderColor: colors.danger },
  textOwn: { color: colors.onBubbleOwn, fontSize: type.body, lineHeight: bubble.line },
  textOther: { color: colors.text, fontSize: type.body, lineHeight: bubble.line },

  // Edge to edge along the bottom of the bubble: the negative margins undo the
  // bubble's padding, and its overflow clips the strip to the rounded corners.
  strip: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: spacing.sm,
    marginTop: spacing.sm,
    marginHorizontal: -bubble.paddingX,
    marginBottom: -bubble.paddingY,
    paddingHorizontal: bubble.paddingX,
    paddingVertical: spacing.sm,
  },
  stripLang: {
    overflow: "hidden",
    marginTop: bubble.hairline,
    paddingHorizontal: spacing.xs + bubble.hairline,
    borderRadius: radius.check,
    backgroundColor: colors.lensSky,
    color: colors.onLens,
    fontSize: type.micro,
    fontFamily: font.extraBold,
  },
  stripText: { flex: 1, minWidth: 0, fontSize: type.caption, color: colors.stripText, lineHeight: 19 },

  metaRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    marginTop: 3,
    paddingHorizontal: 2,
  },
  metaRowOwn: { justifyContent: "flex-end" },
  translationChip: {
    flexDirection: "row",
    alignItems: "center",
    alignSelf: "flex-start",
    gap: 4,
    minHeight: 21,
    paddingHorizontal: spacing.sm,
    marginTop: spacing.xs,
    borderRadius: radius.pill,
    backgroundColor: colors.chip,
  },
  translationChipText: { fontSize: type.micro, fontFamily: font.bold, color: colors.accent },
  // On the author's own bubble the chip takes the bubble's ink: the accent is the
  // bubble's own colour in the dark theme and would vanish into it.
  translationChipOwn: { backgroundColor: colors.ownChip },
  translationChipTextOwn: { color: colors.onBubbleOwn },
  metaText: { fontSize: type.caption, color: colors.textMuted },
  retryAction: { fontSize: type.caption, fontFamily: font.extraBold, color: colors.danger },
});
