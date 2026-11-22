import { useRouter } from "expo-router";
import { useState } from "react";
import { StyleSheet, Text } from "react-native";

import { GenderCards } from "@/components/GenderCards";
import { OnboardingScreen } from "@/components/OnboardingScreen";
import { PrimaryButton } from "@/components/PrimaryButton";
import { type, type ThemeColors } from "@/constants/theme";
import { useSession, useUpdateProfile } from "@/hooks/useAuth";
import { useGoBack } from "@/hooks/useGoBack";
import { useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import { apiErrorText } from "@/services/api";
import type { Gender } from "@/types/user";

export default function GenderScreen() {
  const { data: user } = useSession();
  const [selected, setSelected] = useState<Gender | null>(user?.gender ?? null);
  const update = useUpdateProfile();
  const router = useRouter();
  const goBack = useGoBack("/(auth)/reading");
  const t = useT();
  const styles = useThemedStyles(makeStyles);
  // Reached from the reading step during sign-up, or straight from the app when
  // an older account never answered it: only the first has a step to go back to.
  const named = !!user?.display_name.trim();

  const onContinue = () => {
    if (!selected) return;
    update.mutate(
      { gender: selected },
      { onSuccess: () => (named ? router.replace("/") : router.push("/(auth)/about")) },
    );
  };

  const errorText = apiErrorText(update.error, t, "error_save_failed");

  return (
    <OnboardingScreen
      step="gender"
      onBack={named ? undefined : goBack}
      title={t("gender_title")}
      subtitle={t("gender_hint")}
      footer={
        <>
          {errorText ? <Text style={styles.error}>{errorText}</Text> : null}
          <PrimaryButton
            title={t("action_next")}
            onPress={onContinue}
            loading={update.isPending}
            disabled={!selected}
          />
        </>
      }
    >
      <GenderCards value={selected} onChange={setSelected} disabled={update.isPending} />
    </OnboardingScreen>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    error: { fontSize: type.caption, color: colors.danger },
  });
