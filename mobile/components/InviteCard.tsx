import { useState } from "react";
import { Pressable, Share, StyleSheet, Text, View } from "react-native";

import { font, radius, spacing, type, type ThemeColors } from "@/constants/theme";
import { useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import { copyText } from "@/services/clipboard";
import { API_BASE_URL } from "@/services/config";

// The server that answers the API also serves the web app, so its address is
// the one link that opens Verba for anyone, with or without the phone app.
export const INVITE_URL = API_BASE_URL;

export function InviteCard() {
  const t = useT();
  const styles = useThemedStyles(makeStyles);
  const [copied, setCopied] = useState(false);

  const invite = async () => {
    const message = t("invite_message").replace("{url}", () => INVITE_URL);
    try {
      await Share.share({ message });
    } catch {
      // A browser without a share sheet: put the invitation on the clipboard
      // and say so, rather than a button that does nothing.
      if (copyText(message)) setCopied(true);
    }
  };

  return (
    <View testID="invite-card" style={styles.card}>
      <View style={styles.text}>
        <Text style={styles.title}>{t("invite_title")}</Text>
        <Text style={styles.hint}>{copied ? t("invite_copied") : t("invite_hint")}</Text>
      </View>
      <Pressable
        testID="invite-button"
        onPress={() => void invite()}
        accessibilityRole="button"
        style={({ pressed }) => [styles.button, pressed && styles.pressed]}
      >
        <Text style={styles.buttonText}>{t("action_invite")}</Text>
      </Pressable>
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    card: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.md,
      marginHorizontal: spacing.md,
      marginBottom: spacing.sm,
      padding: spacing.md,
      borderRadius: radius.card,
      backgroundColor: colors.inverseSurface,
    },
    text: { flex: 1, minWidth: 0, gap: spacing.xs },
    title: { fontSize: type.body, fontFamily: font.extraBold, color: colors.onInverseSurface },
    hint: { fontSize: type.caption, color: colors.onInverseSurface, opacity: 0.8 },
    button: {
      minHeight: 40,
      paddingHorizontal: spacing.md,
      justifyContent: "center",
      borderRadius: radius.pill,
      backgroundColor: colors.lensSky,
    },
    pressed: { opacity: 0.85 },
    buttonText: { fontSize: type.caption, fontFamily: font.extraBold, color: colors.onLens },
  });
