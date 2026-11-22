import { Stack, useRouter } from "expo-router";
import { useState } from "react";
import { ActivityIndicator, FlatList, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { PrimaryButton } from "@/components/PrimaryButton";
import { hasVisibleContent } from "@/constants/text";
import { ScreenTitle } from "@/components/ScreenTitle";
import { SelectableRow } from "@/components/SelectableRow";
import { TextField } from "@/components/TextField";
import { layout, spacing, type, type ThemeColors } from "@/constants/theme";
import { useCreateGroup } from "@/hooks/useChats";
import { useContacts } from "@/hooks/useContacts";
import { useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import { personName } from "@/types/contact";

export const GROUP_TITLE_MAX = 200;

export default function NewGroupScreen() {
  const [title, setTitle] = useState("");
  const [picked, setPicked] = useState<string[]>([]);

  const router = useRouter();
  const t = useT();
  const insets = useSafeAreaInsets();
  const styles = useThemedStyles(makeStyles);

  const contacts = useContacts();
  const createGroup = useCreateGroup();

  const toggle = (id: string) =>
    setPicked((old) => (old.includes(id) ? old.filter((x) => x !== id) : [...old, id]));

  const ready = hasVisibleContent(title) && picked.length > 0;

  const create = () => {
    if (!ready || createGroup.isPending) return;
    createGroup.mutate(
      { title: title.trim(), userIds: picked },
      { onSuccess: (chat) => router.replace(`/chat/${chat.id}`) },
    );
  };

  return (
    <View style={styles.screen}>
      <Stack.Screen options={{ title: t("group_new_title") }} />

      <ScreenTitle title={t("group_new_title")} back />

      <View style={styles.form}>
        <TextField
          testID="group-title"
          label={t("group_name_label")}
          value={title}
          onChangeText={(next) => setTitle(next.slice(0, GROUP_TITLE_MAX))}
          placeholder={t("group_name_placeholder")}
          maxLength={GROUP_TITLE_MAX}
        />
        <Text style={styles.counter}>
          {t("group_picked_count").replace("{n}", String(picked.length))}
        </Text>
      </View>

      {contacts.isLoading ? (
        <ActivityIndicator style={styles.loader} />
      ) : (
        <FlatList
          data={contacts.data ?? []}
          keyExtractor={(person) => person.id}
          keyboardShouldPersistTaps="handled"
          renderItem={({ item }) => (
            <SelectableRow
              name={personName(item)}
              preset={item.avatar_preset ?? undefined}
              selected={picked.includes(item.id)}
              onPress={() => toggle(item.id)}
            />
          )}
          ListEmptyComponent={<Text style={styles.empty}>{t("group_needs_contacts")}</Text>}
        />
      )}

      <View style={[styles.footer, { paddingBottom: insets.bottom + spacing.md }]}>
        {createGroup.isError ? (
          <Text testID="group-create-error" style={styles.error}>
            {t("group_create_failed")}
          </Text>
        ) : null}
        <PrimaryButton
          title={t("group_create_action")}
          onPress={create}
          disabled={!ready}
          loading={createGroup.isPending}
        />
      </View>
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    screen: { flex: 1, backgroundColor: colors.screen },
    form: { paddingHorizontal: layout.gutter },
    counter: { fontSize: type.caption, color: colors.textSecondary, marginBottom: spacing.sm },
    loader: { marginTop: spacing.lg },
    empty: {
      textAlign: "center",
      color: colors.textSecondary,
      paddingHorizontal: spacing.md,
      marginTop: spacing.lg,
    },
    footer: {
      paddingHorizontal: layout.gutter,
      paddingTop: spacing.sm,
      borderTopWidth: StyleSheet.hairlineWidth,
      borderTopColor: colors.hairline,
    },
    error: { color: colors.danger, fontSize: type.caption, marginBottom: spacing.sm, textAlign: "center" },
  });
