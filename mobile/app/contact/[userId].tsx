import { Stack, useLocalSearchParams, useRouter } from "expo-router";
import { useCallback, useRef, useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";

import { ActionSheet } from "@/components/ActionSheet";
import { Avatar } from "@/components/Avatar";
import { ScreenTitle } from "@/components/ScreenTitle";
import { Icon } from "@/components/Icon";
import { SettingsGroup } from "@/components/SettingsGroup";
import { SettingsRow } from "@/components/SettingsRow";
import { formatE164 } from "@/constants/countries";
import { avatar, control, radius, spacing, type, type ThemeColors, font } from "@/constants/theme";
import { useBlockedUsers, useBlockUser, useIsBlocked, useUnblockUser } from "@/hooks/useBlocks";
import { useChats, useDeleteChat, useOpenDirectChat } from "@/hooks/useChats";
import { useConfirm } from "@/hooks/useConfirm";
import { useGoBack } from "@/hooks/useGoBack";
import {
  useAddContact,
  useContact,
  useRemoveContact,
  useRenameContact,
} from "@/hooks/useContacts";
import { useIsOnline } from "@/hooks/usePresence";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { languageBadge } from "@/i18n/languageNames";
import { useT } from "@/i18n/useT";
import { apiErrorText } from "@/services/api";
import { RTL_LAYOUT } from "@/services/layoutDirection";
import { personName } from "@/types/contact";

export default function ContactScreen() {
  const { userId } = useLocalSearchParams<{ userId: string }>();
  const person = useContact(userId);

  const [renaming, setRenaming] = useState(false);
  const [draft, setDraft] = useState("");
  const [removeOpen, setRemoveOpen] = useState(false);

  const router = useRouter();
  const goBack = useGoBack();
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);

  const rename = useRenameContact();
  const addContact = useAddContact();
  const removeContact = useRemoveContact();
  const openChat = useOpenDirectChat();
  const { data: chats } = useChats();
  const deleteChat = useDeleteChat();
  const confirm = useConfirm();
  const online = useIsOnline(userId);
  const blocked = useIsBlocked(userId);
  const blockedList = useBlockedUsers();
  const block = useBlockUser();
  const unblock = useUnblockUser();
  // isPending only turns true on the next render, so a quick second tap could
  // still start a second block. The ref is set the moment the block starts.
  const blockStarted = useRef(false);

  const message = useCallback(() => {
    if (!userId) return;
    openChat.mutate(userId, { onSuccess: (chat) => router.replace(`/chat/${chat.id}`) });
  }, [openChat, router, userId]);

  const confirmRemoval = useCallback(
    (keepChat: boolean) => {
      setRemoveOpen(false);
      if (!userId) return;
      removeContact.mutate(userId);
      if (!keepChat) {
        const chat = chats?.find(
          (c) => c.type === "direct" && c.participants.some((p) => p.id === userId),
        );
        if (chat) deleteChat.mutate({ chatId: chat.id, scope: "me" });
      }
      goBack();
    },
    [userId, removeContact, chats, deleteChat, goBack],
  );

  const back = <ScreenTitle back />;

  if (!person) {
    return (
      <View style={styles.screen}>
        <Stack.Screen options={{ title: "" }} />
        {back}
        <View style={styles.centered}>
          <Text style={styles.muted}>{t("contact_not_found")}</Text>
        </View>
      </View>
    );
  }

  const shown = personName(person);
  const renamed = shown !== person.display_name;
  const blockBusy = blockedList.isLoading || block.isPending || unblock.isPending;
  const blockError =
    apiErrorText(block.error, t, "error_action_failed") ??
    apiErrorText(unblock.error, t, "error_action_failed");

  const onBlockPress = () => {
    if (blockBusy || blockStarted.current) return;
    if (blocked) unblock.mutate(person.id);
    else
      confirm(
        t("block_confirm").replace("{name}", () => shown),
        () => {
          blockStarted.current = true;
          block.mutate(person.id, {
            onSettled: () => {
              blockStarted.current = false;
            },
          });
        },
        "action_block",
      );
  };

  return (
    <View style={styles.screen}>
      <Stack.Screen options={{ title: shown }} />
      {back}

      <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
        <View style={styles.head}>
          <Avatar
            name={shown}
            size={avatar.profile}
            ring={online}
            presence={online}
            preset={person?.avatar_preset ?? undefined}
          />
          <Text style={styles.name}>{shown}</Text>
        </View>

        <Pressable
          testID="contact-message"
          accessibilityRole="button"
          accessibilityLabel={t("action_message")}
          onPress={message}
          disabled={openChat.isPending}
          style={styles.write}
        >
          <View style={styles.writeCircle}>
            {openChat.isPending ? (
              <ActivityIndicator color={colors.accent} />
            ) : (
              <Icon name="chat-dots" size={22} color={colors.accent} />
            )}
          </View>
          <Text style={styles.writeLabel}>{t("action_message")}</Text>
        </Pressable>

        <View style={styles.section}>
          <Text style={[styles.sectionLabel, !RTL_LAYOUT && styles.sectionCaps]}>
            {t("contact_details_title")}
          </Text>
          <SettingsGroup>
            <SettingsRow
              label={t("field_phone")}
              value={person.phone ? formatE164(person.phone) : "—"}
              valueTestID="contact-phone-value"
            />
            <SettingsRow
              label={t("contact_reads_in")}
              value={languageBadge(person.reading_language)}
              valueTestID="contact-language-value"
            />
            {renamed ? (
              <SettingsRow label={t("contact_real_name")} value={person.display_name} />
            ) : null}
          </SettingsGroup>
        </View>

        {renaming ? (
          <View style={styles.renameBox}>
            <Text style={styles.fieldLabel}>{t("contact_name_label")}</Text>
            <TextInput
              testID="alias-input"
              style={styles.input}
              value={draft}
              onChangeText={setDraft}
              placeholder={person.display_name}
              placeholderTextColor={colors.textMuted}
              autoFocus
              maxLength={120}
            />
            <View style={styles.renameActions}>
              <Pressable onPress={() => setRenaming(false)} hitSlop={8}>
                <Text style={styles.muted}>{t("action_cancel")}</Text>
              </Pressable>
              <Pressable
                testID="alias-save"
                onPress={() => {
                  rename.mutate({ userId: person.id, alias: draft.trim() || null });
                  setRenaming(false);
                }}
                hitSlop={8}
              >
                <Text style={styles.action}>{t("action_save")}</Text>
              </Pressable>
            </View>
          </View>
        ) : person.is_contact ? (
          <SettingsGroup>
            <SettingsRow
              testID="contact-rename"
              icon="profile-card"
              label={t("action_rename_contact")}
              onPress={() => {
                setDraft(person.alias ?? "");
                setRenaming(true);
              }}
            />
          </SettingsGroup>
        ) : (
          <SettingsGroup>
            <SettingsRow
              testID="contact-add"
              icon="plus"
              label={t("action_add_contact")}
              onPress={() => addContact.mutate(person)}
            />
          </SettingsGroup>
        )}

        {renaming ? null : (
          <SettingsGroup>
            {person.is_contact ? (
              <SettingsRow
                testID="contact-remove"
                icon="trash"
                tone="danger"
                label={t("action_remove_contact")}
                onPress={() => setRemoveOpen(true)}
              />
            ) : null}
            <SettingsRow
              testID={blocked ? "contact-unblock" : "contact-block"}
              icon="ban"
              tone={blocked ? "default" : "danger"}
              label={t(blocked ? "action_unblock" : "action_block")}
              onPress={onBlockPress}
            />
          </SettingsGroup>
        )}
        {blockError ? (
          <Text testID="contact-block-error" style={styles.error}>
            {blockError}
          </Text>
        ) : null}

        <ActionSheet
          visible={removeOpen}
          title={t("remove_contact_title")}
          onClose={() => setRemoveOpen(false)}
          actions={[
            {
              key: "keep-chat",
              label: t("remove_contact_keep_chat"),
              onPress: () => confirmRemoval(true),
            },
            {
              key: "with-chat",
              label: t("remove_contact_with_chat"),
              destructive: true,
              onPress: () => confirmRemoval(false),
            },
          ]}
        />
        {person.is_contact ? (
          <Text style={styles.note}>{t("remove_contact_chat_note")}</Text>
        ) : null}
      </ScrollView>
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    screen: { flex: 1, backgroundColor: colors.screen },
    container: { padding: spacing.md, gap: spacing.md, flexGrow: 1 },
    centered: { flex: 1, alignItems: "center", justifyContent: "center" },
    head: { alignItems: "center", gap: spacing.sm },
    name: { fontSize: type.entry, fontFamily: font.extraBold, color: colors.text },
    muted: { fontSize: type.caption, color: colors.textMuted },
    write: { alignSelf: "center", alignItems: "center", gap: spacing.xs },
    writeCircle: {
      width: control.tall,
      height: control.tall,
      borderRadius: control.tall / 2,
      backgroundColor: colors.chip,
      alignItems: "center",
      justifyContent: "center",
    },
    writeLabel: { fontSize: type.micro, fontFamily: font.bold, color: colors.textSecondary },
    section: { gap: spacing.sm },
    sectionLabel: {
      fontSize: type.micro,
      fontFamily: font.extraBold,
      color: colors.textMuted,
      paddingHorizontal: spacing.xs,
    },
    sectionCaps: { letterSpacing: 1.1, textTransform: "uppercase" },
    fieldLabel: { fontSize: type.caption, color: colors.textSecondary },
    renameBox: { gap: spacing.sm },
    input: {
      height: 48,
      paddingHorizontal: spacing.md,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: radius.field,
      fontSize: type.body,
      color: colors.text,
    },
    renameActions: { flexDirection: "row", justifyContent: "flex-end", gap: spacing.lg },
    action: { fontSize: type.body, fontFamily: font.bold, color: colors.accent },
    note: { fontSize: type.caption, color: colors.textMuted, textAlign: "center" },
    error: { fontSize: type.caption, color: colors.danger, textAlign: "center" },
  });
