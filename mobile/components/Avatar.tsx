import { Image, StyleSheet, Text, View } from "react-native";

import { Icon } from "@/components/Icon";
import { AVATAR_PRESETS } from "@/constants/avatarPresets";
import { avatar as avatarSize, control, type ThemeColors, font } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";

const RING_WIDTH = 2;

type Tone = { bg: string; text: string };

const TONES: ((colors: ThemeColors) => Tone)[] = [
  (c) => ({ bg: c.avatarBg, text: c.avatarText }),
  (c) => ({ bg: c.toneSand, text: c.toneSandText }),
  (c) => ({ bg: c.toneNavy, text: c.toneNavyText }),
  (c) => ({ bg: c.avatarBg, text: c.avatarText }),
];

function hashName(name: string): number {
  let hash = 0;
  for (const char of name) hash = (hash * 31 + char.charCodeAt(0)) >>> 0;
  return hash;
}

export function Avatar({
  name,
  size = avatarSize.row,
  group = false,
  preset,
  ring = false,
  presence = false,
}: {
  name: string;
  size?: number;
  group?: boolean;
  preset?: number;
  ring?: boolean;
  presence?: boolean;
}) {
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  const initials = name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");

  const tone = TONES[hashName(name) % TONES.length](colors);
  const badge = Math.max(16, Math.round(size * 0.42));
  const inner = ring ? size - RING_WIDTH * 2 : size;
  const picture = preset === undefined ? undefined : AVATAR_PRESETS[preset - 1];

  return (
    <View>
      <View
        testID="avatar-circle"
        style={[
          styles.circle,
          { width: size, height: size, borderRadius: size / 2, backgroundColor: tone.bg },
          ring && styles.ring,
        ]}
      >
        {picture ? (
          <Image
            testID="avatar-picture"
            source={picture}
            style={{ width: inner, height: inner, borderRadius: inner / 2 }}
          />
        ) : (
          initials ? (
            <Text style={[styles.text, { fontSize: size * 0.38, color: tone.text }]}>{initials}</Text>
          ) : (
            // No name yet, as on the sign-up screen before one is typed: a person,
            // not a question mark.
            <Icon name="user" size={Math.round(size * 0.5)} color={tone.text} />
          )
        )}
      </View>
      {presence ? (
        <View testID="avatar-presence" style={[styles.presence, group && styles.presenceTop]} />
      ) : null}
      {group ? (
        <View
          testID="group-badge"
          style={[
            styles.badge,
            { width: badge, height: badge, borderRadius: badge / 2 },
          ]}
        >
          <Icon name="users" size={Math.round(badge * 0.6)} color={colors.onAccent} />
        </View>
      ) : null}
    </View>
  );
}

const makeStyles = (colors: ThemeColors) => StyleSheet.create({
  circle: { backgroundColor: colors.avatarBg, alignItems: "center", justifyContent: "center" },
  ring: { borderWidth: RING_WIDTH, borderColor: colors.accent, overflow: "hidden" },
  presence: {
    position: "absolute",
    end: 0,
    bottom: 0,
    width: control.dot,
    height: control.dot,
    borderRadius: control.dot / 2,
    backgroundColor: colors.online,
    borderWidth: 2,
    borderColor: colors.screen,
  },
  presenceTop: { bottom: undefined, top: 0 },
  text: { color: colors.avatarText, fontFamily: font.bold },
  badge: {
    position: "absolute",
    end: -2,
    bottom: -2,
    backgroundColor: colors.accent,
    alignItems: "center",
    justifyContent: "center",
    borderWidth: 2,
    borderColor: colors.screen,
  },
});
