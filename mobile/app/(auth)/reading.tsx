import { useRouter } from "expo-router";
import { useState } from "react";
import { StyleSheet, Text } from "react-native";

import { LanguageList } from "@/components/LanguageList";
import { OnboardingScreen } from "@/components/OnboardingScreen";
import { PrimaryButton } from "@/components/PrimaryButton";
import { type, type ThemeColors } from "@/constants/theme";
import { useSession, useUpdateProfile } from "@/hooks/useAuth";
import { useThemedStyles } from "@/hooks/useTheme";
import { preferredLang } from "@/i18n/preferredLang";
import { useT } from "@/i18n/useT";
import { apiErrorText } from "@/services/api";
import type { ReadingLanguage } from "@/types/user";

// The sign-up step right after the code: which language every message arrives
// in. Starts on the language chosen on the welcome screen.
export default function ReadingScreen() {
  const { data: user } = useSession();
  const [reading, setReading] = useState<ReadingLanguage>(
    (user?.reading_language as ReadingLanguage | undefined) ?? preferredLang(),
  );
  const update = useUpdateProfile();
  const router = useRouter();
  const t = useT();
  const styles = useThemedStyles(makeStyles);

  const onContinue = () =>
    update.mutate({ reading_language: reading }, { onSuccess: () => router.push("/(auth)/gender") });

  const errorText = apiErrorText(update.error, t, "error_save_failed");

  return (
    <OnboardingScreen
      step="reading"
      title={t("reading_language_title")}
      subtitle={t("reading_language_subtitle")}
      footer={
        <>
          {errorText ? <Text style={styles.error}>{errorText}</Text> : null}
          <PrimaryButton title={t("action_next")} onPress={onContinue} loading={update.isPending} />
        </>
      }
    >
      <LanguageList value={reading} onChange={setReading} />
    </OnboardingScreen>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    error: { fontSize: type.caption, color: colors.danger },
  });
