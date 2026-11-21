import { Pressable, StyleSheet, View } from "react-native";

import { Icon } from "@/components/Icon";
import { StepDots, type OnboardingStep } from "@/components/StepDots";
import { useT } from "@/i18n/useT";
import { spacing, tile } from "@/constants/theme";
import { MIRROR_ICONS } from "@/services/layoutDirection";

type Props = { step: OnboardingStep; onBack?: () => void };

export function StepHeader({ step, onBack }: Props) {
  const t = useT();
  return (
    <View style={styles.bar}>
      <View style={styles.side}>
        {onBack ? (
          <Pressable
            onPress={onBack}
            hitSlop={8}
            accessibilityRole="button"
            accessibilityLabel={t("action_back")}
            testID="step-back"
            style={styles.side}
          >
            <Icon name="back" size={24} mirror={MIRROR_ICONS} />
          </Pressable>
        ) : null}
      </View>
      <StepDots step={step} />
      <View style={styles.side} />
    </View>
  );
}

const styles = StyleSheet.create({
  bar: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginBottom: spacing.lg },
  side: { width: tile.row, height: spacing.lg, justifyContent: "center" },
});
