import { useRouter } from "expo-router";

import { AccountActionScreen } from "@/components/AccountActionScreen";
import { useLogoutAll } from "@/hooks/useAuth";
import { useT } from "@/i18n/useT";

export default function LogoutAllScreen() {
  const t = useT();
  const router = useRouter();
  const logoutAll = useLogoutAll();

  return (
    <AccountActionScreen
      icon="laptop-phone"
      heading={t("action_logout_all")}
      question={t("logout_all_confirm")}
      note={t("logout_all_note")}
      actionLabel={t("action_logout_all")}
      pending={logoutAll.isPending}
      error={logoutAll.error}
      onConfirm={() => logoutAll.mutate(undefined, { onSuccess: () => router.replace("/(auth)/phone") })}
    />
  );
}
