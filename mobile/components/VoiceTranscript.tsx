import { useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";

import { radius, spacing, type, type ThemeColors, font } from "@/constants/theme";
import { useSession } from "@/hooks/useAuth";
import { useThemedStyles } from "@/hooks/useTheme";
import { languageName } from "@/i18n/languageNames";
import type { TKey } from "@/i18n/strings";
import { useT, useUiLang } from "@/i18n/useT";
import { contentDirection } from "@/services/layoutDirection";
import {
  canAskTranslation,
  canRetryTranscript,
  needsVoiceTextRequest,
  voiceTextLanguage,
  voiceTextState,
} from "@/services/voiceText";
import type { VoiceTranscript as Transcript } from "@/types/attachment";

type Props = {
  transcript: Transcript | null | undefined;
  sourceLang: string;
  translatedText?: string | null;
  translationPending?: boolean;
  translationFailed?: boolean;
  budgetSpent?: boolean;
  onShow: () => void;
  onRetry: () => void;
  onTranslate: () => void;
};

export function VoiceTranscript({
  transcript,
  sourceLang,
  translatedText,
  translationPending = false,
  translationFailed = false,
  budgetSpent = false,
  onShow,
  onRetry,
  onTranslate,
}: Props) {
  const t = useT();
  const uiLang = useUiLang();
  const { data: user } = useSession();
  const styles = useThemedStyles(makeStyles);
  const [expanded, setExpanded] = useState(false);

  const input = {
    expanded,
    transcript,
    user,
    sourceLang,
    translatedText,
    translationPending,
    translationFailed,
    budgetSpent,
  };
  const state = voiceTextState(input);
  const language = voiceTextLanguage(transcript, sourceLang);
  const label = (key: TKey, code: string) => t(key).replace("{language}", languageName(code, uiLang));

  const show = () => {
    setExpanded(true);
    if (needsVoiceTextRequest(input)) onShow();
  };

  if (state === "collapsed") {
    return (
      <Pressable testID="voice-text-show" onPress={show} accessibilityRole="button" style={styles.toggle}>
        <Text style={styles.link}>{t("voice_show_text")}</Text>
      </Pressable>
    );
  }

  const showsOriginal = !!transcript?.text && ["original_only", "translating", "both", "translation_failed", "failed"].includes(state);

  return (
    <View testID="voice-text" style={styles.box}>
      {showsOriginal && (
        <View testID="voice-text-original" style={styles.block}>
          <Text style={styles.label}>{label("voice_original_in", language)}</Text>
          <Text selectable style={[styles.body, contentDirection(transcript!.text!)]}>
            {transcript!.text}
          </Text>
        </View>
      )}

      {state === "both" && (
        <View testID="voice-text-translation" style={styles.block}>
          <Text style={styles.label}>{label("voice_translation_in", user?.reading_language ?? "")}</Text>
          <Text selectable style={[styles.body, contentDirection(translatedText!)]}>
            {translatedText}
          </Text>
        </View>
      )}

      {state === "transcribing" && <Busy text={t("voice_transcribing")} />}
      {state === "translating" && <Busy text={t("translating")} />}
      {state === "empty" && <Text style={styles.note}>{t("voice_empty")}</Text>}
      {state === "budget" && <Text style={styles.note}>{t("voice_budget_spent")}</Text>}

      {state === "failed" && (
        <View style={styles.row}>
          <Text style={styles.note}>{t("voice_transcribe_failed")}</Text>
          {canRetryTranscript(transcript) && (
            <Pressable testID="voice-text-retry" onPress={onRetry} accessibilityRole="button">
              <Text style={styles.link}>{t("action_retry")}</Text>
            </Pressable>
          )}
        </View>
      )}

      {state === "translation_failed" && (
        <View style={styles.row}>
          <Text style={styles.note}>{t("voice_translate_failed")}</Text>
          <Pressable testID="voice-text-retry" onPress={onTranslate} accessibilityRole="button">
            <Text style={styles.link}>{t("action_retry")}</Text>
          </Pressable>
        </View>
      )}

      {state === "original_only" && canAskTranslation(user, language) && (
        <Pressable testID="voice-text-translate" onPress={onTranslate} accessibilityRole="button">
          <Text style={styles.link}>{t("action_translate")}</Text>
        </Pressable>
      )}

      <Pressable testID="voice-text-hide" onPress={() => setExpanded(false)} accessibilityRole="button">
        <Text style={styles.link}>{t("voice_hide_text")}</Text>
      </Pressable>
    </View>
  );
}

function Busy({ text }: { text: string }) {
  const styles = useThemedStyles(makeStyles);
  return (
    <View style={styles.row}>
      <ActivityIndicator size="small" />
      <Text style={styles.note}>{text}</Text>
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    toggle: { alignSelf: "flex-start", marginTop: spacing.xs },
    link: { fontSize: type.caption, fontFamily: font.bold, color: colors.accent },
    box: {
      alignSelf: "stretch",
      marginTop: spacing.xs,
      padding: 10,
      gap: spacing.sm,
      borderRadius: radius.field,
      backgroundColor: colors.accentSoft,
    },
    block: { gap: 3 },
    label: {
      fontSize: type.micro,
      fontFamily: font.extraBold,
      letterSpacing: 0.5,
      color: colors.textSecondary,
      textAlign: "auto",
    },
    body: { fontSize: type.caption, color: colors.text, lineHeight: 19 },
    note: { fontSize: type.caption, color: colors.textSecondary },
    row: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
  });
