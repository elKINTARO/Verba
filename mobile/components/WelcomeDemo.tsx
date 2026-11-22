import { StyleSheet, View } from "react-native";

import { MessageBubble } from "@/components/MessageBubble";
import { spacing } from "@/constants/theme";
import { useT, useUiLang } from "@/i18n/useT";

// A fixed hour, so the demo reads the same on every screen and in every test.
const SHOWN_AT = "2026-05-16T10:24:00.000Z";

// The question arrives in German; for a German reader it arrives in French, or
// the demo would show a "translation" identical to its original.
const ORIGINAL: Record<"de" | "fr", string> = {
  de: "Wie war dein Wochenende?",
  fr: "Comment s'est passé ton week-end ?",
};

// The welcome screen's picture of the app: a message from another language,
// read in yours with the original on the strip under it, and your answer,
// marked with the language it is delivered in. Drawn by the chat's own bubble,
// so it is exactly what the app looks like.
export function WelcomeDemo() {
  const t = useT();
  const uiLang = useUiLang();
  const from = uiLang === "de" ? "fr" : "de";

  return (
    <View testID="welcome-demo" style={styles.demo} pointerEvents="none">
      <MessageBubble
        text={ORIGINAL[from]}
        translatedText={t("welcome_demo_in")}
        sourceLang={from}
        createdAt={SHOWN_AT}
        own={false}
      />
      <MessageBubble
        text={t("welcome_demo_out")}
        sourceLang={uiLang}
        targetLang={from}
        createdAt={SHOWN_AT}
        own
        read
      />
    </View>
  );
}

const styles = StyleSheet.create({
  demo: {
    alignSelf: "center",
    maxWidth: 420,
    width: "100%",
    gap: spacing.xs,
    marginBottom: spacing.md,
  },
});
