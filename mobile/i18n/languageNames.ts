import { LANGUAGES } from "@/constants/languages";

const cache = new Map<string, string>();

function endonym(code: string): string {
  return LANGUAGES.find((l) => l.code === code)?.native ?? code.toUpperCase();
}

export function languageBadge(code: string | null | undefined): string {
  const option = LANGUAGES.find((l) => l.code === code);
  return option ? `${option.flag} ${option.native}` : (code ?? "").toUpperCase();
}

export function languageName(code: string, uiLang: string): string {
  if (!code) return "";
  const key = `${uiLang}:${code}`;
  const hit = cache.get(key);
  if (hit) return hit;

  let name: string;
  try {
    const DisplayNames = (Intl as unknown as { DisplayNames?: any }).DisplayNames;
    name = new DisplayNames([uiLang], { type: "language" }).of(code) || endonym(code);
  } catch {
    name = endonym(code);
  }
  if (name.toLowerCase() === code.toLowerCase()) name = endonym(code);

  cache.set(key, name);
  return name;
}
