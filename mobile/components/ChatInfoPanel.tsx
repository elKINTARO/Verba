import { StyleSheet, Text, View } from "react-native";

import { Avatar } from "@/components/Avatar";
import { SettingsGroup } from "@/components/SettingsGroup";
import { SettingsRow } from "@/components/SettingsRow";
import { ToggleRow } from "@/components/ToggleRow";
import { avatar, font, layout, spacing, type, type ThemeColors } from "@/constants/theme";
import { useSession } from "@/hooks/useAuth";
import { chatTitle, useChats, useSetChatTranslation } from "@/hooks/useChats";
import { useAliases } from "@/hooks/useContacts";
import { useThemedStyles } from "@/hooks/useTheme";
import { languageName } from "@/i18n/languageNames";
import { useT, useUiLang } from "@/i18n/useT";

// The fourth column on a wide screen: who the open chat is with, what language
// they read, and the one setting that belongs to this chat alone, translation.
// On a phone the same things live behind the name in the chat header.
export function ChatInfoPanel({ chatId }: { chatId: string }) {
  const { data: user } = useSession();
  const { data: chats } = useChats();
  const aliases = useAliases();
  const setTranslation = useSetChatTranslation(chatId);
  const t = useT();
  const uiLang = useUiLang();
  const styles = useThemedStyles(makeStyles);

  const chat = chats?.find((c) => c.id === chatId);
  if (!chat) return null;
  const direct = chat.type !== "group";
  const partner = direct ? chat.participants.find((p) => p.id !== user?.id) : undefined;
  const title = chatTitle(chat, user?.id, t, aliases);

  return (
    <View testID="chat-info-panel" style={styles.panel}>
      <View style={styles.who}>
        <Avatar
          name={title}
          size={avatar.profile}
          group={!direct}
          preset={partner?.avatar_preset ?? undefined}
        />
        <Text style={styles.name} numberOfLines={2}>
          {title}
        </Text>
      </View>
      <SettingsGroup>
        {partner ? (
          <SettingsRow
            icon="translate"
            label={t("contact_reads_in")}
            value={languageName(partner.reading_language, uiLang)}
          />
        ) : null}
        <ToggleRow
          testID="panel-translation"
          label={t("group_translation")}
          hint={t("group_translation_hint")}
          value={chat.realtime_translation_enabled}
          onValueChange={(value) => setTranslation.mutate(value)}
        />
      </SettingsGroup>
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    panel: {
      gap: spacing.lg,
      padding: layout.gutter,
      paddingTop: spacing.xl,
    },
    who: { alignItems: "center", gap: spacing.sm },
    name: { fontSize: type.entry, fontFamily: font.extraBold, color: colors.text, textAlign: "center" },
  });
