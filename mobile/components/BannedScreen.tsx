import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Linking, Pressable, StyleSheet, Text, View } from "react-native";

import { PrimaryButton } from "@/components/PrimaryButton";
import { spacing, type, type ThemeColors, font } from "@/constants/theme";
import { forgetSession } from "@/hooks/useAuth";
import { useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import { clearBanned } from "@/services/banned";
import { SUPPORT_EMAIL } from "@/services/config";
import { clearToken } from "@/services/token";

export function BannedScreen() {
  const t = useT();
  const styles = useThemedStyles(makeStyles);
  const queryClient = useQueryClient();
  const email = SUPPORT_EMAIL;

  const [failed, setFailed] = useState(false);

  const leave = async () => {
    try {
      await clearToken();
    } catch {
      setFailed(true);
      return;
    }
    setFailed(false);
    forgetSession(queryClient);
    clearBanned();
  };

  return (
    <View testID="banned-screen" style={styles.screen}>
      <Text style={styles.title}>{t("banned_title")}</Text>
      <Text style={styles.body}>{t("banned_body")}</Text>
      {email ? (
        <Pressable
          testID="banned-contact"
          accessibilityRole="link"
          onPress={() => void Linking.openURL(`mailto:${email}`)}
        >
          <Text style={styles.contact}>{t("banned_contact").replace("{email}", () => email)}</Text>
        </Pressable>
      ) : null}
      {failed ? (
        <Text testID="banned-error" style={styles.error}>
          {t("error_action_failed")}
        </Text>
      ) : null}
      <View style={styles.button}>
        <PrimaryButton title={t("action_logout")} onPress={() => void leave()} />
      </View>
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    screen: {
      flex: 1,
      alignItems: "center",
      justifyContent: "center",
      padding: spacing.lg,
      gap: spacing.md,
      backgroundColor: colors.screen,
    },
    title: { fontSize: type.entry, fontFamily: font.extraBold, color: colors.text, textAlign: "center" },
    body: { fontSize: type.body, color: colors.textSecondary, textAlign: "center" },
    contact: { fontSize: type.body, color: colors.accent, textAlign: "center" },
    error: { fontSize: type.caption, color: colors.danger, textAlign: "center" },
    button: { alignSelf: "stretch", marginTop: spacing.md },
  });
