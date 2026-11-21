import { useEffect, useRef } from "react";
import { AccessibilityInfo, Animated, Easing, StyleSheet, View } from "react-native";

import { spacing, type ThemeColors } from "@/constants/theme";
import { useThemedStyles } from "@/hooks/useTheme";

const DOTS = 3;
const DOT = 6;
const RISE = 4;
const STEP_MS = 160;
const BEAT_MS = 360;

// Three dots that hop one after another, the way a chat shows someone typing.
// Here it says the translation is being redone for the words just typed.
export function TypingDots({ testID }: { testID?: string }) {
  const styles = useThemedStyles(makeStyles);
  const values = useRef(Array.from({ length: DOTS }, () => new Animated.Value(0))).current;

  useEffect(() => {
    let loop: Animated.CompositeAnimation | null = null;
    let cancelled = false;
    AccessibilityInfo.isReduceMotionEnabled()
      .catch(() => false)
      .then((reduce) => {
        if (cancelled || reduce) return;
        loop = Animated.loop(
          Animated.stagger(
            STEP_MS,
            values.map((value) =>
              Animated.sequence([
                Animated.timing(value, {
                  toValue: 1,
                  duration: BEAT_MS / 2,
                  easing: Easing.out(Easing.quad),
                  useNativeDriver: true,
                }),
                Animated.timing(value, {
                  toValue: 0,
                  duration: BEAT_MS / 2,
                  easing: Easing.in(Easing.quad),
                  useNativeDriver: true,
                }),
              ]),
            ),
          ),
        );
        loop.start();
      });
    return () => {
      cancelled = true;
      loop?.stop();
    };
  }, [values]);

  return (
    <View testID={testID} style={styles.row} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      {values.map((value, index) => (
        <Animated.View
          key={index}
          style={[
            styles.dot,
            {
              opacity: value.interpolate({ inputRange: [0, 1], outputRange: [0.45, 1] }),
              transform: [
                { translateY: value.interpolate({ inputRange: [0, 1], outputRange: [0, -RISE] }) },
              ],
            },
          ]}
        />
      ))}
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    row: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.xs,
      height: spacing.md + spacing.xs,
      paddingTop: RISE,
    },
    dot: { width: DOT, height: DOT, borderRadius: DOT / 2, backgroundColor: colors.textSecondary },
  });
