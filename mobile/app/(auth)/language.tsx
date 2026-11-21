import { useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Icon } from "@/components/Icon";
import { PrimaryButton } from "@/components/PrimaryButton";
import { LANGUAGES } from "@/constants/languages";
import { layout, radius, spacing, type, type ThemeColors, font } from "@/constants/theme";
import { useSession, useUpdateProfile } from "@/hooks/useAuth";
import { useGoBack } from "@/hooks/useGoBack";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import { apiErrorText } from "@/services/api";
import type { ReadingLanguage } from "@/types/user";
import { BACK_ICON, MIRROR_ICONS } from "@/services/layoutDirection";

export default function LanguageScreen() {
  const { data: user } = useSession();
  const [selected, setSelected] = useState<ReadingLanguage>(
    (user?.reading_language as ReadingLanguage) ?? "en",
  );
  const update = useUpdateProfile();
  const goBack = useGoBack();
  const insets = useSafeAreaInsets();
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);

  const onDone = () => {
    update.mutate(
      { reading_language: selected },
      { onSuccess: goBack },
    );
  };

  const errorText = apiErrorText(update.error, t, "error_save_failed");

  return (
    <View style={styles.flex}>
      <ScrollView
        contentContainerStyle={[styles.container, { paddingTop: insets.top + spacing.md }]}
      >
        <Pressable style={styles.back} onPress={goBack} hitSlop={8}>
          <Icon name={BACK_ICON} size={22} color={colors.text} mirror={MIRROR_ICONS} />
        </Pressable>

        <Text style={styles.title}>{t("reading_language_title")}</Text>
        <Text style={styles.subtitle}>{t("reading_language_subtitle")}</Text>

        {LANGUAGES.map((lang) => {
          const active = lang.code === selected;
          return (
            <Pressable
              key={lang.code}
              onPress={() => setSelected(lang.code)}
              style={[styles.row, active && styles.rowActive]}
              accessibilityRole="radio"
              accessibilityState={{ selected: active }}
            >
              <Text style={styles.flag}>{lang.flag}</Text>
              <View style={styles.rowText}>
                <Text style={styles.native}>{lang.native}</Text>
                {/* Skipped when it would just repeat the line above (English). */}
                {lang.english !== lang.native ? (
                  <Text style={styles.english}>{lang.english}</Text>
                ) : null}
              </View>
              {active ? (
                <View style={styles.check}>
                  <Icon name="check" size={15} color={colors.onAccent} />
                </View>
              ) : null}
            </Pressable>
          );
        })}
      </ScrollView>

      <View style={[styles.footer, { paddingBottom: insets.bottom + spacing.md }]}>
        {errorText ? <Text style={styles.error}>{errorText}</Text> : null}

        <PrimaryButton title={t("action_done")} onPress={onDone} loading={update.isPending} />
      </View>
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    flex: { flex: 1, backgroundColor: colors.surface },
    container: { paddingHorizontal: spacing.lg, paddingBottom: spacing.md },

    back: {
      width: 40,
      height: 40,
      borderRadius: radius.field,
      backgroundColor: colors.field,
      alignItems: "center",
      justifyContent: "center",
    },
    title: { fontSize: type.screen, fontFamily: font.extraBold, color: colors.text, marginTop: spacing.xl },
    subtitle: {
      fontSize: type.caption,
      color: colors.textSecondary,
      marginTop: spacing.sm,
      marginBottom: spacing.lg,
      lineHeight: 20,
    },

    row: {
      flexDirection: "row",
      alignItems: "center",
      paddingVertical: layout.cardRow,
      paddingHorizontal: spacing.md,
      borderRadius: radius.field,
      borderWidth: 1.5,
      borderColor: "transparent",
      backgroundColor: colors.field,
      marginBottom: spacing.sm,
    },
    rowActive: { borderColor: colors.accent, backgroundColor: colors.accentSoft },
    flag: { fontSize: type.screen, marginEnd: spacing.md },
    rowText: { flex: 1 },
    native: { fontSize: type.body, fontFamily: font.bold, color: colors.text },
    english: { fontSize: type.caption, color: colors.textSecondary, marginTop: 1 },
    check: {
      width: 24,
      height: 24,
      borderRadius: radius.field,
      backgroundColor: colors.accent,
      alignItems: "center",
      justifyContent: "center",
    },

    footer: {
      paddingHorizontal: spacing.lg,
      paddingTop: spacing.md,
      borderTopWidth: StyleSheet.hairlineWidth,
      borderTopColor: colors.border,
      backgroundColor: colors.surface,
    },
    error: { fontSize: type.caption, color: colors.danger, marginBottom: spacing.sm },
  });
