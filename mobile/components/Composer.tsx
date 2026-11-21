import Ionicons from "@expo/vector-icons/Ionicons";
import { Icon } from "@/components/Icon";
import Svg, { Circle } from "react-native-svg";
import { useEffect, useRef, useState } from "react";
import { Platform, Pressable, StyleSheet, Text, TextInput, View } from "react-native";

import { AttachSheet } from "@/components/AttachSheet";
import { AttachmentDraft } from "@/components/AttachmentDraft";
import { STYLE_ICON } from "@/components/StylePicker";
import { VoiceRecordBar } from "@/components/VoiceRecordBar";
import { hasHardwareKeyboard, shouldSendOnEnter, type ComposerKey } from "@/components/composerKeys";
import { control, radius, spacing, type, type ThemeColors, font } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { useSession } from "@/hooks/useAuth";
import { TypingDots } from "@/components/TypingDots";
import { useTranslationPreview } from "@/hooks/useTranslationPreview";
import { useVoiceRecorder } from "@/hooks/useVoiceRecorder";
import type { TKey } from "@/i18n/strings";
import { useT } from "@/i18n/useT";
import { ApiError, apiErrorText, worthRetrying } from "@/services/api";
import { reportError } from "@/services/errorReporting";
import {
  CameraDeniedError,
  pickCamera,
  pickDocument,
  pickPhoto,
  UnsupportedImageError,
  uploadAttachment,
  type PickedFile,
} from "@/services/attachments";
import { discardRecording } from "@/services/voiceRecorder";
import type { Attachment } from "@/types/attachment";
import type { StylePreference } from "@/types/chat";

export const MAX_MESSAGE_LENGTH = 4000;

type Draft = { file: PickedFile; progress: number; uploaded: Attachment | null; error: unknown };

type VoiceDraft = Draft & { durationMs: number };


const VOICE_PROBLEM_TEXT = {
  denied: "voice_denied",
  blocked: "voice_blocked",
  failed: "voice_failed",
  insecure: "voice_insecure",
  unsupported: "voice_unsupported",
} as const;

