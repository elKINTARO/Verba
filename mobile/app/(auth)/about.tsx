import { useRouter } from "expo-router";
import { useState } from "react";
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Chip } from "@/components/Chip";
import { IconHero } from "@/components/IconHero";
import { AvatarPicker } from "@/components/AvatarPicker";
import { PrimaryButton } from "@/components/PrimaryButton";
import { StepHeader } from "@/components/StepHeader";
import { TextField } from "@/components/TextField";
import { LANGUAGES } from "@/constants/languages";
import { font, layout, spacing, type, type ThemeColors } from "@/constants/theme";
import { useSession, useUpdateProfile } from "@/hooks/useAuth";
import { useThemedStyles } from "@/hooks/useTheme";
import { preferredLang } from "@/i18n/preferredLang";
import { useT } from "@/i18n/useT";
import { apiErrorText } from "@/services/api";
import { RTL_LAYOUT } from "@/services/layoutDirection";
import type { ReadingLanguage } from "@/types/user";

export default function AboutScreen() {
  const { data: user } = useSession();
  const [name, setName] = useState(user?.display_name ?? "");
  const [reading, setReading] = useState<ReadingLanguage>(
    (user?.reading_language as ReadingLanguage | undefined) ?? preferredLang(),
  );
  const [understood, setUnderstood] = useState<ReadingLanguage[]>(
    (user?.understood_languages as ReadingLanguage[] | undefined) ?? [],
  );
  const update = useUpdateProfile();
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const t = useT();
  const styles = useThemedStyles(makeStyles);

  const canContinue = name.trim().length > 0;

  const onContinue = () => {
    if (!canContinue) return;
    update.mutate(
      { display_name: name.trim(), reading_language: reading, understood_languages: understood },
      { onSuccess: () => router.replace("/(auth)/gender") },
    );
  };

  const chooseReading = (code: ReadingLanguage) => {
    setReading(code);
    setUnderstood((current) => current.filter((other) => other !== code));
  };

  const toggleUnderstood = (code: ReadingLanguage) =>
    setUnderstood((current) =>
      current.includes(code) ? current.filter((other) => other !== code) : [...current, code],
    );

  const errorText = apiErrorText(update.error, t, "error_save_failed");

  return (
    <KeyboardAvoidingView
      style={styles.flex}
      behavior={Platform.OS === "ios" ? "padding" : "height"}
    >
      <ScrollView
        contentContainerStyle={[styles.container, { paddingTop: insets.top + spacing.md }]}
        keyboardShouldPersistTaps="handled"
      >
        <StepHeader step="about" />
        <IconHero align="start" icon="profile-card" title={t("about_title")} subtitle={t("about_subtitle")} />
        <View style={styles.avatars}>
          <AvatarPicker name={name} />
        </View>

        <TextField
          label={t("field_name")}
          value={name}
          onChangeText={setName}
          placeholder={t("placeholder_name")}
          autoFocus
          autoCapitalize="words"
          maxLength={120}
          returnKeyType="done"
          onSubmitEditing={onContinue}
          error={!!errorText}
          testID="about-name"
        />

        <Text style={[styles.label, !RTL_LAYOUT && styles.labelCaps]}>
          {t("reading_language_title")}
        </Text>
        <View style={styles.chips}>
          {LANGUAGES.map((lang) => (
            <Chip
              key={lang.code}
              label={lang.native}
              flag={lang.flag}
              selected={lang.code === reading}
              onPress={() => chooseReading(lang.code)}
              testID={`reading-${lang.code}`}
            />
          ))}
        </View>

        <Text style={[styles.label, !RTL_LAYOUT && styles.labelCaps]}>
          {t("understood_languages_title")}
        </Text>
        <View style={styles.chips}>
          {LANGUAGES.filter((lang) => lang.code !== reading).map((lang) => (
            <Chip
              key={lang.code}
              label={lang.native}
              flag={lang.flag}
              selected={understood.includes(lang.code)}
              onPress={() => toggleUnderstood(lang.code)}
              testID={`understood-${lang.code}`}
            />
          ))}
        </View>

        {errorText ? <Text style={styles.error}>{errorText}</Text> : null}

        <View style={styles.submit}>
          <PrimaryButton
            title={t("action_next")}
            onPress={onContinue}
            loading={update.isPending}
            disabled={!canContinue}
          />
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    avatars: { marginBottom: spacing.md },
    flex: { flex: 1, backgroundColor: colors.screen },
    container: { paddingHorizontal: layout.gutter, paddingBottom: spacing.lg, flexGrow: 1 },
    label: {
      fontSize: type.micro,
      fontFamily: font.extraBold,
      color: colors.textMuted,
      marginTop: spacing.sm,
      marginBottom: spacing.sm,
      marginStart: spacing.xs,
    },
    labelCaps: { letterSpacing: 1.1, textTransform: "uppercase" },
    chips: { flexDirection: "row", flexWrap: "wrap", gap: spacing.sm, marginBottom: spacing.md },
    error: { fontSize: type.caption, color: colors.danger, marginBottom: spacing.sm },
    submit: { marginTop: spacing.md },
  });
