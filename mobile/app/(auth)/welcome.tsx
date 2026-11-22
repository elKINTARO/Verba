import { LinearGradient } from "expo-linear-gradient";
import { useRouter } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import Svg, { Defs, RadialGradient, Rect, Stop } from "react-native-svg";

import { ActionSheet } from "@/components/ActionSheet";
import { BRAND, Logo } from "@/components/Logo";
import { PrimaryButton } from "@/components/PrimaryButton";
import { WelcomeDemo } from "@/components/WelcomeDemo";
import { LANGUAGES } from "@/constants/languages";
import { font, spacing, type, welcome } from "@/constants/theme";
import { preferredLang, setPreferredLang } from "@/i18n/preferredLang";
import type { UiLang } from "@/i18n/strings";
import { useT } from "@/i18n/useT";

const LOGO = 56;
const LIGHT = 330;
const STAGE = 390;
const STAGE_HEIGHT = 520;
const HEADLINE_LINE = 42;
const SUBTITLE_LINE = 23;
const SMALL_LINE = 18;

// The first screen, night navy in either theme. Two soft lights meet behind the
// logo, the way two languages meet in the app; under them, the app at work.
export default function WelcomeScreen() {
  const [pickerOpen, setPickerOpen] = useState(false);
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const t = useT();

  const continueIn = (lang: UiLang) => {
    setPreferredLang(lang);
    setPickerOpen(false);
    router.push("/(auth)/phone");
  };

  return (
    <View style={styles.screen}>
      <StatusBar style="light" />
      <Lights />
      <ScrollView contentContainerStyle={styles.scroll}>
        <View
          testID="welcome-column"
          style={[
            styles.content,
            {
              paddingTop: insets.top + spacing.xxl,
              paddingBottom: insets.bottom + spacing.lg,
            },
          ]}
        >
          <View style={styles.brand}>
            <Logo size={LOGO} night />
            <Text style={styles.brandName}>{BRAND}</Text>
          </View>

          <View style={styles.demo}>
            <WelcomeDemo />
          </View>

          <View style={styles.spacer} />

          <Text accessibilityRole="header" style={styles.headline}>
            {t("welcome_tagline")}
          </Text>
          <Text style={styles.subtitle}>{t("welcome_subtitle")}</Text>

          <View style={styles.actions}>
            <PrimaryButton
              variant="lens"
              title={t("action_continue_phone")}
              onPress={() => continueIn(preferredLang())}
              testID="welcome-continue"
            />
            <Text style={styles.terms}>{t("terms_notice")}</Text>
            <Pressable
              style={styles.other}
              onPress={() => setPickerOpen(true)}
              hitSlop={8}
              accessibilityRole="button"
            >
              <Text style={styles.otherText}>
                {t("landing_other_language")}
              </Text>
            </Pressable>
          </View>
        </View>
      </ScrollView>

      <ActionSheet
        visible={pickerOpen}
        title={t("reading_language_title")}
        onClose={() => setPickerOpen(false)}
        actions={LANGUAGES.map((lang) => ({
          key: lang.code,
          label: `${lang.flag}  ${lang.native}`,
          onPress: () => continueIn(lang.code),
        }))}
      />
    </View>
  );
}

// Sky from the start side, sand overlapping it, both fading into the navy below.
function Lights() {
  return (
    <View
      style={styles.lights}
      pointerEvents="none"
      accessibilityElementsHidden
    >
      <View style={styles.stage}>
        <Svg width={LIGHT} height={LIGHT} style={styles.sky}>
          <Defs>
            <RadialGradient id="welcome-sky" cx="50%" cy="50%" r="50%">
              <Stop offset="0" stopColor={welcome.sky} />
              <Stop offset="0.35" stopColor={welcome.sky} stopOpacity={0.55} />
              <Stop offset="0.7" stopColor={welcome.sky} stopOpacity={0.15} />
              <Stop offset="1" stopColor={welcome.sky} stopOpacity={0} />
            </RadialGradient>
          </Defs>
          <Rect width="100%" height="100%" fill="url(#welcome-sky)" />
        </Svg>
        <Svg width={LIGHT} height={LIGHT} style={styles.sand}>
          <Defs>
            <RadialGradient id="welcome-sand" cx="50%" cy="50%" r="50%">
              <Stop offset="0" stopColor={welcome.sand} stopOpacity={0.9} />
              <Stop offset="0.35" stopColor={welcome.sand} stopOpacity={0.45} />
              <Stop offset="0.7" stopColor={welcome.sand} stopOpacity={0.12} />
              <Stop offset="1" stopColor={welcome.sand} stopOpacity={0} />
            </RadialGradient>
          </Defs>
          <Rect width="100%" height="100%" fill="url(#welcome-sand)" />
        </Svg>
      </View>
      {/* Across the whole width, so the lights fade out evenly on wide screens too. */}
      <LinearGradient
        colors={[welcome.fadeFrom, welcome.background]}
        locations={[0.4, 1]}
        style={styles.fade}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: welcome.background, overflow: "hidden" },
  lights: { ...StyleSheet.absoluteFill, alignItems: "center" },
  // The mockup's 390pt frame, kept centred on wider screens.
  stage: { width: STAGE, height: STAGE_HEIGHT },
  sky: { position: "absolute", top: 70, start: -90 },
  sand: { position: "absolute", top: 110, start: 110 },
  fade: {
    position: "absolute",
    top: 0,
    start: 0,
    end: 0,
    height: STAGE_HEIGHT,
  },
  scroll: { flexGrow: 1 },
  content: {
    flexGrow: 1,
    width: "100%",
    maxWidth: 480,
    alignSelf: "center",
    paddingHorizontal: spacing.lg + spacing.xs,
  },
  brand: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.sm + spacing.xs,
  },
  brandName: {
    fontSize: type.screen,
    fontFamily: font.extraBold,
    letterSpacing: -0.8,
    color: welcome.text,
  },
  demo: { marginTop: spacing.xxl },
  spacer: { flexGrow: 1, minHeight: spacing.xl },
  headline: {
    fontSize: type.hero,
    lineHeight: HEADLINE_LINE,
    fontFamily: font.extraBold,
    letterSpacing: -1,
    color: welcome.text,
  },
  subtitle: {
    fontSize: type.body,
    lineHeight: SUBTITLE_LINE,
    fontFamily: font.regular,
    color: welcome.soft,
    marginTop: spacing.sm + spacing.xs,
  },
  actions: { gap: spacing.sm + spacing.xs, marginTop: spacing.lg },
  terms: {
    fontSize: type.micro,
    lineHeight: SMALL_LINE,
    fontFamily: font.regular,
    color: welcome.muted,
    textAlign: "center",
  },
  other: { alignSelf: "center" },
  otherText: {
    fontSize: type.caption,
    fontFamily: font.bold,
    color: welcome.sky,
  },
});
