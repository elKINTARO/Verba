import { useEffect, useRef } from "react";
import {
  Animated,
  Modal,
  Pressable,
  StyleSheet,
  Text,
  View,
  useWindowDimensions,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Icon } from "@/components/Icon";
import { MIRROR_ICONS } from "@/services/layoutDirection";
import type { IconName } from "@/constants/icons.generated";
import { QUICK_REACTION, REACTIONS } from "@/constants/reactions";
import { quickToggle } from "@/hooks/useReactions";
import { bubble, overlay, spacing, type, type ThemeColors } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";

export type BubbleRect = { x: number; y: number; width: number; height: number };

export type MessageAction = {
  key: string;
  icon: IconName;
  label: string;
  destructive?: boolean;
  onPress: () => void;
};

const EMOJI_BAR_HEIGHT = 48;
const ICON_BAR_HEIGHT = 46;
const GAP = 10;
const EDGE = spacing.md;
const RISE_MS = 160;
const RING = bubble.radius;

export function MessageActions({
  visible,
  rect,
  own = false,
  actions,
  chosen,
  onReact,
  onClose,
}: {
  visible: boolean;
  rect: BubbleRect | null;
  own?: boolean;
  actions: MessageAction[];
  chosen: string | null;
  onReact: (emoji: string | null) => void;
  onClose: () => void;
}) {
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  const { width: screenWidth, height: screenHeight } = useWindowDimensions();
  const insets = useSafeAreaInsets();
  const rise = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    if (!visible) {
      rise.setValue(0);
      return;
    }
    const grow = Animated.timing(rise, { toValue: 1, duration: RISE_MS, useNativeDriver: true });
    grow.start();
    return () => grow.stop();
  }, [visible, rise]);

  const emojiTop = rect
    ? Math.max(insets.top + EDGE, rect.y - GAP - EMOJI_BAR_HEIGHT)
    : screenHeight / 2 - EMOJI_BAR_HEIGHT - GAP;
  const iconsTop = rect
    ? Math.min(
        screenHeight - insets.bottom - EDGE - ICON_BAR_HEIGHT,
        rect.y + rect.height + GAP,
      )
    : screenHeight / 2 + GAP;
  const align = rect ? sideOf(rect.x + rect.width / 2, screenWidth) : ("center" as const);
  const appear = {
    opacity: rise,
    transform: [{ scale: rise.interpolate({ inputRange: [0, 1], outputRange: [0.85, 1] }) }],
  };

  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onClose}>
      <Pressable style={styles.fill} onPress={onClose} testID="actions-backdrop">
        {rect ? (
          <>
            <View style={[styles.dim, { top: 0, start: 0, end: 0, height: Math.max(rect.y, 0) }]} />
            <View
              style={[styles.dim, { top: rect.y + rect.height, start: 0, end: 0, bottom: 0 }]}
            />
            <View
              style={[
                styles.dim,
                { top: rect.y, start: 0, width: Math.max(rect.x, 0), height: rect.height },
              ]}
            />
            <View
              style={[
                styles.dim,
                { top: rect.y, start: rect.x + rect.width, end: 0, height: rect.height },
              ]}
            />
            {bubbleCorners(rect, own).map((corner) => (
              <View
                key={corner.key}
                testID={`actions-corner-${corner.key}`}
                pointerEvents="none"
                style={[styles.corner, corner.patch]}
              >
                <View style={[styles.cornerRing, corner.ring]} />
              </View>
            ))}
          </>
        ) : (
          <View style={[styles.dim, StyleSheet.absoluteFill]} />
        )}

        {rect ? (
          <Pressable
            testID="quick-react"
            accessibilityRole="button"
            accessibilityLabel={QUICK_REACTION}
            onPress={() => onReact(quickToggle(chosen))}
            style={{
              position: "absolute",
              top: rect.y,
              start: rect.x,
              width: rect.width,
              height: rect.height,
            }}
          />
        ) : null}

        <Animated.View
          testID="reaction-bar"
          pointerEvents="box-none"
          style={[styles.layer, { top: emojiTop, alignItems: align }, appear]}
        >
          <View style={[styles.bar, styles.emojiBar]}>
            {REACTIONS.map((emoji) => (
              <Pressable
                key={emoji}
                testID={`react-${emoji}`}
                onPress={() => onReact(emoji === chosen ? null : emoji)}
                hitSlop={4}
                accessibilityRole="button"
                accessibilityLabel={emoji}
                style={[styles.emojiSlot, emoji === chosen && styles.emojiChosen]}
              >
                <Text style={styles.emoji}>{emoji}</Text>
              </Pressable>
            ))}
          </View>
        </Animated.View>

        <Animated.View
          testID="message-action-bar"
          pointerEvents="box-none"
          style={[styles.layer, { top: iconsTop, alignItems: align }, appear]}
        >
          <View style={[styles.bar, styles.iconBar]}>
            {actions.map((action) => (
              <Pressable
                key={action.key}
                testID={`action-${action.key}`}
                onPress={action.onPress}
                hitSlop={4}
                accessibilityRole="button"
                accessibilityLabel={action.label}
                style={styles.iconSlot}
              >
                <Icon
                  name={action.icon}
                  mirror={action.icon === "reply" && MIRROR_ICONS}
                  size={20}
                  color={action.destructive ? colors.danger : colors.text}
                />
                <Text style={[styles.iconLabel, action.destructive && styles.destructive]}>
                  {action.label}
                </Text>
              </Pressable>
            ))}
          </View>
        </Animated.View>
      </Pressable>
    </Modal>
  );
}

