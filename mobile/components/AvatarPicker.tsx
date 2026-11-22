import { Pressable, ScrollView, StyleSheet } from "react-native";

import { Avatar } from "@/components/Avatar";
import { AVATAR_PRESETS } from "@/constants/avatarPresets";
import { avatar, spacing, type ThemeColors } from "@/constants/theme";
import { useSession, useUpdateProfile } from "@/hooks/useAuth";
import { useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";

// Initials first, then every drawing the app ships. A tap saves at once: there is
// nothing to type, so a separate Save would only be a step to forget.
const CHOICES = [0, ...AVATAR_PRESETS.map((_, index) => index + 1)];

export function AvatarPicker({ name }: { name: string }) {
  const { data: user } = useSession();
  const update = useUpdateProfile();
  const t = useT();
  const styles = useThemedStyles(makeStyles);
  const chosen = user?.avatar_preset ?? 0;

  return (
    <ScrollView
      horizontal
      showsHorizontalScrollIndicator={false}
      contentContainerStyle={styles.choices}
      accessibilityRole="radiogroup"
      accessibilityLabel={t("avatar_picker")}
    >
      {CHOICES.map((choice) => {
        const selected = choice === chosen;
        return (
          <Pressable
            key={choice}
            testID={`avatar-choice-${choice}`}
            accessibilityRole="radio"
            accessibilityState={{ selected }}
            accessibilityLabel={choice === 0 ? t("avatar_initials") : `${t("avatar_picker")} ${choice}`}
            onPress={() => {
              if (!selected) update.mutate({ avatar_preset: choice });
            }}
            style={[styles.choice, selected && styles.chosen]}
          >
            <Avatar name={name} size={avatar.row} preset={choice || undefined} />
          </Pressable>
        );
      })}
    </ScrollView>
  );
}

const RING = 3;

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    choices: { gap: spacing.sm, paddingVertical: spacing.xs, paddingHorizontal: spacing.xs },
    choice: {
      padding: RING,
      borderRadius: avatar.row,
      borderWidth: RING,
      borderColor: "transparent",
    },
    chosen: { borderColor: colors.accent },
  });
