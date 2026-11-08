import type { ReadingLanguage } from "@/types/user";

export interface LanguageOption {
  code: ReadingLanguage;
  flag: string;
  native: string;
  english: string;
}

export const LANGUAGES: LanguageOption[] = [
  { code: "uk", flag: "🇺🇦", native: "Українська", english: "Ukrainian" },
  { code: "en", flag: "🇬🇧", native: "English", english: "English" },
  { code: "fr", flag: "🇫🇷", native: "Français", english: "French" },
  { code: "es", flag: "🇪🇸", native: "Español", english: "Spanish" },
  { code: "de", flag: "🇩🇪", native: "Deutsch", english: "German" },
  { code: "pl", flag: "🇵🇱", native: "Polski", english: "Polish" },
  { code: "ru", flag: "🇷🇺", native: "Русский", english: "Russian" },
  { code: "it", flag: "🇮🇹", native: "Italiano", english: "Italian" },
  { code: "nl", flag: "🇳🇱", native: "Nederlands", english: "Dutch" },
  { code: "tr", flag: "🇹🇷", native: "Türkçe", english: "Turkish" },
  { code: "ro", flag: "🇷🇴", native: "Română", english: "Romanian" },
  { code: "ar", flag: "🇸🇦", native: "العربية", english: "Arabic" },
];
