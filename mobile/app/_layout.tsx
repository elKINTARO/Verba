import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useFonts } from "expo-font";
import { Stack, useRouter, useSegments } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { StatusBar } from "expo-status-bar";
import { useEffect } from "react";
import { ActivityIndicator, Platform, StyleSheet, Text, View } from "react-native";
import { GestureHandlerRootView } from "react-native-gesture-handler";

import { BannedScreen } from "@/components/BannedScreen";
import { PrimaryButton } from "@/components/PrimaryButton";
import { fontFiles } from "@/constants/fonts";
import { type, type ThemeColors, font } from "@/constants/theme";
import { useSession } from "@/hooks/useAuth";
import { useBanned } from "@/hooks/useBanned";
import { useChatSocket } from "@/hooks/useChatSocket";
import { usePushNotifications } from "@/hooks/usePushNotifications";
import { ThemeProvider, useTheme, useThemedStyles } from "@/hooks/useTheme";
import { useUnreadBadge } from "@/hooks/useUnreadBadge";
import { useT, useUiLang } from "@/i18n/useT";
import { retryOnce } from "@/services/api";
import { API_BASE_URL, apiConfigError } from "@/services/config";
import { initErrorReporting, reportError } from "@/services/errorReporting";
import { applyLayoutDirection, WEB_DIRECTION_PROPS } from "@/services/layoutDirection";
import { keepAppInsideVisualViewport } from "@/services/visualViewport";

initErrorReporting();
keepAppInsideVisualViewport();
void SplashScreen.preventAutoHideAsync();

if (apiConfigError) {
  reportError(new Error(apiConfigError), { kind: "config" });
}

const SIGN_IN_SCREENS = new Set(["welcome", "phone", "verify"]);

const rootStyles = StyleSheet.create({ root: { flex: 1 } });

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: retryOnce } },
});

export function RootNavigator() {
  return useBanned() ? <BannedScreen /> : <SignedInNavigator />;
}

function SignedInNavigator() {
  const { data: user, isLoading, isError, refetch } = useSession();
  const segments = useSegments();
  const router = useRouter();
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);

  useChatSocket();
  usePushNotifications();
  useUnreadBadge();

  const uiLang = useUiLang();
  const [group, screen = ""] = segments as string[];
  const justSignedIn = !!user && group === "(auth)" && SIGN_IN_SCREENS.has(screen);
  useEffect(() => {
    if (!isLoading && !justSignedIn) applyLayoutDirection(uiLang);
  }, [uiLang, isLoading, justSignedIn]);

  useEffect(() => {
    if (isLoading) return;
    const inAuthGroup = segments[0] === "(auth)";
    if (user === null && !inAuthGroup) {
      router.replace(Platform.OS === "web" ? "/(auth)/welcome" : "/(auth)/phone");
      return;
    }
    if (user && !user.display_name.trim() && !inAuthGroup) {
      router.replace("/(auth)/about");
      return;
    }
    if (user && user.gender === null && !inAuthGroup) {
      router.replace("/(auth)/gender");
    }
  }, [user, isLoading, segments, router]);

  if (isLoading) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator />
      </View>
    );
  }

  if (isError && !user) {
    return (
      <View style={styles.centered}>
        <Text style={styles.title}>{t("error_network")}</Text>
        {__DEV__ ? <Text style={styles.detail}>{API_BASE_URL}</Text> : null}
        <View style={styles.button}>
          <PrimaryButton title={t("action_retry")} onPress={() => refetch()} />
        </View>
      </View>
    );
  }

  return (
    <Stack
      screenOptions={{ headerShown: false, contentStyle: { backgroundColor: colors.screen } }}
    />
  );
}

function ThemedStatusBar() {
  const { scheme } = useTheme();
  return <StatusBar style={scheme === "dark" ? "light" : "dark"} />;
}

function ConfigError({ message }: { message: string }) {
  const styles = useThemedStyles(makeStyles);
  return (
    <View style={styles.centered}>
      <Text style={styles.title}>This build is misconfigured</Text>
      <Text style={styles.detail}>{message}</Text>
    </View>
  );
}

export default function RootLayout() {
  const [fontsLoaded, fontError] = useFonts(fontFiles);
  const ready = fontsLoaded || !!fontError;

  useEffect(() => {
    if (ready) void SplashScreen.hideAsync();
  }, [ready]);

  if (!ready) return null;

  return (
    <GestureHandlerRootView style={rootStyles.root} {...WEB_DIRECTION_PROPS}>
      <QueryClientProvider client={queryClient}>
        <ThemeProvider>
          {/* Checked before RootNavigator mounts, so no hook fires and no request is
              attempted against a URL we already know is unusable. */}
          {apiConfigError ? <ConfigError message={apiConfigError} /> : <RootNavigator />}
          <ThemedStatusBar />
        </ThemeProvider>
      </QueryClientProvider>
    </GestureHandlerRootView>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    centered: {
      flex: 1,
      alignItems: "center",
      justifyContent: "center",
      padding: 24,
      backgroundColor: colors.screen,
    },
    title: { fontSize: type.entry, fontFamily: font.bold, color: colors.text },
    detail: { fontSize: type.caption, color: colors.textMuted, marginTop: 6 },
    button: { alignSelf: "stretch", marginTop: 20 },
  });
