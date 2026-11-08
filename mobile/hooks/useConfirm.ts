import { Alert, Platform } from "react-native";

import type { TKey } from "@/i18n/strings";
import { useT } from "@/i18n/useT";

export function useConfirm(): (question: string, action: () => void, confirmLabel: TKey) => void {
  const t = useT();

  return (question, action, confirmLabel) => {
    if (Platform.OS === "web") {
      if (window.confirm(question)) action();
      return;
    }
    Alert.alert(question, undefined, [
      { text: t("action_cancel"), style: "cancel" },
      { text: t(confirmLabel), style: "destructive", onPress: action },
    ]);
  };
}
