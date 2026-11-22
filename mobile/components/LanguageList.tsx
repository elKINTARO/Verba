import { LinearGradient } from "expo-linear-gradient";
import { useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { Icon } from "@/components/Icon";
import { SearchField } from "@/components/SearchField";
import { LANGUAGES } from "@/constants/languages";
import { control, font, layout, radius, spacing, tile, type, type ThemeColors } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { languageName } from "@/i18n/languageNames";
import { useT, useUiLang } from "@/i18n/useT";
import type { ReadingLanguage } from "@/types/user";

type Props = {
  value: ReadingLanguage;
  onChange: (code: ReadingLanguage) => void;
  testIDPrefix?: string;
};

// Every reading language as a row: its code in a circle, its own name, and the
// name in the app's language under it. A search on top, since the list is long
// enough that the wanted one is often below the fold.
export function LanguageList({ value, onChange, testIDPrefix = "reading" }: Props) {
  const [query, setQuery] = useState("");
  const t = useT();
  const uiLang = useUiLang();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);

  const needle = query.trim().toLocaleLowerCase();
  const shown = needle
    ? LANGUAGES.filter((lang) =>
        [lang.native, lang.english, languageName(lang.code, uiLang), lang.code].some((name) =>
          name.toLocaleLowerCase().includes(needle),
        ),
      )
    : LANGUAGES;

  return (
    <View style={styles.list} accessibilityRole="radiogroup">
      <View style={styles.search}>
        <SearchField
          value={query}
          onChangeText={setQuery}
          placeholder={t("search_language")}
          testID="language-search"
        />
      </View>
      {shown.map((lang) => {
        const selected = lang.code === value;
        const local = capitalised(languageName(lang.code, uiLang));
        return (
          <Pressable
            key={lang.code}
            testID={`${testIDPrefix}-${lang.code}`}
            onPress={() => onChange(lang.code)}
            accessibilityRole="radio"
            accessibilityState={{ selected }}
            style={styles.row}
          >
            {selected ? (
              <LinearGradient
                colors={[colors.selectFrom, colors.selectTo]}
                start={{ x: 0, y: 0 }}
                end={{ x: 1, y: 0 }}
                style={styles.wash}
                pointerEvents="none"
              />
            ) : null}
            <View style={[styles.badge, !selected && styles.badgeIdle]}>
              {selected ? (
                <LinearGradient
                  colors={[colors.lensSky, colors.lensSand]}
                  start={{ x: 0, y: 0 }}
                  end={{ x: 1, y: 1 }}
                  style={styles.wash}
                />
              ) : null}
              <Text style={[styles.badgeText, selected && styles.badgeTextOn]}>{lang.code.toUpperCase()}</Text>
            </View>
            <View style={styles.names}>
              <Text style={styles.native}>{lang.native}</Text>
              {/* Skipped when it would only repeat the line above. */}
              {local !== lang.native ? <Text style={styles.local}>{local}</Text> : null}
            </View>
            {selected ? (
              <View style={styles.checked}>
                <Icon name="check" size={16} color={colors.onAccent} />
              </View>
            ) : (
              <View style={styles.unchecked} />
            )}
          </Pressable>
        );
      })}
    </View>
  );
}


// Intl names languages in lower case in most locales; a row title starts with a capital.
function capitalised(name: string): string {
  return name.charAt(0).toLocaleUpperCase() + name.slice(1);
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    list: { gap: spacing.xs, marginHorizontal: -spacing.sm },
    // The shared search field keeps the screen gutter; pull it back to this column.
    search: { marginHorizontal: spacing.sm - layout.gutter, marginBottom: spacing.sm },
    row: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.sm + spacing.xs,
      paddingHorizontal: spacing.sm + spacing.xs,
      minHeight: tile.row + spacing.lg,
      borderRadius: radius.option,
      overflow: "hidden",
      zIndex: 0,
    },
    wash: { ...StyleSheet.absoluteFill, zIndex: -1 },
    badge: {
      width: tile.row,
      height: tile.row,
      borderRadius: tile.row / 2,
      overflow: "hidden",
      alignItems: "center",
      justifyContent: "center",
      zIndex: 0,
    },
    badgeIdle: { backgroundColor: colors.field },
    badgeText: { fontSize: type.micro, fontFamily: font.extraBold, color: colors.text },
    badgeTextOn: { color: colors.onLens },
    names: { flex: 1 },
    native: { fontSize: type.body, fontFamily: font.bold, color: colors.text },
    local: { fontSize: type.caption, fontFamily: font.regular, color: colors.textSecondary },
    checked: {
      width: control.check,
      height: control.check,
      borderRadius: control.check / 2,
      backgroundColor: colors.accent,
      alignItems: "center",
      justifyContent: "center",
    },
    unchecked: {
      width: control.check,
      height: control.check,
      borderRadius: control.check / 2,
      borderWidth: 2,
      borderColor: colors.ring,
    },
  });
