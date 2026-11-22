import { useState } from "react";
import { StyleSheet, Text } from "react-native";

import { LanguageList } from "@/components/LanguageList";
import { OnboardingScreen } from "@/components/OnboardingScreen";
import { PrimaryButton } from "@/components/PrimaryButton";
import { type, type ThemeColors } from "@/constants/theme";
import { useSession, useUpdateProfile } from "@/hooks/useAuth";
import { useGoBack } from "@/hooks/useGoBack";
import { useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import { apiErrorText } from "@/services/api";
import type { ReadingLanguage } from "@/types/user";

// The reading language from Settings: the sign-up list, with Done instead of Next.
export default function LanguageScreen() {
  const { data: user } = useSession();
  const [selected, setSelected] = useState<ReadingLanguage>(
    (user?.reading_language as ReadingLanguage) ?? "en",
  );
  const update = useUpdateProfile();
  const goBack = useGoBack();
  const t = useT();
  const styles = useThemedStyles(makeStyles);

  const onDone = () => update.mutate({ reading_language: selected }, { onSuccess: goBack });

  const errorText = apiErrorText(update.error, t, "error_save_failed");

  return (
    <OnboardingScreen
      onBack={goBack}
      title={t("reading_language_title")}
      subtitle={t("reading_language_subtitle")}
      footer={
        <>
          {errorText ? <Text style={styles.error}>{errorText}</Text> : null}
          <PrimaryButton title={t("action_done")} onPress={onDone} loading={update.isPending} />
        </>
      }
    >
      <LanguageList value={selected} onChange={setSelected} testIDPrefix="language" />
    </OnboardingScreen>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    error: { fontSize: type.caption, color: colors.danger },
  });
