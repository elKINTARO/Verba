import { useRouter } from "expo-router";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ActivityIndicator,
  Animated,
  BackHandler,
  FlatList,
  type NativeScrollEvent,
  type NativeSyntheticEvent,
  Pressable,
  ScrollView,
  SectionList,
  StyleSheet,
  Text,
  useWindowDimensions,
  View,
} from "react-native";

import { ActionSheet } from "@/components/ActionSheet";
import { Icon } from "@/components/Icon";
import { ChatView } from "@/app/chat/[chatId]";
import { ChatInfoPanel } from "@/components/ChatInfoPanel";
import { ChatListRow } from "@/components/ChatListRow";
import { Logo } from "@/components/Logo";
import { CountdownRing } from "@/components/CountdownRing";
import { ScreenTitle, screenTopFor } from "@/components/ScreenTitle";
import { SearchField } from "@/components/SearchField";
import { SearchResultRow } from "@/components/SearchResultRow";
import { breakpoints, control, layout, radius, spacing, tile, type, type ThemeColors, font } from "@/constants/theme";
import { useSession } from "@/hooks/useAuth";
import {
  type ChatFilter,
  emptyKey,
  selectChats,
  chatTitle,
  useChats,
  useSetChatArchived,
  useSetChatPinned,
  UNDO_DELETE_MS,
  useUndoableDeleteChat,
} from "@/hooks/useChats";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import { useAliases } from "@/hooks/useContacts";
import {
  matchingChats,
  MAX_QUERY,
  MIN_QUERY,
  useDebounced,
  useSearchMessages,
} from "@/hooks/useSearch";
import { feelHold } from "@/services/haptics";
import type { Chat, DeleteScope, MessageHit } from "@/types/chat";

const FILTERS: ChatFilter[] = ["all", "unread", "groups", "archived"];
const FILTER_LABEL: Record<
  ChatFilter,
  "filter_all" | "filter_unread" | "filter_groups" | "filter_archived"
> = {
  all: "filter_all",
  unread: "filter_unread",
  groups: "filter_groups",
  archived: "filter_archived",
};

const LIST_COLUMN_WIDTH = 380;
const INFO_COLUMN_WIDTH = 320;
// The large "Chats" line plus the gap under it; this much scroll folds it away.
const TITLE_HEIGHT = 44;

type SearchRow = { kind: "chat"; chat: Chat } | { kind: "message"; hit: MessageHit };


