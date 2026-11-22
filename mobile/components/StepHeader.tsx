import { Pressable, StyleSheet, View } from "react-native";

import { Icon } from "@/components/Icon";
import { StepDots, type OnboardingStep } from "@/components/StepDots";
import { useT } from "@/i18n/useT";
import { control, spacing } from "@/constants/theme";
import { MIRROR_ICONS } from "@/services/layoutDirection";

type Props = { step?: OnboardingStep; onBack?: () => void };

// Back arrow at the start, how far along the sign-up is at the end.
export function StepHeader({ step, onBack }: Props) {
  const t = useT();
  return (
    <View style={styles.bar}>
      {onBack ? (
        <Pressable
          onPress={onBack}
          hitSlop={8}
          accessibilityRole="button"
          accessibilityLabel={t("action_back")}
          testID="step-back"
          style={styles.back}
        >
          <Icon name="back" size={24} mirror={MIRROR_ICONS} />
        </Pressable>
      ) : (
        <View style={styles.back} />
      )}
      {step ? <StepDots step={step} /> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  bar: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingStart: spacing.sm,
    paddingEnd: spacing.lg,
  },
  back: { width: control.height, height: control.height, alignItems: "center", justifyContent: "center" },
});
