import { useRouter } from "expo-router";

import { AccountActionScreen } from "@/components/AccountActionScreen";
import { useLogout } from "@/hooks/useAuth";
import { useT } from "@/i18n/useT";
import { unregisterPush } from "@/services/notifications";

export default function LogoutScreen() {
  const t = useT();
  const router = useRouter();
  const logout = useLogout();

  const signOut = () =>
    void unregisterPush().finally(() =>
      logout.mutate(undefined, { onSuccess: () => router.replace("/(auth)/phone") }),
    );

  return (
    <AccountActionScreen
      icon="logout"
      heading={t("action_logout")}
      question={t("logout_confirm")}
      note={t("logout_note")}
      actionLabel={t("action_logout")}
      pending={logout.isPending}
      error={logout.error}
      onConfirm={signOut}
    />
  );
}
