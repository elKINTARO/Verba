import { useRouter } from "expo-router";
import { useState } from "react";
import { ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { GenderPicker } from "@/components/GenderPicker";
import { IconHero } from "@/components/IconHero";
import { PrimaryButton } from "@/components/PrimaryButton";
import { StepHeader } from "@/components/StepHeader";
import { layout, spacing, type, type ThemeColors } from "@/constants/theme";
import { useSession, useUpdateProfile } from "@/hooks/useAuth";
import { useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import { apiErrorText } from "@/services/api";
import type { Gender } from "@/types/user";

export default function GenderScreen() {
  const { data: user } = useSession();
  const [selected, setSelected] = useState<Gender | null>(user?.gender ?? null);
  const update = useUpdateProfile();
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const t = useT();
  const styles = useThemedStyles(makeStyles);

  const onContinue = () => {
    if (!selected) return;
    update.mutate(
      { gender: selected },
      {
        onSuccess: () => router.replace("/"),
      },
    );
  };

  const errorText = apiErrorText(update.error, t, "error_save_failed");

  return (
    <View style={styles.flex}>
      <ScrollView
        contentContainerStyle={[styles.container, { paddingTop: insets.top + spacing.md }]}
      >
        <StepHeader step="gender" />
        <IconHero align="start" icon="address-book" title={t("gender_title")} subtitle={t("gender_hint")} />
        <GenderPicker value={selected} onChange={setSelected} disabled={update.isPending} />
        {errorText ? <Text style={styles.error}>{errorText}</Text> : null}
        <View style={styles.submit}>
          <PrimaryButton
            title={t("action_continue")}
            onPress={onContinue}
            loading={update.isPending}
            disabled={!selected}
          />
        </View>
      </ScrollView>
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    flex: { flex: 1, backgroundColor: colors.screen },
    container: { paddingHorizontal: layout.gutter, paddingBottom: spacing.lg, flexGrow: 1 },
    error: { fontSize: type.caption, color: colors.danger, marginTop: spacing.sm },
    submit: { marginTop: spacing.lg },
  });
