import { useEffect, useState } from "react";
import { ScrollView, StyleSheet, Text, View } from "react-native";

import { CheckRow } from "@/components/CheckRow";
import { IconHero } from "@/components/IconHero";
import { RadioRow } from "@/components/RadioRow";
import { ScreenTitle } from "@/components/ScreenTitle";
import { SettingsGroup } from "@/components/SettingsGroup";
import { LANGUAGES } from "@/constants/languages";
import { font, layout, spacing, type, type ThemeColors } from "@/constants/theme";
import { useSession, useUpdateProfile } from "@/hooks/useAuth";
import { useThemedStyles } from "@/hooks/useTheme";
import type { TKey } from "@/i18n/strings";
import { useT } from "@/i18n/useT";
import { apiErrorText } from "@/services/api";
import { RTL_LAYOUT } from "@/services/layoutDirection";
import type { ReadingLanguage } from "@/types/user";

export default function UnderstoodLanguagesScreen() {
  const { data: user } = useSession();
  const update = useUpdateProfile();
  const t = useT();
  const styles = useThemedStyles(makeStyles);

  const saved = (user?.understood_languages ?? []) as ReadingLanguage[];
  const [chosen, setChosen] = useState<ReadingLanguage[]>(saved);
  const reading = user?.reading_language;
  useEffect(() => {
    if (update.isError) setChosen(saved);
  }, [update.isError]);
  const toggle = (code: ReadingLanguage) => {
    const next = chosen.includes(code)
      ? chosen.filter((other) => other !== code)
      : [...chosen, code];
    setChosen(next);
    update.mutate({ understood_languages: next });
  };
  const chooseReading = (code: ReadingLanguage) => {
    if (code === reading) return;
    setChosen(chosen.filter((other) => other !== code));
    update.mutate({ reading_language: code });
  };

  const errorText = apiErrorText(update.error, t, "error_save_failed");
  const sectionLabel = (key: TKey) => (
    <Text style={[styles.section, !RTL_LAYOUT && styles.sectionCaps]}>{t(key)}</Text>
  );

  return (
    <View style={styles.screen}>
      <ScreenTitle title={t("understood_languages_title")} back />
      <ScrollView contentContainerStyle={styles.container}>
        <IconHero
          icon="globe"
          title={t("understood_languages_title")}
          subtitle={t("understood_languages_subtitle")}
        />
        {errorText ? <Text style={styles.error}>{errorText}</Text> : null}

        {sectionLabel("understood_languages_main")}
        <View testID="reading-languages">
          <SettingsGroup>
            {LANGUAGES.map((lang) => (
              <RadioRow
                key={lang.code}
                leading={<Text style={styles.flag}>{lang.flag}</Text>}
                label={lang.native}
                selected={lang.code === reading}
                onPress={() => chooseReading(lang.code)}
              />
            ))}
          </SettingsGroup>
        </View>

        {sectionLabel("understood_languages_also")}
        <View testID="understood-languages">
          <SettingsGroup>
            {LANGUAGES.filter((lang) => lang.code !== reading).map((lang) => (
              <CheckRow
                key={lang.code}
                leading={<Text style={styles.flag}>{lang.flag}</Text>}
                label={lang.native}
                checked={chosen.includes(lang.code)}
                onPress={() => toggle(lang.code)}
              />
            ))}
          </SettingsGroup>
        </View>
      </ScrollView>
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    screen: { flex: 1, backgroundColor: colors.screen },
    container: { paddingHorizontal: layout.gutter, paddingBottom: spacing.xl, gap: spacing.sm },
    section: {
      fontSize: type.micro,
      fontFamily: font.extraBold,
      color: colors.textMuted,
      paddingHorizontal: spacing.xs,
      marginTop: spacing.sm,
    },
    sectionCaps: { letterSpacing: 1.1, textTransform: "uppercase" },
    flag: { fontSize: type.body },
    error: { fontSize: type.caption, color: colors.danger },
  });
