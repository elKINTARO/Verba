import { useRouter } from "expo-router";
import { useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ActionSheet } from "@/components/ActionSheet";
import { LensHero } from "@/components/LensHero";
import { BRAND, Logo } from "@/components/Logo";
import { PrimaryButton } from "@/components/PrimaryButton";
import { StepHeader } from "@/components/StepHeader";
import { SettingsGroup } from "@/components/SettingsGroup";
import { SettingsRow } from "@/components/SettingsRow";
import type { IconName } from "@/constants/icons.generated";
import { LANGUAGES } from "@/constants/languages";
import { layout, spacing, tile, type, type ThemeColors } from "@/constants/theme";
import { useThemedStyles } from "@/hooks/useTheme";
import { preferredLang, setPreferredLang } from "@/i18n/preferredLang";
import type { TKey, UiLang } from "@/i18n/strings";
import { useT } from "@/i18n/useT";

const POINTS: { icon: IconName; title: TKey; hint: TKey }[] = [
  { icon: "globe", title: "welcome_live_title", hint: "welcome_live_hint" },
  { icon: "captions", title: "welcome_original_title", hint: "welcome_original_hint" },
  { icon: "message-text", title: "welcome_style_title", hint: "welcome_style_hint" },
];

export default function WelcomeScreen() {
  const [pickerOpen, setPickerOpen] = useState(false);
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const t = useT();
  const styles = useThemedStyles(makeStyles);

  const detected = preferredLang();

  const continueIn = (lang: UiLang) => {
    setPreferredLang(lang);
    setPickerOpen(false);
    router.push("/(auth)/phone");
  };

  return (
    <View style={styles.flex}>
      <ScrollView
        contentContainerStyle={[styles.container, { paddingTop: insets.top + spacing.md }]}
      >
        <StepHeader step="welcome" />
        <LensHero
          mark={<Logo size={tile.hero - spacing.sm} />}
          title={BRAND}
          subtitle={t("welcome_tagline")}
        />

        <View style={styles.points} testID="welcome-points">
          <SettingsGroup>
            {POINTS.map((point) => (
              <SettingsRow
                key={point.title}
                icon={point.icon}
                label={t(point.title)}
                hint={t(point.hint)}
              />
            ))}
          </SettingsGroup>
        </View>

        <View style={styles.actions}>
          <PrimaryButton title={t("action_start")} onPress={() => continueIn(detected)} />
          <PrimaryButton
            variant="secondary"
            title={t("action_have_account")}
            onPress={() => continueIn(detected)}
          />
        </View>

        <Pressable style={styles.tertiary} onPress={() => setPickerOpen(true)} hitSlop={8}>
          <Text style={styles.tertiaryText}>{t("landing_other_language")}</Text>
        </Pressable>
      </ScrollView>

      <ActionSheet
        visible={pickerOpen}
        title={t("reading_language_title")}
        onClose={() => setPickerOpen(false)}
        actions={LANGUAGES.map((lang) => ({
          key: lang.code,
          label: `${lang.flag}  ${lang.native}`,
          onPress: () => continueIn(lang.code),
        }))}
      />
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    flex: { flex: 1, backgroundColor: colors.screen },
    container: { paddingHorizontal: layout.gutter, paddingBottom: spacing.lg, flexGrow: 1 },
    points: { alignSelf: "center", maxWidth: 420, width: "100%" },
    actions: { alignSelf: "center", maxWidth: 420, width: "100%", gap: spacing.sm, marginTop: spacing.md },
    tertiary: { marginTop: spacing.sm, paddingVertical: 8, alignItems: "center" },
    tertiaryText: { fontSize: type.caption, color: colors.textSecondary },
  });
