import { useEffect, useRef } from "react";
import { Animated, Easing, StyleSheet, View } from "react-native";

export function CountdownRing({
  duration,
  size = 18,
  color,
  track,
  testID,
}: {
  duration: number;
  size?: number;
  color: string;
  track: string;
  testID?: string;
}) {
  const progress = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    const run = Animated.timing(progress, {
      toValue: 1,
      duration,
      easing: Easing.linear,
      useNativeDriver: true,
    });
    run.start();
    return () => run.stop();
  }, [duration, progress]);

  const half = size / 2;
  const rightSpin = progress.interpolate({
    inputRange: [0, 0.5, 1],
    outputRange: ["0deg", "180deg", "180deg"],
  });
  const leftSpin = progress.interpolate({
    inputRange: [0, 0.5, 1],
    outputRange: ["0deg", "0deg", "180deg"],
  });

  return (
    <View
      testID={testID}
      style={[
        styles.circle,
        { width: size, height: size, borderRadius: half, backgroundColor: track, direction: "ltr" },
      ]}
    >
      <View style={[styles.clip, { left: 0, width: half, height: size }]}>
        <Animated.View
          style={[styles.wrapper, { left: 0, width: size, height: size, transform: [{ rotate: leftSpin }] }]}
        >
          <View style={[styles.fill, { left: 0, width: half, height: size, backgroundColor: color }]} />
        </Animated.View>
      </View>
      <View style={[styles.clip, { left: half, width: half, height: size }]}>
        <Animated.View
          style={[styles.wrapper, { left: -half, width: size, height: size, transform: [{ rotate: rightSpin }] }]}
        >
          <View style={[styles.fill, { left: half, width: half, height: size, backgroundColor: color }]} />
        </Animated.View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  circle: { overflow: "hidden" },
  clip: { position: "absolute", top: 0, overflow: "hidden" },
  wrapper: { position: "absolute", top: 0 },
  fill: { position: "absolute", top: 0 },
});
