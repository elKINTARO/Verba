import { useEffect, useRef, useState } from "react";
import { Animated, Pressable, StyleSheet, Text, View } from "react-native";

import { Icon } from "@/components/Icon";
import { Avatar } from "@/components/Avatar";
import { formatE164 } from "@/constants/countries";
import { avatar, control, font, layout, radius, spacing, type, type ThemeColors } from "@/constants/theme";
import { useIsOnline } from "@/hooks/usePresence";
import { BACK_ICON, MIRROR_ICONS } from "@/services/layoutDirection";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import { personName, type ContactPerson } from "@/types/contact";

const TICK_HOLD_MS = 900;
const SWAP_FADE_MS = 220;

function AddedThenRemove({ onRemove, label }: { onRemove: () => void; label: string }) {
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  const [settled, setSettled] = useState(false);
  const fade = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    const swap = Animated.timing(fade, {
      toValue: 1,
      duration: SWAP_FADE_MS,
      delay: TICK_HOLD_MS,
      useNativeDriver: true,
    });
    swap.start(({ finished }) => finished && setSettled(true));
    return () => swap.stop();
  }, [fade]);

  return (
    <Pressable
      testID="contact-remove"
      accessibilityLabel={label}
      onPress={settled ? onRemove : undefined}
      hitSlop={8}
      style={styles.iconButton}
    >
      <Animated.View style={{ opacity: fade.interpolate({ inputRange: [0, 1], outputRange: [1, 0] }) }}>
        <Icon name="check-circle" size={26} color={colors.accent} />
      </Animated.View>
      <Animated.View style={[StyleSheet.absoluteFill, styles.centred, { opacity: fade }]}>
        <Icon name="user-minus" size={24} color={colors.textSecondary} />
      </Animated.View>
    </Pressable>
  );
}

export function PersonRow({
  person,
  onOpen,
  onMessage,
  onAdd,
  onRemove,
  showPhone = true,
  justAdded = false,
  readerLanguage,
}: {
  person: ContactPerson;
  onOpen: () => void;
  onMessage: () => void;
  onAdd: () => void;
  onRemove: () => void;
  showPhone?: boolean;
  justAdded?: boolean;
  readerLanguage?: string;
}) {
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  const online = useIsOnline(person.id);
  const name = personName(person);
  const settledContact = person.is_contact && !justAdded;
  const otherLanguage = !!readerLanguage && person.reading_language !== readerLanguage;

  return (
    <Pressable
      testID="person-row"
      onPress={onOpen}
      onLongPress={settledContact ? onRemove : undefined}
      delayLongPress={300}
      style={({ pressed }) => [styles.row, pressed && styles.pressed]}
    >
      <Avatar
        name={name}
        size={avatar.chat}
        ring={online}
        presence={online}
        preset={person.avatar_preset ?? undefined}
      />
      <View style={styles.middle}>
        <Text style={styles.name} numberOfLines={1}>
          {name}
        </Text>
        <View style={styles.details}>
          {showPhone && person.phone ? (
            <Text style={styles.phone} numberOfLines={1}>
              {formatE164(person.phone)}
            </Text>
          ) : null}
          {otherLanguage ? (
            <View testID="person-language" style={styles.languageChip}>
              <Text style={styles.languageText}>{person.reading_language.toUpperCase()}</Text>
            </View>
          ) : null}
        </View>
      </View>

      {settledContact ? <Icon name={BACK_ICON} size={18} color={colors.textMuted} mirror={MIRROR_ICONS} /> : null}

      <Pressable
        testID="person-message"
        accessibilityLabel={t("action_message")}
        onPress={onMessage}
        hitSlop={8}
        style={styles.chatButton}
      >
        <View style={styles.chatCircle}>
          <Icon name="chats" size={18} color={colors.accent} />
        </View>
        <Text style={styles.chatLabel}>{t("action_chat")}</Text>
      </Pressable>

      {justAdded ? (
        <AddedThenRemove onRemove={onRemove} label={t("action_remove_contact")} />
      ) : person.is_contact ? null : (
        <Pressable
          testID="contact-add"
          accessibilityLabel={t("action_add_contact")}
          onPress={onAdd}
          hitSlop={8}
          style={styles.iconButton}
        >
          <Icon name="user-plus" size={24} color={colors.accent} />
        </Pressable>
      )}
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
    name: { fontSize: type.body, fontFamily: font.bold, color: colors.text },
    details: { flexDirection: "row", alignItems: "center", gap: spacing.sm, marginTop: spacing.xs },
    phone: { fontSize: type.caption, color: colors.textMuted },
    languageChip: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.xs,
      paddingHorizontal: spacing.xs + 2,
      borderRadius: radius.check,
      backgroundColor: colors.lensSky,
    },
    // The language tag the app uses everywhere: on the original strip, in the
    // chat list, here.
    languageText: { fontSize: type.micro, fontFamily: font.extraBold, color: colors.onLens },
    chatButton: { alignItems: "center", gap: 2, minWidth: control.height },
    chatCircle: {
      width: control.chip,
      height: control.chip,
      borderRadius: control.chip / 2,
      backgroundColor: colors.chip,
      alignItems: "center",
      justifyContent: "center",
    },
    chatLabel: { fontSize: type.micro, color: colors.textSecondary },
    iconButton: { width: 40, height: 40, alignItems: "center", justifyContent: "center" },
    centred: { alignItems: "center", justifyContent: "center" },
  });
