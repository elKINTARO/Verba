import { useEffect, useState } from "react";
import { ScrollView, StyleSheet, Text, View } from "react-native";

import { IconHero } from "@/components/IconHero";
import { PrimaryButton } from "@/components/PrimaryButton";
import { ScreenTitle } from "@/components/ScreenTitle";
import type { IconName } from "@/constants/icons.generated";
import { layout, spacing, type, type ThemeColors } from "@/constants/theme";
import { useGoBack } from "@/hooks/useGoBack";
import { useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import { apiErrorText } from "@/services/api";

type Props = {
  icon: IconName;
  heading: string;
  question: string;
  note: string;
  actionLabel: string;
  pending: boolean;
  error: unknown;
  onConfirm: () => void;
  tone?: "default" | "danger";
};

export function AccountActionScreen({
  icon,
  heading,
  question,
  note,
  actionLabel,
  pending,
  error,
  onConfirm,
  tone = "default",
}: Props) {
  const t = useT();
  const goBack = useGoBack();
  const styles = useThemedStyles(makeStyles);
  const errorText = apiErrorText(error, t, "error_action_failed");
  const [started, setStarted] = useState(false);
  useEffect(() => {
    if (error) setStarted(false);
  }, [error]);
  const confirm = () => {
    if (started) return;
    setStarted(true);
    onConfirm();
  };
  const busy = started || pending;

  return (
    <View style={styles.screen}>
      <ScreenTitle title={heading} back />
      <ScrollView contentContainerStyle={styles.container}>
        <IconHero icon={icon} tone={tone} title={question} subtitle={note} />
        {errorText ? (
          <Text testID="account-action-error" style={styles.error}>
            {errorText}
          </Text>
        ) : null}
        <PrimaryButton title={actionLabel} variant="danger" onPress={confirm} loading={busy} />
        <PrimaryButton title={t("action_cancel")} variant="secondary" onPress={goBack} disabled={busy} />
      </ScrollView>
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    screen: { flex: 1, backgroundColor: colors.screen },
    container: { paddingHorizontal: layout.gutter, paddingBottom: layout.gutter, gap: spacing.sm },
    error: { fontSize: type.caption, color: colors.danger, textAlign: "center" },
  });
