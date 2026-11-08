import type { User } from "@/types/user";

export function readsInOriginal(
  user: Pick<User, "reading_language" | "understood_languages"> | null | undefined,
  lang: string,
): boolean {
  if (!user) return false;
  return user.reading_language === lang || (user.understood_languages ?? []).includes(lang);
}
