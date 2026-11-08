import * as Haptics from "expo-haptics";
import { Platform } from "react-native";

export function feelHold(): void {
  if (Platform.OS === "web") return;
  Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium).catch(() => {});
}

export function feelPick(): void {
  if (Platform.OS === "web") return;
  Haptics.selectionAsync().catch(() => {});
}
