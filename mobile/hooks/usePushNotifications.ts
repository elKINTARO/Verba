import type { NotificationResponse } from "expo-notifications";
import { useRouter } from "expo-router";
import { useEffect } from "react";
import { Platform } from "react-native";

import { useSession } from "@/hooks/useAuth";
import { registerForPush, requestWebNotificationPermission } from "@/services/notifications";
import { loadNotifications } from "@/services/pushModule";

const CHAT_ID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function usePushNotifications() {
  const { data: user } = useSession();
  const router = useRouter();
  const userId = user?.id;

  useEffect(() => {
    if (!userId) return;
    if (Platform.OS === "web") {
      void requestWebNotificationPermission();
      return;
    }
    const notifications = loadNotifications();
    if (!notifications) return;

    notifications.setNotificationHandler({
      handleNotification: async () => ({
        shouldShowBanner: true,
        shouldShowList: true,
        shouldPlaySound: true,
        shouldSetBadge: false,
      }),
    });
    void registerForPush();

    const goToChat = (response: NotificationResponse | null) => {
      const data = response?.notification.request.content.data;
      if (data?.kind === "content_report") {
        router.push("/admin/content-reports");
        return;
      }
      const chatId = data?.chat_id;
      if (typeof chatId === "string" && CHAT_ID_RE.test(chatId)) {
        router.push(`/chat/${chatId}`);
      }
    };

    void notifications.getLastNotificationResponseAsync().then((response) => {
      goToChat(response);
      if (response) notifications.clearLastNotificationResponse();
    });

    const sub = notifications.addNotificationResponseReceivedListener(goToChat);
    return () => sub.remove();
  }, [userId, router]);
}
