import { useMemo } from "react";

import { useSession } from "@/hooks/useAuth";
import { preferredLang } from "@/i18n/preferredLang";
import { isUiLang, translate, type TFunc } from "@/i18n/strings";

export function useUiLang() {
  const { data: user } = useSession();
  return isUiLang(user?.reading_language) ? user.reading_language : preferredLang();
}

export function useT(): TFunc {
  const lang = useUiLang();
  return useMemo(() => (key) => translate(lang, key), [lang]);
}
