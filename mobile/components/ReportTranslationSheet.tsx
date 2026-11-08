import { useEffect, useState } from "react";
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Modal,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
} from "react-native";

import { layout, overlay, radius, spacing, type, type ThemeColors, font } from "@/constants/theme";
import { useReportTranslation } from "@/hooks/useTranslationReport";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import { apiErrorText } from "@/services/api";

export const COMMENT_MAX = 500;

export function ReportTranslationSheet({
  messageId,
  onSent,
  onClose,
}: {
  messageId: string | null;
  onSent: () => void;
  onClose: () => void;
}) {
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  const report = useReportTranslation();
  const [comment, setComment] = useState("");
  const visible = messageId !== null;
  const sending = report.isPending;
  const error = apiErrorText(report.error, t, "error_action_failed");

  useEffect(() => {
    if (visible) setComment("");
  }, [visible]);

  const close = () => {
    report.reset();
    onClose();
  };

  const send = () => {
    if (!messageId) return;
    report.mutate({ messageId, comment: comment.trim() || null }, { onSuccess: onSent });
  };

  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={close}>
      <KeyboardAvoidingView
        style={styles.fill}
        behavior={Platform.OS === "ios" ? "padding" : undefined}
      >
        <Pressable style={styles.backdrop} onPress={close}>
          <Pressable style={styles.sheet} onPress={() => {}}>
            <Text style={styles.title}>{t("action_report_translation")}</Text>
            <Text style={styles.hint}>{t("report_translation_hint")}</Text>

            <TextInput
              testID="report-comment"
              style={styles.input}
              value={comment}
              onChangeText={setComment}
              placeholder={t("report_translation_placeholder")}
              placeholderTextColor={colors.textMuted}
              multiline
              maxLength={COMMENT_MAX}
              editable={!sending}
            />

            {error ? (
              <Text testID="report-error" style={styles.error}>
                {error}
              </Text>
            ) : null}

            <Pressable
              testID="report-send"
              accessibilityRole="button"
              disabled={sending}
              style={[styles.send, sending && styles.sending]}
              onPress={send}
            >
              {sending ? (
                <ActivityIndicator color={colors.onAccent} />
              ) : (
                <Text style={styles.sendText}>{t("action_send_report")}</Text>
              )}
            </Pressable>

            <Pressable style={styles.cancel} onPress={close}>
              <Text style={styles.cancelText}>{t("action_cancel")}</Text>
            </Pressable>
          </Pressable>
        </Pressable>
      </KeyboardAvoidingView>
    </Modal>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    fill: { flex: 1 },
    backdrop: { flex: 1, backgroundColor: overlay.sheet, justifyContent: "flex-end" },
    sheet: {
      backgroundColor: colors.surface,
      borderTopLeftRadius: 16,
      borderTopRightRadius: 16,
      paddingHorizontal: 20,
      paddingTop: spacing.md + spacing.xs,
      paddingBottom: 32,
    },
    title: { fontSize: type.body, fontFamily: font.bold, color: colors.text },
    hint: { fontSize: type.caption, color: colors.textSecondary, marginTop: 4, marginBottom: 12 },
    input: {
      minHeight: 88,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: radius.field,
      paddingHorizontal: 14,
      paddingVertical: 12,
      fontSize: type.body,
      color: colors.text,
      textAlignVertical: "top",
    },
    error: { fontSize: type.caption, color: colors.danger, marginTop: spacing.xs },
    send: {
      marginTop: spacing.md,
      paddingVertical: layout.cardRow,
      borderRadius: radius.field,
      backgroundColor: colors.accent,
      alignItems: "center",
      justifyContent: "center",
    },
    sending: { opacity: 0.6 },
    sendText: { fontSize: type.body, fontFamily: font.bold, color: colors.onAccent },
    cancel: { paddingTop: spacing.md, alignItems: "center" },
    cancelText: { fontSize: type.body, color: colors.accent },
  });