export function Composer({
  onSend,
  onTyping,
  bottomInset,
  editing = null,
  onEdit,
  onCancelEdit,
  chatStyle = "auto",
  onOpenStyle,
  preview,
}: {
  onSend: (text: string, attachment?: Attachment | null) => boolean;
  onTyping: () => void;
  bottomInset: number;
  editing?: { id: string; text: string } | null;
  onEdit?: (text: string) => void;
  onCancelEdit?: () => void;
  chatStyle?: string;
  onOpenStyle?: () => void;
  // A direct chat whose partner reads another language: the draft is previewed
  // in their language above the field.
  preview?: { chatId: string; partnerName: string };
}) {
  const [draft, setDraft] = useState("");
  const [attachment, setAttachment] = useState<Draft | null>(null);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [pickError, setPickError] = useState<TKey | null>(null);
  const { data: session } = useSession();
  const voice = useVoiceRecorder();
  const [voiceDraft, setVoiceDraft] = useState<VoiceDraft | null>(null);
  const voiceUpload = useRef<AbortController | null>(null);
  const upload = useRef<AbortController | null>(null);
  const picking = useRef(false);
  const [inputKey, setInputKey] = useState(0);
  const inputFocused = useRef(false);
  const refocus = useRef(false);
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  const previewed = useTranslationPreview(editing ? undefined : preview?.chatId, draft);

  const loaded = useRef<string | null>(null);
  useEffect(() => {
    if (editing && loaded.current !== editing.id) setDraft(editing.text);
    if (!editing && loaded.current !== null) setDraft("");
    loaded.current = editing?.id ?? null;
  }, [editing]);

  const voiceFile = useRef<string | null>(null);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      voiceUpload.current?.abort();
      discardRecording(voiceFile.current);
    };
  }, []);

  const clearVoice = (discard: boolean) => {
    voiceUpload.current?.abort();
    voiceUpload.current = null;
    if (discard) discardRecording(voiceDraft?.file.uri);
    voiceFile.current = null;
    setVoiceDraft(null);
  };

  const deliverVoice = (draft: VoiceDraft, uploaded: Attachment) => {
    if (onSend("", uploaded)) {
      discardRecording(draft.file.uri);
      voiceFile.current = null;
      voiceUpload.current = null;
      setVoiceDraft(null);
      return;
    }
    setVoiceDraft({ ...draft, uploaded, progress: 1, error: new ApiError(0, "network", "not sent") });
  };

  const uploadVoice = async (draft: VoiceDraft) => {
    voiceUpload.current?.abort();
    const mine = new AbortController();
    voiceUpload.current = mine;
    voiceFile.current = draft.file.uri;
    setVoiceDraft({ ...draft, progress: 0, uploaded: null, error: null });
    try {
      const uploaded = await uploadAttachment(draft.file, {
        durationMs: draft.durationMs,
        signal: mine.signal,
        onProgress: (fraction) => {
          if (voiceUpload.current !== mine) return;
          setVoiceDraft((current) => (current ? { ...current, progress: fraction } : current));
        },
      });
      if (voiceUpload.current !== mine) return;
      deliverVoice(draft, uploaded);
    } catch (error) {
      if (voiceUpload.current !== mine) return;
      setVoiceDraft({ ...draft, progress: 0, uploaded: null, error });
    }
  };

  const sendVoice = async () => {
    const recording = await voice.finish();
    if (!recording) return;
    if (!mounted.current) return discardRecording(recording.uri);
    await uploadVoice({
      file: {
        uri: recording.uri,
        name: recording.mimeType === "audio/webm" ? "voice.webm" : "voice.m4a",
        mimeType: recording.mimeType,
      },
      durationMs: recording.durationMs,
      progress: 0,
      uploaded: null,
      error: null,
    });
  };

  const retryVoice = () => {
    if (!voiceDraft) return;
    if (voiceDraft.uploaded) deliverVoice(voiceDraft, voiceDraft.uploaded);
    else void uploadVoice(voiceDraft);
  };

  const clearAttachment = () => {
    upload.current?.abort();
    upload.current = null;
    setAttachment(null);
  };

  const startUpload = async (file: PickedFile) => {
    upload.current?.abort();
    const mine = new AbortController();
    upload.current = mine;
    setAttachment({ file, progress: 0, uploaded: null, error: null });
    const update = (change: Partial<Draft>) => {
      if (upload.current !== mine) return;
      setAttachment((current) => (current ? { ...current, ...change } : current));
    };

    try {
      const uploaded = await uploadAttachment(file, {
        onProgress: (fraction) => update({ progress: fraction }),
        signal: mine.signal,
      });
      update({ uploaded, progress: 1 });
    } catch (error) {
      update({ error });
    }
  };

  const attach = async (pick: () => Promise<PickedFile | null>) => {
    if (picking.current) return;
    picking.current = true;
    setPickError(null);

    let file: PickedFile | null;
    try {
      file = await pick();
    } catch (error) {
      picking.current = false;
      setSheetOpen(false);
      if (error instanceof CameraDeniedError) {
        setPickError("attach_camera_denied");
        return;
      }
      if (__DEV__) console.warn("attachment picker failed:", error);
      reportError(error, { kind: "attachment_pick" });
      setPickError(
        error instanceof UnsupportedImageError ? "attach_unsupported_image" : "attach_pick_failed",
      );
      return;
    }
    picking.current = false;
    setSheetOpen(false);
    if (!file) return;
    await startUpload(file);
  };

  const ready = attachment && !editing ? !!attachment.uploaded : !!draft.trim();
  const voiceBusy = voice.state !== "idle" || voiceDraft !== null;
  const micShown =
    !editing &&
    !attachment &&
    !draft.trim() &&
    session?.voice_messages === true;

  const send = () => {
    const text = draft.trim();
    if (editing) {
      if (!text) return;
      if (text !== editing.text) onEdit?.(text);
      else onCancelEdit?.();
      return;
    }
    if (!ready) return;
    if (onSend(text, attachment?.uploaded ?? null)) {
      setDraft("");
      if (Platform.OS !== "web") {
        refocus.current = inputFocused.current;
        setInputKey((key) => key + 1);
      }
      upload.current = null;
      setAttachment(null);
    }
  };

  return (
    <View style={[styles.compose, { paddingBottom: 8 + bottomInset }]}>
      {pickError ? (
        <Text testID="attach-error" style={styles.attachError}>
          {t(pickError)}
        </Text>
      ) : null}

      {previewed && preview ? (
        <View testID="translation-preview" style={styles.preview}>
          <Svg width={24} height={16} viewBox="0 0 24 16" style={styles.previewLens}>
            <Circle cx={8} cy={8} r={7} fill={colors.lensSky} />
            <Circle cx={16} cy={8} r={7} fill={colors.lensSand} fillOpacity={0.85} />
          </Svg>
          <View style={styles.previewBody}>
            <Text style={styles.previewLabel} numberOfLines={1}>
              {t("composer_preview").replace("{name}", () => preview.partnerName)} ·{" "}
              {previewed.targetLang.toUpperCase()}
            </Text>
            {previewed.state === "ready" ? (
              <Text style={styles.previewText} numberOfLines={3}>
                {previewed.text}
              </Text>
            ) : (
              <TypingDots testID="translation-preview-typing" />
            )}
          </View>
        </View>
      ) : null}

      {onOpenStyle && !editing ? (
        <Pressable
          testID="style-chip"
          onPress={onOpenStyle}
          hitSlop={8}
          style={styles.styleChip}
          accessibilityRole="button"
          accessibilityLabel={`${t("style_title")}: ${t(`style_${chatStyle}` as TKey)}`}
        >
          <Ionicons
            testID={`style-icon-${chatStyle}`}
            name={STYLE_ICON[chatStyle as StylePreference] ?? STYLE_ICON.auto}
            size={16}
            color={colors.textSecondary}
          />
          <Text style={styles.styleChipText}>
            {t("composer_style").replace("{name}", t(`style_${chatStyle}` as TKey))}
          </Text>
          <Icon name="chevron-down" size={14} color={colors.textSecondary} />
        </Pressable>
      ) : null}

      {voice.problem ? (
        <View style={styles.voiceProblem}>
          <Text testID="voice-problem" style={styles.attachError}>
            {t(VOICE_PROBLEM_TEXT[voice.problem])}
          </Text>
          {voice.problem === "blocked" && Platform.OS !== "web" ? (
            <Pressable testID="voice-open-settings" onPress={voice.openSettings} hitSlop={8}>
              <Text style={styles.settingsLink}>{t("voice_open_settings")}</Text>
            </Pressable>
          ) : null}
        </View>
      ) : null}

      {attachment ? (
        <AttachmentDraft
          file={attachment.file}
          progress={attachment.progress}
          ready={!!attachment.uploaded}
          error={apiErrorText(attachment.error, t, "attach_failed")}
          onRetry={
            worthRetrying(attachment.error) ? () => void startUpload(attachment.file) : undefined
          }
          onCancel={clearAttachment}
        />
      ) : null}

      {voiceBusy ? (
        <VoiceRecordBar
          elapsedMs={voice.state === "idle" ? 0 : voice.elapsedMs}
          uploading={
            voiceDraft
              ? {
                  progress: voiceDraft.progress,
                  error: apiErrorText(voiceDraft.error, t, "attach_failed"),
                  onRetry: voiceDraft.error && worthRetrying(voiceDraft.error) ? retryVoice : undefined,
                }
              : null
          }
          onCancel={voiceDraft ? () => clearVoice(true) : () => void voice.cancel()}
          onSend={() => void sendVoice()}
        />
      ) : (
      <View style={styles.row}>
        {editing ? null : (
          <Pressable
            testID="attach-button"
            onPress={() => setSheetOpen(true)}
            accessibilityLabel={t("attach_action")}
            style={styles.attachButton}
          >
            <Icon name="attach" size={24} color={colors.textSecondary} />
          </Pressable>
        )}
        <TextInput
        key={inputKey}
        autoFocus={refocus.current}
        onFocus={() => (inputFocused.current = true)}
        onBlur={() => (inputFocused.current = false)}
        style={styles.input}
        value={draft}
        onChangeText={(text) => {
          setDraft(text);
          if (text.trim() && !editing) onTyping();
        }}
        placeholder={t("message_placeholder")}
        placeholderTextColor={colors.textMuted}
        multiline
        maxLength={MAX_MESSAGE_LENGTH}
        {...(Platform.OS === "web"
          ? {
              rows: 1,
              onKeyPress: (e: { nativeEvent: unknown; preventDefault: () => void }) => {
                if (!shouldSendOnEnter(e.nativeEvent as ComposerKey, hasHardwareKeyboard())) {
                  return;
                }
                e.preventDefault();
                send();
              },
            }
          : null)}
      />
        {micShown ? (
          <Pressable
            testID="mic-button"
            onPress={() => void voice.start()}
            accessibilityLabel={t("voice_record")}
            style={[styles.sendButton, styles.micButton]}
          >
            <Icon name="mic" size={22} color={colors.onBubbleOwn} />
          </Pressable>
        ) : (
          <Pressable
            testID="send-button"
            onPress={send}
            disabled={!ready}
            style={[styles.sendButton, !ready && styles.sendDisabled]}
          >
            <Icon name={editing ? "check" : "send"} size={22} color={colors.onLens} />
          </Pressable>
        )}
      </View>
      )}

      <AttachSheet
        visible={sheetOpen}
        onClose={() => setSheetOpen(false)}
        onFile={() => void attach(pickDocument)}
        onGallery={() => void attach(pickPhoto)}
        onCamera={() => void attach(pickCamera)}
      />
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    compose: {
      padding: spacing.sm,
      backgroundColor: colors.surface,
      borderTopWidth: StyleSheet.hairlineWidth,
      borderTopColor: colors.border,
    },
    row: { flexDirection: "row", alignItems: "flex-end", gap: spacing.sm },
    attachError: { fontSize: type.caption, color: colors.danger, paddingBottom: spacing.xs },
    voiceProblem: { gap: spacing.xs },
    settingsLink: { fontSize: type.caption, fontFamily: font.bold, color: colors.accent },
    preview: {
      flexDirection: "row",
      alignItems: "flex-start",
      gap: spacing.sm + spacing.xs,
      paddingHorizontal: spacing.sm + spacing.xs,
      paddingVertical: spacing.sm,
      marginBottom: spacing.sm,
      borderRadius: radius.field,
      backgroundColor: colors.stripFrom,
    },
    previewLens: { marginTop: spacing.xs / 2 },
    previewBody: { flex: 1, minWidth: 0 },
    previewLabel: { fontSize: type.micro, fontFamily: font.bold, color: colors.textSecondary },
    previewText: { fontSize: type.caption, color: colors.text, marginTop: spacing.xs / 2 },
    styleChip: {
      flexDirection: "row",
      alignItems: "center",
      alignSelf: "flex-start",
      gap: 6,
      minHeight: 30,
      paddingHorizontal: spacing.sm,
      marginBottom: spacing.sm,
      borderRadius: radius.pill,
      backgroundColor: colors.chip,
    },
    styleChipText: { fontSize: type.micro, fontFamily: font.bold, color: colors.textSecondary },
    attachButton: {
      width: control.composer,
      height: control.composer,
      flexShrink: 0,
      alignItems: "center",
      justifyContent: "center",
    },
    input: {
      flex: 1,
      minWidth: 0,
      minHeight: control.composer,
      maxHeight: 120,
      borderRadius: control.composer / 2,
      backgroundColor: colors.field,
      paddingHorizontal: spacing.md,
      paddingVertical: 11,
      fontSize: type.body,
      color: colors.text,
    },
    sendButton: {
      width: control.composer,
      height: control.composer,
      flexShrink: 0,
      borderRadius: control.composer / 2,
      backgroundColor: colors.lensSky,
      alignItems: "center",
      justifyContent: "center",
    },
    micButton: { backgroundColor: colors.micHalo },
    sendDisabled: { opacity: 0.4 },
  });
