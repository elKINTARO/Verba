import { StyleSheet, View } from "react-native";

import { radius, stepDots, type ThemeColors } from "@/constants/theme";
import { useThemedStyles } from "@/hooks/useTheme";

export const ONBOARDING_STEPS = ["welcome", "phone", "verify", "about", "gender"] as const;

export type OnboardingStep = (typeof ONBOARDING_STEPS)[number];

export function StepDots({ step }: { step: OnboardingStep }) {
  const styles = useThemedStyles(makeStyles);
  const current = ONBOARDING_STEPS.indexOf(step);
  return (
    <View
      style={styles.row}
      accessible
      accessibilityRole="progressbar"
      accessibilityValue={{ min: 1, max: ONBOARDING_STEPS.length, now: current + 1 }}
    >
      {ONBOARDING_STEPS.map((name, index) => (
        <View
          key={name}
          testID={`step-dot-${name}`}
          style={[
            styles.dot,
            index <= current && styles.reached,
            index === current && styles.current,
          ]}
        />
      ))}
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    row: { flexDirection: "row", alignItems: "center", gap: stepDots.gap, direction: "ltr" },
    dot: {
      width: stepDots.size,
      height: stepDots.size,
      borderRadius: radius.pill,
      backgroundColor: colors.border,
    },
    reached: { backgroundColor: colors.accent },
    current: { width: stepDots.active },
  });
