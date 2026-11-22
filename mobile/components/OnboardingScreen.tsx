import type { ReactNode } from "react";
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { OnboardingBackdrop } from "@/components/OnboardingBackdrop";
import { StepHeader } from "@/components/StepHeader";
import type { OnboardingStep } from "@/components/StepDots";
import { font, layout, spacing, type, type ThemeColors } from "@/constants/theme";
import { useThemedStyles } from "@/hooks/useTheme";

type Props = {
  step?: OnboardingStep;
  onBack?: () => void;
  title: string;
  subtitle?: ReactNode;
  children: ReactNode;
  // Pinned under the scrolling part, so the main action is always in reach and
  // rides up with the keyboard.
  footer: ReactNode;
};

// One sign-up step: back arrow and progress on top, a big title against the
// start edge, the step's own content, and its button at the bottom.
export function OnboardingScreen({ step, onBack, title, subtitle, children, footer }: Props) {
  const insets = useSafeAreaInsets();
  const styles = useThemedStyles(makeStyles);

  return (
    <KeyboardAvoidingView
      style={styles.flex}
      behavior={Platform.OS === "ios" ? "padding" : "height"}
    >
      <OnboardingBackdrop />
      <View style={[styles.column, { paddingTop: insets.top + spacing.sm }]}>
        <StepHeader step={step} onBack={onBack} />
        <ScrollView
          style={styles.flex}
          contentContainerStyle={styles.body}
          keyboardShouldPersistTaps="handled"
        >
          <Text accessibilityRole="header" style={styles.title}>
            {title}
          </Text>
          {subtitle ? (
            <Text testID="onboarding-subtitle" style={styles.subtitle}>
              {subtitle}
            </Text>
          ) : null}
          {children}
        </ScrollView>
        <View style={[styles.footer, { paddingBottom: insets.bottom + spacing.lg }]}>{footer}</View>
      </View>
    </KeyboardAvoidingView>
  );
}

const TITLE_LINE = 38;
const SUBTITLE_LINE = 23;

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    flex: { flex: 1, backgroundColor: "transparent" },
    column: {
      flex: 1,
      width: "100%",
      maxWidth: 480,
      alignSelf: "center",
      backgroundColor: "transparent",
    },
    body: { paddingHorizontal: spacing.lg, paddingTop: spacing.lg, paddingBottom: spacing.md },
    title: {
      fontSize: type.display,
      lineHeight: TITLE_LINE,
      fontFamily: font.extraBold,
      letterSpacing: -1,
      color: colors.text,
    },
    subtitle: {
      fontSize: type.body,
      lineHeight: SUBTITLE_LINE,
      fontFamily: font.regular,
      color: colors.textSecondary,
      marginTop: spacing.sm + spacing.xs,
      marginBottom: layout.gutter,
    },
    footer: { paddingHorizontal: spacing.lg, paddingTop: spacing.sm, gap: spacing.sm + spacing.xs },
  });
