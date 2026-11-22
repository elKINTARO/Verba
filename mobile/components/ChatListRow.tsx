import { LinearGradient } from "expo-linear-gradient";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { Icon } from "@/components/Icon";
import { Avatar } from "@/components/Avatar";
import { Badge } from "@/components/Badge";
import { avatar, control, layout, radius, spacing, type, type ThemeColors, font } from "@/constants/theme";
import { useSession } from "@/hooks/useAuth";
import { useIsOnline } from "@/hooks/usePresence";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { groupSenderName, lastMessageText, previewText } from "@/components/messagePreview";
import { useT, useUiLang } from "@/i18n/useT";
import type { Chat } from "@/types/chat";

const MS_PER_DAY = 86_400_000;
const NO_ALIASES = new Map<string, string>();

function startOfDay(date: Date) {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();
}

function timeLabel(iso: string, lang: string) {
  const date = new Date(iso);
  const daysAgo = Math.round((startOfDay(new Date()) - startOfDay(date)) / MS_PER_DAY);
  if (daysAgo === 0) return date.toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit" });
  if (daysAgo < 7) return date.toLocaleDateString(lang, { weekday: "short" });
  return date.toLocaleDateString(lang, { day: "2-digit", month: "2-digit" });
}

export function ChatListRow({
  chat,
  title,
  onPress,
  onLongPress,
  selectionMode = false,
  selected = false,
  aliases = NO_ALIASES,
}: {
  chat: Chat;
  title: string;
  onPress: () => void;
  onLongPress?: () => void;
  selectionMode?: boolean;
  selected?: boolean;
  aliases?: Map<string, string>;
}) {
  const t = useT();
  const uiLang = useUiLang();
  const { data: reader } = useSession();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  const last = chat.last_message;
  const sender = last ? groupSenderName(last, chat, reader?.id, t, aliases) : null;
  const direct = chat.type !== "group";
  const partner = direct ? chat.participants.find((p) => p.id !== reader?.id) : undefined;
  const online = useIsOnline(partner?.id);
  const shown = last ? lastMessageText(last, chat, reader) : "";
  const translated = !!last && !!shown && shown !== last.original_text;
  const unread = chat.unread_count > 0;
  return (
    <Pressable
      onPress={onPress}
      onLongPress={onLongPress}
      delayLongPress={300}
      style={({ pressed }) => [styles.row, (pressed || selected) && styles.pressed]}
    >
      {unread ? (
        <LinearGradient
          pointerEvents="none"
          colors={[colors.unreadFrom, colors.unreadTo]}
          start={{ x: 0, y: 0 }}
          end={{ x: 1, y: 0 }}
          style={[StyleSheet.absoluteFill, styles.wash]}
        />
      ) : null}
      {selectionMode ? (
        <View style={[styles.check, selected && styles.checkOn]}>
          {selected ? <Icon testID="row-selected-check" name="check" size={14} color={colors.onAccent} /> : null}
        </View>
      ) : null}
      <Avatar
        name={title}
        size={avatar.chat}
        group={!direct}
        ring={direct && online}
        presence={direct && online}
        preset={direct ? (partner?.avatar_preset ?? undefined) : undefined}
      />
      <View style={styles.middle}>
        <View style={styles.topLine}>
          <Text style={styles.title} numberOfLines={1}>
            {title}
          </Text>
          {last ? <Text style={styles.time}>{timeLabel(last.created_at, uiLang)}</Text> : null}
        </View>
        <View style={styles.bottomLine}>
          <View style={styles.previewWrap}>
            {translated ? (
              last?.source_lang ? (
                <Text testID="preview-globe" style={styles.langTag}>
                  {last.source_lang.toUpperCase()}
                </Text>
              ) : (
                <Icon testID="preview-globe" name="translate" size={12} color={colors.accent} />
              )
            ) : null}
            <Text style={[styles.preview, unread && styles.previewUnread]} numberOfLines={1}>
              {sender ? <Text style={styles.previewSender}>{sender}: </Text> : null}
              {last
                ? previewText(
                    {
                      text: shown,
                      attachment: last.attachment,
                      deleted: !!last.deleted_at,
                    },
                    t,
                  )
                : t("no_messages")}
            </Text>
          </View>
          {chat.pinned ? (
            <Icon name="pin" size={14} color={colors.textMuted} />
          ) : null}
          <Badge count={chat.unread_count} />
        </View>
      </View>
    </Pressable>
  );
}

const makeStyles = (colors: ThemeColors) => StyleSheet.create({
  // zIndex 0 makes the row its own stack, so the wash at -1 stays behind the
  // avatar and text instead of covering them on the web.
  wash: { zIndex: -1 },
  row: {
    zIndex: 0,
    flexDirection: "row",
    alignItems: "center",
    minHeight: control.chatRow,
    paddingHorizontal: layout.gutter,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: colors.border,
  },
  pressed: { backgroundColor: colors.field },
  check: {
    width: 22,
    height: 22,
    borderRadius: 11,
    borderWidth: 2,
    borderColor: colors.border,
    marginEnd: spacing.sm + spacing.xs,
    alignItems: "center",
    justifyContent: "center",
  },
  checkOn: { backgroundColor: colors.accent, borderColor: colors.accent },
  middle: { flex: 1, marginStart: spacing.sm + spacing.xs, gap: spacing.xs },
  topLine: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
  title: { flex: 1, fontSize: type.body, fontFamily: font.bold, color: colors.text },
  time: { fontSize: type.caption, color: colors.textMuted },
  bottomLine: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
  previewWrap: { flex: 1, flexDirection: "row", alignItems: "center", gap: spacing.xs + 2 },
  preview: { flexShrink: 1, fontSize: type.caption, color: colors.textSecondary },
  previewUnread: { fontFamily: font.bold, color: colors.text },
  previewSender: { color: colors.text, fontFamily: font.regular },
  // The same tag that sits on the original strip in the chat, so a translated
  // preview says where it came from in the one way the app always says it.
  langTag: {
    overflow: "hidden",
    paddingHorizontal: spacing.xs + 2,
    borderRadius: radius.check,
    backgroundColor: colors.lensSky,
    color: colors.onLens,
    fontSize: type.micro,
    fontFamily: font.extraBold,
  },
});