function bubbleCorners(rect: BubbleRect, own: boolean) {
  const { x, y, width, height } = rect;
  const corners = [
    { key: "top-left", r: bubble.radius, start: x, top: y, cx: 1, cy: 1 },
    { key: "top-right", r: bubble.radius, start: x + width, top: y, cx: 0, cy: 1 },
    {
      key: "bottom-left",
      r: own ? bubble.radius : bubble.tail,
      start: x,
      top: y + height,
      cx: 1,
      cy: 0,
    },
    {
      key: "bottom-right",
      r: own ? bubble.tail : bubble.radius,
      start: x + width,
      top: y + height,
      cx: 0,
      cy: 0,
    },
  ];
  return corners.map(({ key, r, start, top, cx, cy }) => {
    const outer = r + RING;
    return {
      key,
      patch: { start: start - r * (1 - cx), top: top - r * (1 - cy), width: r, height: r },
      ring: {
        start: cx * r - outer,
        top: cy * r - outer,
        width: 2 * outer,
        height: 2 * outer,
        borderRadius: outer,
      },
    };
  });
}

function sideOf(centre: number, screenWidth: number) {
  const third = screenWidth / 3;
  if (centre < third) return "flex-start" as const;
  if (centre > screenWidth - third) return "flex-end" as const;
  return "center" as const;
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    fill: { flex: 1 },
    dim: { position: "absolute", backgroundColor: overlay.menu },
    corner: { position: "absolute", overflow: "hidden" },
    cornerRing: { position: "absolute", borderWidth: RING, borderColor: overlay.menu },
    layer: { position: "absolute", start: EDGE, end: EDGE },
    bar: {
      flexDirection: "row",
      alignItems: "center",
      backgroundColor: colors.surface,
      borderRadius: 24,
      paddingHorizontal: 4,
      shadowColor: "#000",
      shadowOpacity: 0.18,
      shadowRadius: 12,
      shadowOffset: { width: 0, height: 4 },
      elevation: 6,
    },
    emojiBar: { height: EMOJI_BAR_HEIGHT },
    iconBar: { height: ICON_BAR_HEIGHT },
    emojiSlot: {
      width: 40,
      height: 40,
      borderRadius: 20,
      alignItems: "center",
      justifyContent: "center",
    },
    emojiChosen: { backgroundColor: colors.field },
    emoji: { fontSize: type.entry, lineHeight: 30 },
    iconSlot: { paddingHorizontal: 14, alignItems: "center", justifyContent: "center", gap: 2 },
    iconLabel: { fontSize: type.micro, color: colors.textSecondary },
    destructive: { color: colors.danger },
  });
