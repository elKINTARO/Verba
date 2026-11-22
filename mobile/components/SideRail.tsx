import { LinearGradient } from "expo-linear-gradient";
import { useRouter } from "expo-router";
import type { BottomTabBarProps } from "expo-router/js-tabs";
import { Pressable, StyleSheet, View } from "react-native";

import { Avatar } from "@/components/Avatar";
import { Icon } from "@/components/Icon";
import { Logo } from "@/components/Logo";
import type { IconName } from "@/constants/icons.generated";
import { avatar, radius, spacing, welcome } from "@/constants/theme";
import { useSession } from "@/hooks/useAuth";

export const RAIL_WIDTH = 76;
const ITEM = 48;
const LOGO = 40;

const ICONS: Record<string, IconName> = { index: "chats", contacts: "users", settings: "settings" };

// The wide-screen navigation: a narrow night-navy strip with the logo on top,
// one icon per section and your own picture at the bottom, as in the web board.
// Icons alone keep it narrow; each still carries its name for screen readers
// and as a hover hint on the web.
export function SideRail({ state, descriptors, navigation, insets }: BottomTabBarProps) {
  const { data: user } = useSession();
  const router = useRouter();

  return (
    <View
      testID="side-rail"
      accessibilityRole="tablist"
      style={[styles.rail, { paddingTop: insets.top + spacing.lg, paddingBottom: insets.bottom + spacing.lg }]}
    >
      <LinearGradient
        colors={[welcome.railTop, welcome.background]}
        style={styles.fill}
        pointerEvents="none"
      />
      <LinearGradient
        colors={[welcome.fadeFrom, welcome.railGlow]}
        style={styles.glow}
        pointerEvents="none"
      />
      <View style={styles.logo}>
        <Logo size={LOGO} night />
      </View>

      {state.routes.map((route, index) => {
        const focused = state.index === index;
        const title = descriptors[route.key]?.options.title ?? route.name;
        const onPress = () => {
          const event = navigation.emit({ type: "tabPress", target: route.key, canPreventDefault: true });
          if (!focused && !event.defaultPrevented) navigation.navigate(route.name, route.params);
        };
        return (
          <Pressable
            key={route.key}
            testID={`rail-${route.name}`}
            accessibilityRole="tab"
            accessibilityLabel={title}
            accessibilityState={{ selected: focused }}
            // @ts-expect-error react-native-web turns this into a native tooltip.
            title={title}
            onPress={onPress}
            style={({ pressed, hovered }: { pressed: boolean; hovered?: boolean }) => [
              styles.item,
              !focused && (pressed || hovered) && styles.itemHover,
            ]}
          >
            {focused ? (
              <LinearGradient
                colors={[welcome.ownTo, welcome.sky]}
                start={{ x: 0.3, y: 0 }}
                end={{ x: 0.7, y: 1 }}
                style={styles.fill}
              />
            ) : null}
            <Icon
              name={ICONS[route.name] ?? "chats"}
              size={24}
              color={focused ? welcome.background : welcome.muted}
            />
          </Pressable>
        );
      })}

      <View style={styles.spacer} />

      {user ? (
        <Pressable
          testID="rail-me"
          accessibilityRole="button"
          accessibilityLabel={user.display_name}
          onPress={() => router.push("/(auth)/profile")}
        >
          <Avatar name={user.display_name} size={avatar.compact} preset={user.avatar_preset ?? undefined} />
        </Pressable>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  rail: {
    width: RAIL_WIDTH,
    alignItems: "center",
    gap: spacing.sm,
    backgroundColor: welcome.background,
    overflow: "hidden",
    zIndex: 0,
  },
  fill: { ...StyleSheet.absoluteFill, zIndex: -1 },
  glow: { position: "absolute", start: 0, end: 0, bottom: 0, height: "40%", zIndex: -1 },
  logo: { marginBottom: spacing.md },
  item: {
    width: ITEM,
    height: ITEM,
    borderRadius: radius.optionTile,
    alignItems: "center",
    justifyContent: "center",
    overflow: "hidden",
    zIndex: 0,
    outlineWidth: 0,
  },
  itemHover: { backgroundColor: welcome.glass },
  spacer: { flex: 1 },
});
