import { useState } from "react";
import { ActivityIndicator, Image, Pressable, StyleSheet, Text, View } from "react-native";

import { Icon } from "@/components/Icon";
import { overlay, spacing, type, type ThemeColors, font } from "@/constants/theme";
import { useAttachmentSource } from "@/hooks/useAttachmentSource";
import { canBeTranslated } from "@/services/attachments";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import type { TFunc, TKey } from "@/i18n/strings";
import { VoicePlayer } from "@/components/VoicePlayer";
import { useT } from "@/i18n/useT";
import type { Attachment, DocumentTranslation } from "@/types/attachment";

export const PHOTO_MAX_WIDTH = 240;
export const PHOTO_MAX_HEIGHT = 320;

export function photoBox(
  width?: number | null,
  height?: number | null,
): { width: number; height: number } {
  if (!width || !height) return { width: PHOTO_MAX_WIDTH, height: PHOTO_MAX_WIDTH };
  const scale = Math.min(PHOTO_MAX_WIDTH / width, PHOTO_MAX_HEIGHT / height, 1);
  return { width: Math.round(width * scale), height: Math.round(height * scale) };
}

export function formatBytes(bytes: number, t: TFunc): string {
  const kb = bytes / 1024;
  if (kb < 1024) return `${Math.max(1, Math.round(kb))} ${t("unit_kb")}`;
  return `${(kb / 1024).toLocaleString(undefined, { maximumFractionDigits: 1 })} ${t("unit_mb")}`;
}

export function AttachmentView({
  attachment,
  own,
  onOpen,
  onLongPress,
  onTranslate,
  onOpenTranslation,
  onShowDocument,
  onMore,
}: {
  attachment: Attachment;
  own: boolean;
  onOpen?: () => void;
  onLongPress?: () => void;
  onTranslate?: () => void;
  onOpenTranslation?: () => void;
  onShowDocument?: () => void;
  onMore?: () => void;
}) {
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  const source = useAttachmentSource(attachment.id);
  const [broken, setBroken] = useState(false);
  const [attempt, setAttempt] = useState(0);

  if (attachment.kind === "image") {
    const box = photoBox(attachment.width, attachment.height);
    return (
      <Pressable
        testID="attachment-photo"
        onPress={onOpen}
        onLongPress={onLongPress}
        delayLongPress={350}
        style={[styles.photo, box]}
      >
        {broken ? (
          <Pressable
            testID="retry-attachment"
            onPress={() => {
              setBroken(false);
              setAttempt((n) => n + 1);
            }}
            style={[styles.photo, box, styles.brokenPhoto]}
          >
            <Icon name="refresh" size={20} color={colors.textSecondary} />
            <Text style={styles.retry}>{t("action_retry")}</Text>
          </Pressable>
        ) : source ? (
          <Image
            key={attempt}
            testID="attachment-image"
            source={source}
            onError={() => setBroken(true)}
            style={[styles.photo, box]}
            resizeMode="cover"
          />
        ) : null}
      </Pressable>
    );
  }

  if (attachment.kind === "audio") {
    return (
      <VoicePlayer
        id={attachment.id}
        contentType={attachment.content_type}
        durationMs={attachment.duration_ms ?? 0}
        own={own}
        onLongPress={onLongPress}
      />
    );
  }

  const translation = attachment.translation ?? null;
  const offered = canBeTranslated(attachment) && (onTranslate || onOpenTranslation);

  return (
    <View style={styles.fileBlock}>
      <View style={styles.fileRow}>
        <Pressable
          testID="attachment-file"
          onPress={onOpen}
          onLongPress={onLongPress}
          delayLongPress={350}
          style={styles.file}
        >
          <View style={[styles.icon, own && styles.iconOwn]}>
            <Icon
              name="file"
              size={22}
              color={own ? colors.onBubbleOwn : colors.accent}
            />
          </View>
          <View style={styles.fileBody}>
            <Text style={own ? styles.fileNameOwn : styles.fileName} numberOfLines={1}>
              {attachment.file_name}
            </Text>
            <Text style={own ? styles.fileSizeOwn : styles.fileSize}>
              {formatBytes(attachment.size_bytes, t)}
              {translation ? ` · ${t("original_label")}` : ""}
            </Text>
          </View>
        </Pressable>
        {onMore ? (
          <Pressable
            testID="attachment-more"
            onPress={onMore}
            hitSlop={10}
            accessibilityRole="button"
            accessibilityLabel={t("message_actions")}
            style={styles.more}
          >
            <Icon
              name="more"
              size={18}
              color={own ? colors.onBubbleOwn : colors.textSecondary}
            />
          </Pressable>
        ) : null}
      </View>
      {offered ? (
        <DocumentAction {...{ translation, own, onTranslate, onOpenTranslation, onShowDocument }} />
      ) : null}
    </View>
  );
}

