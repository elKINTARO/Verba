import { LinearGradient } from "expo-linear-gradient";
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
import { bubble, font, overlay, radius, spacing, type, type ThemeColors } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";

export type BubbleRect = { x: number; y: number; width: number; height: number };

export type MessageAction = {
  key: string;
  icon: IconName;
  label: string;
  destructive?: boolean;
  onPress: () => void;
};

const EMOJI = 44;
const EMOJI_BAR_HEIGHT = EMOJI + 2 * spacing.sm;
const ROW_HEIGHT = 52;
const LIST_MAX_WIDTH = 380;
const GAP = 12;
const EDGE = spacing.sm + spacing.xs;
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
  const listTop = placeList({
    rect,
    emojiTop,
    listHeight: actions.length * ROW_HEIGHT,
    top: insets.top + EDGE,
    bottom: screenHeight - insets.bottom - EDGE,
  });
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
          <View style={styles.emojiBar}>
            {REACTIONS.map((emoji) => (
              <Pressable
                key={emoji}
                testID={`react-${emoji}`}
                onPress={() => onReact(emoji === chosen ? null : emoji)}
                hitSlop={2}
                accessibilityRole="button"
                accessibilityLabel={emoji}
                accessibilityState={{ selected: emoji === chosen }}
                style={styles.emojiSlot}
              >
                <LinearGradient
                  colors={
                    emoji === chosen
                      ? [colors.lensSky, colors.lensSand]
                      : [colors.chip, colors.field]
                  }
                  start={{ x: 0, y: 0 }}
                  end={{ x: 1, y: 1 }}
                  style={styles.wash}
                />
                <Text style={styles.emoji}>{emoji}</Text>
              </Pressable>
            ))}
          </View>
        </Animated.View>

        <Animated.View
          testID="message-action-bar"
          pointerEvents="box-none"
          style={[styles.layer, { top: listTop, alignItems: rect ? align : "center" }, appear]}
        >
          <View style={styles.list} accessibilityRole="menu">
            {actions.map((action) => (
              <Pressable
                key={action.key}
                testID={`action-${action.key}`}
                onPress={action.onPress}
                accessibilityRole="menuitem"
                accessibilityLabel={action.label}
                style={styles.row}
              >
                {({ pressed, hovered }: { pressed: boolean; hovered?: boolean }) => (
                  <>
                    {pressed || hovered ? (
                      <LinearGradient
                        colors={[colors.selectFrom, colors.selectTo]}
                        start={{ x: 0, y: 0 }}
                        end={{ x: 1, y: 0 }}
                        style={styles.wash}
                      />
                    ) : null}
                    <Icon
                      name={action.icon}
                      mirror={action.icon === "reply" && MIRROR_ICONS}
                      size={22}
                      color={action.destructive ? colors.danger : colors.text}
                    />
                    <Text
                      style={[styles.rowLabel, action.destructive && styles.destructive]}
                      numberOfLines={1}
                    >
                      {action.label}
                    </Text>
                  </>
                )}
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

// The list rests at the bottom of the screen, under the thumb, as long as it
// leaves the message visible. A message low on the screen gets the list above
// its reactions instead; one taller than the screen gets it at the bottom anyway.
export function placeList({
  rect,
  emojiTop,
  listHeight,
  top,
  bottom,
}: {
  rect: BubbleRect | null;
  emojiTop: number;
  listHeight: number;
  top: number;
  bottom: number;
}): number {
  const resting = bottom - listHeight;
  if (!rect || resting >= rect.y + rect.height + GAP) return resting;
  const above = emojiTop - GAP - listHeight;
  return above >= top ? above : resting;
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
    wash: { ...StyleSheet.absoluteFill, zIndex: -1 },
    emojiBar: {
      flexDirection: "row",
      gap: spacing.xs + 2,
      padding: spacing.sm,
      paddingHorizontal: spacing.sm + spacing.xs,
      borderRadius: radius.sheet,
      backgroundColor: colors.surface,
    },
    emojiSlot: {
      width: EMOJI,
      height: EMOJI,
      borderRadius: EMOJI / 2,
      alignItems: "center",
      justifyContent: "center",
      overflow: "hidden",
      zIndex: 0,
    },
    emoji: { fontSize: type.entry, lineHeight: 28 },
    list: {
      width: "100%",
      maxWidth: LIST_MAX_WIDTH,
      borderRadius: radius.sheet,
      backgroundColor: colors.surface,
      overflow: "hidden",
    },
    row: {
      height: ROW_HEIGHT,
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.sm + 2,
      paddingHorizontal: spacing.lg - spacing.xs,
      zIndex: 0,
      outlineWidth: 0,
    },
    rowLabel: { flex: 1, fontSize: type.body, fontFamily: font.bold, color: colors.text },
    destructive: { color: colors.danger },
  });
