import Ionicons from "@expo/vector-icons/Ionicons";
import { useEffect, useState } from "react";
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Modal,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  View,
} from "react-native";

import { SettingsGroup } from "@/components/SettingsGroup";
import { ToggleRow } from "@/components/ToggleRow";
import { layout, overlay, radius, spacing, type, type ThemeColors, font } from "@/constants/theme";
import { useReportContent } from "@/hooks/useContentReport";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import type { TKey } from "@/i18n/strings";
import { useT } from "@/i18n/useT";
import { apiErrorText } from "@/services/api";
import { REPORT_REASONS, type ReportReason } from "@/services/contentReports";

export const REPORT_COMMENT_MAX = 500;

const REASON_LABELS: Record<ReportReason, TKey> = {
  spam: "reason_spam",
  harassment: "reason_harassment",
  threat: "reason_threat",
  hate: "reason_hate",
  sexual: "reason_sexual",
  other: "reason_other",
};

export type ReportedMessage = {
  chatId: string;
  messageId: string;
  authorId: string;
  authorName: string;
};

export function ReportContentSheet({
  target,
  onSent,
  onClose,
}: {
  target: ReportedMessage | null;
  onSent: (blockFailed: boolean) => void;
  onClose: () => void;
}) {
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  const report = useReportContent();
  const [reason, setReason] = useState<ReportReason | null>(null);
  const [comment, setComment] = useState("");
  const [alsoBlock, setAlsoBlock] = useState(true);
  const visible = target !== null;
  const sending = report.isPending;
  const error = apiErrorText(report.error, t, "error_action_failed");

  useEffect(() => {
    if (!visible) return;
    setReason(null);
    setComment("");
    setAlsoBlock(true);
  }, [visible]);

  const close = () => {
    if (sending) return;
    report.reset();
    onClose();
  };

  const send = () => {
    if (!target || !reason) return;
    report.mutate(
      {
        chatId: target.chatId,
        messageId: target.messageId,
        authorId: target.authorId,
        reason,
        comment: comment.trim() || null,
        alsoBlock,
      },
      { onSuccess: (result) => onSent(result.blockFailed) },
    );
  };

  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={close}>
      <KeyboardAvoidingView
        style={styles.fill}
        behavior={Platform.OS === "ios" ? "padding" : undefined}
      >
        <Pressable style={styles.backdrop} onPress={close}>
          <Pressable style={styles.sheet} onPress={() => {}}>
            <ScrollView keyboardShouldPersistTaps="handled" bounces={false}>
              <Text style={styles.title}>{t("action_report_content")}</Text>
              <Text style={styles.hint}>{t("report_content_hint")}</Text>

              {REPORT_REASONS.map((option) => {
                const selected = reason === option;
                return (
                  <Pressable
                    key={option}
                    testID={`reason-${option}`}
                    accessibilityRole="radio"
                    accessibilityState={{ selected }}
                    disabled={sending}
                    style={styles.reasonRow}
                    onPress={() => setReason(option)}
                  >
                    <Ionicons
                      name={selected ? "radio-button-on" : "radio-button-off"}
                      size={20}
                      color={selected ? colors.accent : colors.textMuted}
                    />
                    <Text style={styles.reasonText}>{t(REASON_LABELS[option])}</Text>
                  </Pressable>
                );
              })}

              <TextInput
                testID="report-content-comment"
                style={styles.input}
                value={comment}
                onChangeText={setComment}
                placeholder={t("report_content_comment_placeholder")}
                placeholderTextColor={colors.textMuted}
                multiline
                maxLength={REPORT_COMMENT_MAX}
                editable={!sending}
              />

              <SettingsGroup>
                <ToggleRow
                  testID="report-content-block"
                  label={t("report_content_block").replace("{name}", () => target?.authorName ?? "")}
                  value={alsoBlock}
                  onValueChange={(value) => {
                    if (!sending) setAlsoBlock(value);
                  }}
                />
              </SettingsGroup>

              {error ? (
                <Text testID="report-content-error" style={styles.error}>
                  {error}
                </Text>
              ) : null}

              <Pressable
                testID="report-content-send"
                accessibilityRole="button"
                disabled={sending || !reason}
                style={[styles.send, (sending || !reason) && styles.sending]}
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
            </ScrollView>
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
      maxHeight: "90%",
      backgroundColor: colors.surface,
      borderTopLeftRadius: 16,
      borderTopRightRadius: 16,
      paddingHorizontal: 20,
      paddingTop: spacing.md + spacing.xs,
      paddingBottom: 32,
    },
    title: { fontSize: type.body, fontFamily: font.bold, color: colors.text },
    hint: { fontSize: type.caption, color: colors.textSecondary, marginTop: 4, marginBottom: 8 },
    reasonRow: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.sm,
      paddingVertical: layout.rowVertical,
    },
    reasonText: { flex: 1, minWidth: 0, fontSize: type.body, color: colors.text },
    input: {
      minHeight: 72,
      marginTop: spacing.sm,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: radius.field,
      paddingHorizontal: 14,
      paddingVertical: 12,
      fontSize: type.body,
      color: colors.text,
      textAlignVertical: "top",
    },
    blockRow: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.sm,
      marginTop: spacing.md,
    },
    blockLabel: { flex: 1, minWidth: 0, fontSize: type.body, color: colors.text },
    error: { fontSize: type.caption, color: colors.danger, marginTop: spacing.xs },
    send: {
      marginTop: spacing.md,
      paddingVertical: layout.cardRow,
      borderRadius: radius.field,
      backgroundColor: colors.accent,
      alignItems: "center",
      justifyContent: "center",
    },
    sending: { opacity: 0.5 },
    sendText: { fontSize: type.body, fontFamily: font.bold, color: colors.onAccent },
    cancel: { paddingTop: spacing.md, alignItems: "center" },
    cancelText: { fontSize: type.body, color: colors.accent },
  });