function DocumentAction({
  translation,
  own,
  onTranslate,
  onOpenTranslation,
  onShowDocument,
}: {
  translation: DocumentTranslation | null;
  own: boolean;
  onTranslate?: () => void;
  onOpenTranslation?: () => void;
  onShowDocument?: () => void;
}) {
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  const tint = own ? colors.onBubbleOwn : colors.accent;

  if (translation?.status === "pending") {
    return (
      <Pressable
        testID="document-translating"
        onPress={onShowDocument}
        disabled={!onShowDocument}
        accessibilityRole="button"
        style={styles.action}
      >
        <ActivityIndicator size="small" color={tint} />
        <Text style={[styles.actionLabel, { color: tint }]}>{t("doc_translating")}</Text>
      </Pressable>
    );
  }

  if (translation?.status === "failed") {
    const refusal = translation.failure ?? "";
    const sentence = FILE_REFUSALS[refusal];
    return (
      <View style={styles.failedBlock}>
        <Text testID="document-failed" style={[styles.failedText, own && styles.failedTextOwn]}>
          {t(sentence ?? "doc_failed_retry")}
        </Text>
        {PERMANENT_REFUSALS.has(refusal) ? null : (
          <TranslateButton tint={tint} onPress={onTranslate} />
        )}
      </View>
    );
  }

  const ready = translation?.status === "done";
  if (!ready) return <TranslateButton tint={tint} onPress={onTranslate} />;
  return (
    <Pressable testID="open-translation" onPress={onOpenTranslation} style={styles.action}>
      <Icon name="translate" size={16} color={tint} />
      <Text style={[styles.actionLabel, { color: tint }]}>{t("doc_open_translation")}</Text>
    </Pressable>
  );
}

export const FILE_REFUSALS: Record<string, TKey> = {
  document_too_large: "doc_too_large",
  document_unreadable: "doc_unreadable",
  translation_budget_spent: "doc_budget_spent",
};

export const PERMANENT_REFUSALS = new Set(["document_too_large", "document_unreadable"]);

function TranslateButton({ tint, onPress }: { tint: string; onPress?: () => void }) {
  const t = useT();
  const styles = useThemedStyles(makeStyles);
  return (
    <Pressable testID="translate-document" onPress={onPress} style={styles.action}>
      <Icon name="sparkles" size={16} color={tint} />
      <Text style={[styles.actionLabel, { color: tint }]}>{t("doc_translate")}</Text>
    </Pressable>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    photo: { borderRadius: 14, backgroundColor: colors.field },
    brokenPhoto: { alignItems: "center", justifyContent: "center", gap: spacing.xs },
    retry: { fontSize: type.caption, fontFamily: font.bold, color: colors.textSecondary },

    fileBlock: { gap: spacing.xs },
    fileRow: { flexDirection: "row", alignItems: "flex-start", gap: spacing.xs },
    file: { flexDirection: "row", alignItems: "center", gap: spacing.sm, flexShrink: 1 },
    more: { paddingTop: spacing.xs },
    action: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.xs,
      paddingVertical: spacing.xs,
    },
    actionLabel: { fontSize: type.caption, fontFamily: font.bold },
    failedBlock: { gap: spacing.xs },
    failedText: { fontSize: type.caption, color: colors.textSecondary },
    failedTextOwn: { color: colors.onBubbleOwn, opacity: 0.8 },
    icon: {
      width: 40,
      height: 40,
      borderRadius: 20,
      backgroundColor: colors.accentSoft,
      alignItems: "center",
      justifyContent: "center",
    },
    iconOwn: { backgroundColor: overlay.onPhoto },
    fileBody: { flexShrink: 1, minWidth: 0 },
    fileName: { fontSize: type.body, color: colors.text },
    fileNameOwn: { fontSize: type.body, color: colors.onBubbleOwn },
    fileSize: { fontSize: type.caption, color: colors.textSecondary },
    fileSizeOwn: { fontSize: type.caption, color: colors.onBubbleOwn, opacity: 0.8 },
  });
