import { Pressable, StyleSheet, Text, View } from "react-native";

import { Avatar } from "@/components/Avatar";
import { avatar, layout, spacing, type, type ThemeColors, font } from "@/constants/theme";
import { useThemedStyles } from "@/hooks/useTheme";
import { useUiLang } from "@/i18n/useT";

const MS_PER_DAY = 86_400_000;

function startOfDay(date: Date) {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();
}

export function whenLabel(iso: string, lang: string, now: Date = new Date()): string {
  const date = new Date(iso);
  const time = date.toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit" });
  const daysAgo = Math.round((startOfDay(now) - startOfDay(date)) / MS_PER_DAY);
  if (daysAgo === 0) return time;
  const day = date.toLocaleDateString(lang, {
    day: "numeric",
    month: "short",
    ...(date.getFullYear() === now.getFullYear() ? {} : { year: "numeric" }),
  });
  return `${day}, ${time}`;
}

export function splitOnMatch(text: string, term: string): [string, string, string] {
  const at = text.toLocaleLowerCase().indexOf(term.trim().toLocaleLowerCase());
  if (!term.trim() || at < 0) return [text, "", ""];
  return [text.slice(0, at), text.slice(at, at + term.trim().length), text.slice(at + term.trim().length)];
}

export function SearchResultRow({
  chatTitle,
  text,
  query,
  createdAt,
  onPress,
}: {
  chatTitle: string;
  text: string;
  query: string;
  createdAt: string;
  onPress: () => void;
}) {
  const styles = useThemedStyles(makeStyles);
  const uiLang = useUiLang();
  const [before, match, after] = splitOnMatch(text, query);

  return (
    <Pressable
      onPress={onPress}
      style={({ pressed }) => [styles.row, pressed && styles.pressed]}
      testID="search-result"
    >
      <Avatar name={chatTitle} size={avatar.row} />
      <View style={styles.middle}>
        <View style={styles.head}>
          <Text style={styles.title} numberOfLines={1}>
            {chatTitle}
          </Text>
          <Text style={styles.when}>{whenLabel(createdAt, uiLang)}</Text>
        </View>
        <Text style={styles.quote} numberOfLines={2}>
          {before}
          <Text style={styles.match}>{match}</Text>
          {after}
        </Text>
      </View>
    </Pressable>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    row: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.sm,
      paddingHorizontal: layout.gutter,
      paddingVertical: layout.rowVertical,
    },
    pressed: { backgroundColor: colors.field },
    middle: { flex: 1, minWidth: 0 },
    head: { flexDirection: "row", alignItems: "baseline", gap: spacing.sm },
    title: { flex: 1, fontSize: type.body, fontFamily: font.bold, color: colors.text },
    when: { fontSize: type.caption, color: colors.textMuted },
    quote: {
      marginTop: 2,
      fontSize: type.caption,
      color: colors.textSecondary,
      borderStartWidth: 3,
      borderStartColor: colors.accent,
      paddingStart: 8,
    },
    match: { fontFamily: font.extraBold, color: colors.text },
  });
