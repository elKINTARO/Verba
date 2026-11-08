import { useRouter } from "expo-router";

import { AccountActionScreen } from "@/components/AccountActionScreen";
import { useDeleteAccount } from "@/hooks/useAuth";
import { useT } from "@/i18n/useT";
import { unregisterPush } from "@/services/notifications";

export default function DeleteAccountScreen() {
  const t = useT();
  const router = useRouter();
  const removeAccount = useDeleteAccount();

  const deleteAccount = () =>
    void unregisterPush().finally(() =>
      removeAccount.mutate(undefined, { onSuccess: () => router.replace("/(auth)/phone") }),
    );

  return (
    <AccountActionScreen
      icon="trash"
      tone="danger"
      heading={t("action_delete_account")}
      question={t("delete_account_title")}
      note={t("delete_account_note")}
      actionLabel={t("action_delete_account")}
      pending={removeAccount.isPending}
      error={removeAccount.error}
      onConfirm={deleteAccount}
    />
  );
}
