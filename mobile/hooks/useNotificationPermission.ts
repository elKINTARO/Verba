import { useCallback, useEffect, useRef, useState } from "react";
import { AppState, Linking } from "react-native";

import {
  readNotificationPermission,
  registerForPush,
  type NotificationPermission,
} from "@/services/notifications";

export function useNotificationPermission() {
  const [permission, setPermission] = useState<NotificationPermission | null>(null);
  const wasGranted = useRef<boolean | null>(null);
  const mounted = useRef(true);

  const check = useCallback(async () => {
    const next = await readNotificationPermission();
    if (!mounted.current || !next) return;
    if (next.granted && wasGranted.current === false) void registerForPush();
    wasGranted.current = next.granted;
    setPermission(next);
  }, []);

  useEffect(() => {
    mounted.current = true;
    void check();
    const subscription = AppState.addEventListener("change", (state) => {
      if (state === "active") void check();
    });
    return () => {
      mounted.current = false;
      subscription.remove();
    };
  }, [check]);

  const turnOn = useCallback(async () => {
    if (permission && !permission.granted && permission.canAskAgain) {
      await registerForPush();
      wasGranted.current = null;
      await check();
      return;
    }
    await Linking.openSettings().catch(() => {});
  }, [permission, check]);

  return { permission, turnOn };
}
