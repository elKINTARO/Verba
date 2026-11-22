import { LinearGradient } from "expo-linear-gradient";
import { StyleSheet, Text, View } from "react-native";

import { bubble, font, radius, spacing, type, welcome } from "@/constants/theme";
import { useT, useUiLang } from "@/i18n/useT";

// The question arrives in German; for a German reader it arrives in French, or
// the demo would show a "translation" identical to its original.
const ORIGINAL: Record<"de" | "fr", string> = {
  de: "Wie war dein Wochenende?",
  fr: "Comment s'est passé ton week-end ?",
};

const ANSWER: Record<"de" | "fr", string> = {
  de: "Super, ich war in den Bergen!",
  fr: "Super, j'étais à la montagne !",
};

const MAX_WIDTH = 280;
const TAG_LINE = 18;

// The welcome screen's picture of the app, on night navy: a message from
// another language with its translation under it, and your answer with the
// language it is delivered in.
export function WelcomeDemo() {
  const t = useT();
  const uiLang = useUiLang();
  const from = uiLang === "de" ? "fr" : "de";

  return (
    <View testID="welcome-demo" style={styles.demo} pointerEvents="none">
      <View style={[styles.bubble, styles.incoming]}>
        <Text style={styles.incomingText}>{ORIGINAL[from]}</Text>
        <View style={styles.line}>
          <View style={styles.tag}>
            <LinearGradient
              colors={[welcome.sky, welcome.sand]}
              start={{ x: 0, y: 0 }}
              end={{ x: 1, y: 1 }}
              style={styles.fill}
            />
            <Text style={styles.tagText}>{uiLang.toUpperCase()}</Text>
          </View>
          <Text style={styles.incomingLine}>{t("welcome_demo_in")}</Text>
        </View>
      </View>

      <View style={[styles.bubble, styles.outgoing]}>
        <LinearGradient
          colors={[welcome.ownFrom, welcome.ownTo]}
          start={{ x: 0, y: 0 }}
          end={{ x: 0.4, y: 1 }}
          style={styles.fill}
        />
        <Text style={styles.outgoingText}>{t("welcome_demo_out")}</Text>
        <View style={styles.line}>
          <View style={[styles.tag, styles.tagNight]}>
            <Text style={[styles.tagText, styles.tagTextNight]}>{from.toUpperCase()}</Text>
          </View>
          <Text style={styles.outgoingLine}>{ANSWER[from]}</Text>
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  demo: { gap: spacing.sm + spacing.xs },
  // Behind the text on web too, where a positioned layer paints over static ones.
  fill: { ...StyleSheet.absoluteFill, zIndex: -1 },
  bubble: {
    maxWidth: MAX_WIDTH,
    borderRadius: bubble.radius,
    paddingHorizontal: bubble.paddingX,
    paddingVertical: bubble.paddingY,
    overflow: "hidden",
    zIndex: 0,
  },
  incoming: {
    alignSelf: "flex-start",
    borderBottomStartRadius: bubble.tail + 2,
    backgroundColor: welcome.glass,
    borderWidth: 1,
    borderColor: welcome.glassBorder,
  },
  outgoing: { alignSelf: "flex-end", borderBottomEndRadius: bubble.tail + 2 },
  incomingText: { fontSize: type.body, fontFamily: font.bold, color: welcome.text },
  outgoingText: { fontSize: type.body, fontFamily: font.extraBold, color: welcome.ownText },
  line: { flexDirection: "row", alignItems: "center", gap: spacing.sm, marginTop: spacing.sm },
  tag: { borderRadius: radius.check, overflow: "hidden", paddingHorizontal: spacing.xs + 2, zIndex: 0 },
  tagNight: { backgroundColor: welcome.background },
  tagText: { fontSize: type.micro, lineHeight: TAG_LINE, fontFamily: font.extraBold, color: welcome.background },
  tagTextNight: { color: welcome.sky },
  incomingLine: { flexShrink: 1, fontSize: type.caption, fontFamily: font.bold, color: welcome.text },
  outgoingLine: { flexShrink: 1, fontSize: type.caption, fontFamily: font.regular, color: welcome.ownSoft },
});