export default function ChatsScreen() {
  const { data: user } = useSession();
  const { data: chats, isLoading, isError, refetch } = useChats();
  const undoableDelete = useUndoableDeleteChat();
  const setPinned = useSetChatPinned();
  const setArchived = useSetChatArchived();
  const [filter, setFilter] = useState<ChatFilter>("all");
  const [query, setQuery] = useState("");
  const aliases = useAliases();
  const [pulling, setPulling] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [sheetOpen, setSheetOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);
  const [openAround, setOpenAround] = useState<string | undefined>(undefined);
  // Bumped per opened search hit, so a new hit remounts the pane at that
  // message, while leaving the anchor (after sending, scrolling down) does not.
  const [hitNonce, setHitNonce] = useState(0);
  const { width } = useWindowDimensions();
  const wide = width >= breakpoints.wide;
  // Room for a fourth column: the rail, the list, the chat at a readable width,
  // and the panel about the chat.
  const roomy = width >= breakpoints.roomy;
  const router = useRouter();
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);

  const insets = useSafeAreaInsets();
  // The large title folds away as the list scrolls, so the search bar rises to
  // the top, as a Material large top app bar does.
  const scrollY = useRef(new Animated.Value(0)).current;
  const titleHeight = scrollY.interpolate({
    inputRange: [0, TITLE_HEIGHT],
    outputRange: [TITLE_HEIGHT, 0],
    extrapolate: "clamp",
  });
  const titleOpacity = scrollY.interpolate({
    inputRange: [0, TITLE_HEIGHT * 0.7],
    outputRange: [1, 0],
    extrapolate: "clamp",
  });

  const onScroll = useCallback((e: NativeSyntheticEvent<NativeScrollEvent>) => {
    scrollY.setValue(Math.max(0, e.nativeEvent.contentOffset.y));
    const away = e.nativeEvent.contentOffset.y > 0;
    setScrolled((prev) => (prev === away ? prev : away));
  }, [scrollY]);

  const onRefresh = useCallback(async () => {
    setPulling(true);
    try {
      await refetch();
    } finally {
      setPulling(false);
    }
  }, [refetch]);

  const visible = useMemo(() => {
    const shown = selectChats(chats ?? [], filter);
    return undoableDelete.pendingIds.length
      ? shown.filter((c) => !undoableDelete.pendingIds.includes(c.id))
      : shown;
  }, [chats, filter, undoableDelete.pendingIds]);

  const term = useDebounced(query).trim();
  const searching = term.length >= MIN_QUERY;
  const search = useSearchMessages(term);

  const sections = useMemo((): { title: string; data: SearchRow[] }[] => {
    if (!searching) return [];
    const chatHits = matchingChats(chats, term, (chat) => chatTitle(chat, user?.id, t, aliases));
    const messageHits = search.data?.messages ?? [];
    return [
      ...(chatHits.length
        ? [
            {
              title: t("chats_title"),
              data: chatHits.map((chat): SearchRow => ({ kind: "chat", chat })),
            },
          ]
        : []),
      ...(messageHits.length
        ? [
            {
              title: t("search_section_messages"),
              data: messageHits.map((hit): SearchRow => ({ kind: "message", hit })),
            },
          ]
        : []),
    ];
  }, [searching, chats, term, user?.id, t, aliases, search.data]);

  const titleOfChat = useCallback(
    (chatId: string) => {
      const chat = chats?.find((c) => c.id === chatId);
      return chat ? chatTitle(chat, user?.id, t, aliases) : t("chat_fallback_title");
    },
    [chats, user?.id, t, aliases],
  );

  const openHit = useCallback(
    (hit: MessageHit) => {
      if (!wide) {
        router.push(`/chat/${hit.chat_id}?around=${hit.message_id}`);
        return;
      }
      setOpenId(hit.chat_id);
      setOpenAround(hit.message_id);
      setHitNonce((n) => n + 1);
    },
    [router, wide],
  );

  const selecting = selected.size > 0;
  const clearSelection = useCallback(() => setSelected(new Set()), []);

  useEffect(() => {
    if (!selecting) return;
    const subscription = BackHandler.addEventListener("hardwareBackPress", () => {
      clearSelection();
      return true;
    });
    return () => subscription.remove();
  }, [selecting, clearSelection]);

  const toggle = useCallback((id: string) => {
    setSelected((prev) => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  }, []);

  const onRowPress = useCallback(
    (chat: Chat) => {
      if (selecting) toggle(chat.id);
      else if (wide) {
        setOpenId(chat.id);
        setOpenAround(undefined);
      }
      else router.push(`/chat/${chat.id}`);
    },
    [selecting, toggle, router, wide],
  );

  const allPinned = useMemo(
    () => selecting && [...selected].every((id) => chats?.find((c) => c.id === id)?.pinned),
    [selecting, selected, chats],
  );

  const someGroupSelected = useMemo(
    () => [...selected].some((id) => chats?.find((c) => c.id === id)?.type === "group"),
    [selected, chats],
  );

  const onPinPress = useCallback(() => {
    const ids = [...selected];
    ids.forEach((chatId) => setPinned.mutate({ chatId, pinned: !allPinned }));
    clearSelection();
  }, [selected, allPinned, setPinned, clearSelection]);

  const allArchived = useMemo(
    () => selecting && [...selected].every((id) => chats?.find((c) => c.id === id)?.archived),
    [selecting, selected, chats],
  );

  const onArchivePress = useCallback(() => {
    [...selected].forEach((chatId) => setArchived.mutate({ chatId, archived: !allArchived }));
    clearSelection();
  }, [selected, allArchived, setArchived, clearSelection]);

  const onDelete = useCallback(
    (scope: DeleteScope) => {
      undoableDelete.schedule([...selected], scope);
      setSheetOpen(false);
      clearSelection();
    },
    [selected, undoableDelete, clearSelection],
  );

  if (isLoading) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator />
      </View>
    );
  }

  const hasToast = undoableDelete.pendingIds.length > 0;

  const list = (
    <View style={styles.container}>
      <View style={scrolled ? styles.barScrolled : styles.bar}>
      {selecting ? (
        <ScreenTitle
          title={String(selected.size)}
          onClose={clearSelection}
          right={
            <>
            <Pressable
              onPress={onPinPress}
              hitSlop={8}
              accessibilityLabel={t(allPinned ? "action_unpin" : "action_pin")}
            >
              <Icon
                name={allPinned ? "pin" : "pin"}
                size={24}
                color={colors.text}
              />
            </Pressable>
            <Pressable
              onPress={onArchivePress}
              hitSlop={8}
              accessibilityLabel={t(allArchived ? "action_unarchive" : "action_archive")}
            >
              <Icon
                name={allArchived ? "archive" : "archive"}
                size={24}
                color={colors.text}
              />
            </Pressable>
            {someGroupSelected ? null : (
              <Pressable
                testID="delete-selected"
                onPress={() => setSheetOpen(true)}
                hitSlop={8}
                accessibilityLabel={t("action_delete")}
              >
                <Icon name="trash" size={24} color={colors.danger} />
              </Pressable>
            )}
            </>
          }
        />
      ) : (
        <View style={{ paddingTop: screenTopFor(insets.top) }}>
          <Animated.View style={[styles.titleFold, { height: titleHeight, opacity: titleOpacity }]}>
            <Text accessibilityRole="header" style={styles.bigTitle} numberOfLines={1}>
              {t("chats_title")}
            </Text>
          </Animated.View>
        </View>
      )}

      {selecting ? null : (
        <SearchField
          testID="chat-search"
          value={query}
          onChangeText={setQuery}
          maxLength={MAX_QUERY}
          placeholder={t("search_chats_placeholder")}
        />
      )}

      {selecting || searching ? null : (
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          style={styles.filterScroll}
          contentContainerStyle={styles.filterChips}
        >
          {FILTERS.map((value) => (
            <Pressable
              key={value}
              testID={`filter-${value}`}
              onPress={() => setFilter(value)}
              accessibilityRole="button"
              accessibilityState={{ selected: filter === value }}
              accessibilityLabel={t(FILTER_LABEL[value])}
              style={[styles.filter, filter === value && styles.filterActive]}
            >
              {filter === value ? (
                <Icon name="check" size={18} color={colors.text} />
              ) : null}
              <Text
                numberOfLines={1}
                style={filter === value ? styles.filterTextActive : styles.filterText}
              >
                {t(FILTER_LABEL[value])}
              </Text>
            </Pressable>
          ))}
        </ScrollView>
      )}
      </View>

      {searching ? (
        <SectionList
          sections={sections}
          onScroll={onScroll}
          scrollEventThrottle={16}
          contentContainerStyle={styles.clearOfToast}
          keyExtractor={(item) => (item.kind === "chat" ? item.chat.id : item.hit.message_id)}
          keyboardShouldPersistTaps="handled"
          renderSectionHeader={({ section }) => (
            <Text style={styles.sectionHeader}>{section.title}</Text>
          )}
          renderItem={({ item }) =>
            item.kind === "chat" ? (
              <ChatListRow
                chat={item.chat}
                title={chatTitle(item.chat, user?.id, t, aliases)}
                aliases={aliases}
                onPress={() => onRowPress(item.chat)}
              />
            ) : (
              <SearchResultRow
                chatTitle={titleOfChat(item.hit.chat_id)}
                text={item.hit.text}
                query={term}
                createdAt={item.hit.created_at}
                onPress={() => openHit(item.hit)}
              />
            )
          }
          ListEmptyComponent={
            search.isFetching ? (
              <ActivityIndicator style={styles.searchSpinner} />
            ) : (
              <Text style={styles.empty}>
                {search.isError ? t("search_failed") : t("search_nothing_found")}
              </Text>
            )
          }
          ListFooterComponent={
            search.data?.truncated ? (
              <Text style={styles.truncated}>{t("search_truncated")}</Text>
            ) : null
          }
        />
      ) : (
        <FlatList
          data={visible}
          testID="chat-list"
          onScroll={onScroll}
          scrollEventThrottle={16}
          contentContainerStyle={styles.clearOfToast}
          keyExtractor={(chat) => chat.id}
          refreshing={pulling}
          onRefresh={selecting ? undefined : onRefresh}
          renderItem={({ item }) => (
            <ChatListRow
              chat={item}
              title={chatTitle(item, user?.id, t, aliases)}
              aliases={aliases}
              onPress={() => onRowPress(item)}
              onLongPress={() => {
                feelHold();
                toggle(item.id);
              }}
              selectionMode={selecting}
              selected={selected.has(item.id) || (wide && !selecting && openId === item.id)}
            />
          )}
          ListEmptyComponent={
            <Text style={styles.empty}>{t(emptyKey(filter, isError && !chats))}</Text>
          }
        />
      )}

      {selecting || searching ? null : (
        <Pressable
          testID="new-chat-button"
          onPress={() => router.push("/new-chat")}
          accessibilityRole="button"
          accessibilityLabel={t("new_chat_title")}
          style={({ pressed }) => [
            styles.fab,
            hasToast && styles.fabAboveToast,
            pressed && styles.fabPressed,
          ]}
        >
          <Icon name="plus" size={24} color={colors.onLens} />
          <Text style={styles.fabLabel}>{t("new_chat_title")}</Text>
        </Pressable>
      )}

      {undoableDelete.pendingIds.length > 0 && (
        <View testID="undo-bar" style={styles.toast}>
          <Text style={styles.toastText} numberOfLines={1}>
            {undoableDelete.pendingIds.length > 1
              ? t("chats_deleted").replace("{count}", String(undoableDelete.pendingIds.length))
              : t("chat_deleted")}
          </Text>
          <Pressable onPress={undoableDelete.undo} hitSlop={10} style={styles.toastAction}>
            <CountdownRing
              key={undoableDelete.pendingIds.join(",")}
              testID="undo-countdown"
              duration={UNDO_DELETE_MS}
              color={colors.accent}
              track={colors.textSecondary}
            />
            <Text style={styles.toastUndo}>{t("undo")}</Text>
          </Pressable>
        </View>
      )}

      <ActionSheet
        visible={sheetOpen}
        title={t("delete_chat_title")}
        onClose={() => setSheetOpen(false)}
        actions={[
          { key: "me", label: t("delete_for_me"), destructive: true, onPress: () => onDelete("me") },
          {
            key: "both",
            label: t("delete_chat_for_both"),
            destructive: true,
            onPress: () => onDelete("everyone"),
          },
        ]}
      />
    </View>
  );

  if (!wide) return list;

  return (
    <View style={styles.split}>
      <View style={styles.listColumn}>{list}</View>
      <View style={styles.pane} testID="chat-pane">
        {openId ? (
          <ChatView
            key={`${openId}:${hitNonce}`}
            chatId={openId}
            around={openAround}
            onClose={() => setOpenId(null)}
            onLeaveAround={() => setOpenAround(undefined)}
          />
        ) : (
          <View style={styles.paneEmpty}>
            <Logo size={tile.hero} />
          </View>
        )}
      </View>
      {roomy && openId ? (
        <View style={styles.infoColumn}>
          <ChatInfoPanel chatId={openId} />
        </View>
      ) : null}
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    container: { flex: 1, backgroundColor: colors.screen },
    titleFold: { overflow: "hidden", justifyContent: "flex-start" },
    bigTitle: {
      paddingHorizontal: layout.gutter,
      fontSize: type.screen,
      fontFamily: font.extraBold,
      color: colors.text,
    },
    split: { flex: 1, flexDirection: "row", backgroundColor: colors.screen },
    listColumn: {
      width: LIST_COLUMN_WIDTH,
      borderEndWidth: StyleSheet.hairlineWidth,
      borderEndColor: colors.border,
    },
    pane: { flex: 1, minWidth: 0 },
    infoColumn: {
      width: INFO_COLUMN_WIDTH,
      borderStartWidth: StyleSheet.hairlineWidth,
      borderStartColor: colors.border,
      backgroundColor: colors.surface,
    },
    paneEmpty: { flex: 1, alignItems: "center", justifyContent: "center", opacity: 0.6 },
    centered: { flex: 1, alignItems: "center", justifyContent: "center" },
    bar: { backgroundColor: colors.screen },
    barScrolled: { backgroundColor: colors.surface },
    searchSpinner: { marginTop: spacing.lg },
    sectionHeader: {
      fontSize: type.caption,
      fontFamily: font.extraBold,
      letterSpacing: 0.5,
      color: colors.textSecondary,
      backgroundColor: colors.screen,
      paddingHorizontal: layout.gutter,
      paddingTop: spacing.md,
      paddingBottom: 6,
      textTransform: "uppercase",
    },
    truncated: {
      fontSize: type.caption,
      color: colors.textMuted,
      textAlign: "center",
      paddingVertical: layout.gutter,
    },
    filterScroll: { flex: 1 },
    filterChips: {
      gap: spacing.sm,
      paddingHorizontal: layout.gutter,
      paddingVertical: spacing.sm,
    },
    filter: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.sm,
      minHeight: control.chip,
      paddingHorizontal: spacing.sm + spacing.xs,
      borderRadius: radius.chip,
      borderWidth: 1,
      borderColor: colors.border,
      outlineWidth: 0,
    },
    filterActive: { backgroundColor: colors.chip, borderColor: colors.chip },
    filterText: { color: colors.text, fontSize: type.caption, fontFamily: font.bold },
    filterTextActive: { color: colors.text, fontSize: type.caption, fontFamily: font.extraBold },
    fab: {
      position: "absolute",
      end: layout.gutter,
      bottom: spacing.md,
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.sm + spacing.xs,
      height: control.tall,
      paddingStart: spacing.md,
      paddingEnd: layout.gutter,
      borderRadius: radius.card,
      backgroundColor: colors.lensSky,
    },
    fabAboveToast: { bottom: spacing.md + control.tall + spacing.sm },
    fabPressed: { opacity: 0.85 },
    fabLabel: { color: colors.onLens, fontSize: type.body, fontFamily: font.extraBold },
    empty: { textAlign: "center", color: colors.textMuted, marginTop: spacing.xxl },
    clearOfToast: { paddingBottom: control.tall + spacing.xl },
    toast: {
      position: "absolute",
      start: layout.gutter,
      end: layout.gutter,
      bottom: spacing.md,
      flexDirection: "row",
      alignItems: "center",
      justifyContent: "space-between",
      backgroundColor: colors.inverseSurface,
      borderRadius: radius.field,
      paddingVertical: layout.cardRow,
      paddingHorizontal: layout.gutter,
    },
    toastText: { flexShrink: 1, color: colors.onInverseSurface, fontSize: type.body },
    toastAction: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
    toastUndo: { color: colors.accent, fontSize: type.body, fontFamily: font.extraBold },
  });
