import { StyleSheet, View } from "react-native";
import Svg, { Defs, RadialGradient, Rect, Stop } from "react-native-svg";

import { useTheme } from "@/hooks/useTheme";

// Two soft lights behind every sign-up step: sky from the top end corner, sand
// from the bottom start one. The same pair as the logo's two bubbles.
export function OnboardingBackdrop() {
  const { colors } = useTheme();
  return (
    <View
      testID="onboarding-backdrop"
      style={StyleSheet.absoluteFill}
      pointerEvents="none"
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
    >
      <Svg width="100%" height="100%" preserveAspectRatio="none">
        <Defs>
          <RadialGradient
            id="backdrop-sky"
            cx="100%"
            cy="0%"
            rx="110%"
            ry="45%"
          >
            <Stop offset="0" stopColor={colors.backdropSky} />
            <Stop
              offset="0.65"
              stopColor={colors.backdropSky}
              stopOpacity={0}
            />
          </RadialGradient>
          <RadialGradient
            id="backdrop-sand"
            cx="0%"
            cy="100%"
            rx="100%"
            ry="40%"
          >
            <Stop offset="0" stopColor={colors.backdropSand} />
            <Stop
              offset="0.65"
              stopColor={colors.backdropSand}
              stopOpacity={0}
            />
          </RadialGradient>
        </Defs>
        <Rect width="100%" height="100%" fill="url(#backdrop-sky)" />
        <Rect width="100%" height="100%" fill="url(#backdrop-sand)" />
      </Svg>
    </View>
  );
}
