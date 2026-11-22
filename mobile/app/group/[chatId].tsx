import { Stack, useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";

import { Icon } from "@/components/Icon";
import { ActionSheet } from "@/components/ActionSheet";
import { Avatar } from "@/components/Avatar";
import { ScreenTitle } from "@/components/ScreenTitle";
import { hasVisibleContent } from "@/constants/text";
import { SelectableRow } from "@/components/SelectableRow";
import { SettingsGroup } from "@/components/SettingsGroup";
import { SettingsRow } from "@/components/SettingsRow";
import { ToggleRow } from "@/components/ToggleRow";
import { avatar, layout, spacing, type, type ThemeColors, font } from "@/constants/theme";
import { useSession } from "@/hooks/useAuth";
import {
  useAddMembers,
  useChats,
  useLeaveGroup,
  useRemoveMember,
  useRenameGroup,
  useSetChatTranslation,
} from "@/hooks/useChats";
import { useAliases, useContacts } from "@/hooks/useContacts";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import { personName } from "@/types/contact";

export default function GroupScreen() {
  const { chatId } = useLocalSearchParams<{ chatId: string }>();

  const [renaming, setRenaming] = useState(false);
  const [draft, setDraft] = useState("");
  const [adding, setAdding] = useState(false);
  const [removeTarget, setRemoveTarget] = useState<{ id: string; name: string } | null>(null);
  const [leaveOpen, setLeaveOpen] = useState(false);

  const router = useRouter();
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);

  const { data: user } = useSession();
  const { data: chats } = useChats();
  const aliases = useAliases();
  const contacts = useContacts();

  const chat = chats?.find((c) => c.id === chatId);
  const rename = useRenameGroup(chatId);
  const addMembers = useAddMembers(chatId);
  const removeMember = useRemoveMember(chatId);
  const leave = useLeaveGroup(chatId);
  const setTranslation = useSetChatTranslation(chatId);

  const back = <ScreenTitle back />;

  if (!chat || chat.type !== "group") {
    return (
      <View style={styles.screen}>
        <Stack.Screen options={{ title: "" }} />
        {back}
        <View style={styles.centered}>
          <Text style={styles.muted}>{t("group_not_found")}</Text>
        </View>
      </View>
    );
  }

  const title = chat.title ?? t("chat_fallback_title");
  const nameOf = (id: string, fallback: string) => aliases.get(id) ?? fallback;
  const memberIds = new Set(chat.participants.map((p) => p.id));
  const addable = (contacts.data ?? []).filter((person) => !memberIds.has(person.id));

  const saveName = () => {
    const next = draft.trim();
    if (!hasVisibleContent(next)) return;
    setRenaming(false);
    if (next === chat.title) return;
    rename.mutate(next);
  };

  const confirmLeave = () => {
    setLeaveOpen(false);
    if (!user) return;
    leave.mutate(user.id, { onSuccess: () => router.dismissTo("/") });
  };

  return (
    <View style={styles.screen}>
      <Stack.Screen options={{ title }} />
      {back}

      <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
        <View style={styles.head}>
          <Avatar name={title} size={avatar.profile} />
          {renaming ? (
            <View style={styles.renameRow}>
              <TextInput
                testID="group-rename-input"
                value={draft}
                onChangeText={setDraft}
                autoFocus
                maxLength={200}
                style={styles.renameInput}
                onSubmitEditing={saveName}
                returnKeyType="done"
              />
              <Pressable testID="group-rename-save" onPress={saveName} hitSlop={8}>
                <Icon name="check" size={22} color={colors.accent} />
              </Pressable>
            </View>
          ) : (
            <Pressable
              testID="group-rename"
              onPress={() => {
                setDraft(chat.title ?? "");
                setRenaming(true);
              }}
              style={styles.nameRow}
              accessibilityRole="button"
              accessibilityLabel={t("group_rename_action")}
            >
              <Text style={styles.name}>{title}</Text>
              <Icon name="edit" size={16} color={colors.textSecondary} />
            </Pressable>
          )}
          <Text style={styles.muted}>
            {t("group_member_count").replace("{n}", String(chat.participants.length))}
          </Text>
          {rename.isError ? (
            <Text testID="group-rename-error" style={styles.error}>
              {t("error_save_failed")}
            </Text>
          ) : null}
        </View>

        <SettingsGroup>
          <ToggleRow
            testID="group-translation"
            label={t("group_translation")}
            hint={t("group_translation_hint")}
            value={chat.realtime_translation_enabled}
            onValueChange={(value) => setTranslation.mutate(value)}
          />
        </SettingsGroup>
        {setTranslation.isError ? (
          <Text testID="group-translation-error" style={styles.error}>
            {t("error_save_failed")}
          </Text>
        ) : null}

        <SettingsGroup>
          {chat.participants.map((person) => {
            const shown = nameOf(person.id, person.display_name);
            const isMe = person.id === user?.id;
            return (
              <View key={person.id} style={styles.memberRow}>
                <Pressable
                  testID={`group-member-${person.id}`}
                  disabled={isMe}
                  onPress={() => router.push(`/contact/${person.id}`)}
                  style={styles.memberTap}
                  accessibilityRole={isMe ? undefined : "button"}
                >
                  <Avatar name={shown} size={avatar.row} preset={person.avatar_preset ?? undefined} />
                  <Text style={styles.memberName} numberOfLines={1}>
                    {isMe ? t("group_you") : shown}
                  </Text>
                </Pressable>
                {isMe ? null : (
                  <Pressable
                    testID={`group-remove-${person.id}`}
                    onPress={() => setRemoveTarget({ id: person.id, name: shown })}
                    hitSlop={8}
                    accessibilityRole="button"
                    accessibilityLabel={t("group_remove_action")}
                  >
                    <Icon name="close" size={20} color={colors.textMuted} />
                  </Pressable>
                )}
              </View>
            );
          })}
        </SettingsGroup>

        <SettingsGroup>
          <SettingsRow
            testID="group-add-toggle"
            icon={adding ? "chevron-up" : "plus"}
            label={t("group_add_action")}
            onPress={() => setAdding((v) => !v)}
          />
        </SettingsGroup>

        {adding ? (
          addable.length ? (
            <SettingsGroup>
              {addable.map((person) => (
                <SelectableRow
                  key={person.id}
                  name={personName(person)}
                  preset={person.avatar_preset ?? undefined}
                  selected={false}
                  onPress={() => addMembers.mutate([person.id])}
                />
              ))}
            </SettingsGroup>
          ) : (
            <Text style={styles.muted}>{t("group_everyone_is_in")}</Text>
          )
        ) : null}

        <SettingsGroup>
          <SettingsRow
            testID="group-leave"
            icon="logout"
            tone="danger"
            label={t("group_leave_action")}
            onPress={() => setLeaveOpen(true)}
          />
        </SettingsGroup>
      </ScrollView>

      <ActionSheet
        visible={!!removeTarget}
        title={t("group_remove_confirm").replace("{name}", removeTarget?.name ?? "")}
        onClose={() => setRemoveTarget(null)}
        actions={[
          {
            key: "remove",
            label: t("group_remove_action"),
            destructive: true,
            onPress: () => {
              const target = removeTarget;
              setRemoveTarget(null);
              if (target) removeMember.mutate(target.id);
            },
          },
        ]}
      />

      <ActionSheet
        visible={leaveOpen}
        title={t("group_leave_confirm")}
        onClose={() => setLeaveOpen(false)}
        actions={[
          { key: "leave", label: t("group_leave_action"), destructive: true, onPress: confirmLeave },
        ]}
      />
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    screen: { flex: 1, backgroundColor: colors.screen },
    centered: { flex: 1, alignItems: "center", justifyContent: "center" },
    container: { padding: spacing.md, gap: spacing.md },
    head: { alignItems: "center", gap: spacing.xs },
    nameRow: { flexDirection: "row", alignItems: "center", gap: spacing.xs },
    name: { fontSize: type.entry, fontFamily: font.extraBold, color: colors.text },
    renameRow: { flexDirection: "row", alignItems: "center", gap: spacing.sm, width: "100%" },
    renameInput: {
      flex: 1,
      minWidth: 0,
      fontSize: type.entry,
      color: colors.text,
      borderBottomWidth: 1,
      borderBottomColor: colors.accent,
      paddingVertical: 4,
    },
    muted: { fontSize: type.caption, color: colors.textSecondary },
    error: { fontSize: type.caption, color: colors.danger, textAlign: "center" },
    memberRow: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.sm,
      paddingHorizontal: layout.gutter,
      paddingVertical: layout.rowVertical,
    },
    memberTap: { flex: 1, minWidth: 0, flexDirection: "row", alignItems: "center", gap: spacing.sm },
    memberName: { flex: 1, minWidth: 0, fontSize: type.body, color: colors.text },
  });
