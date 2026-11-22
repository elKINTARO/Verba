export type ReadingLanguage =
  | "uk"
  | "fr"
  | "en"
  | "es"
  | "de"
  | "pl"
  | "ru"
  | "it"
  | "nl"
  | "tr"
  | "ro"
  | "ar";

export type Gender = "male" | "female" | "unspecified";

export interface User {
  id: string;
  phone: string | null;
  display_name: string;
  reading_language: string;
  understood_languages: string[];
  realtime_translation_enabled: boolean;
  avatar_url: string | null;
  avatar_preset?: number | null;
  is_admin: boolean;
  manages_people?: boolean;
  voice_messages?: boolean;
  voice_text?: boolean;
  gender?: Gender | null;
}

export interface UserSummary {
  id: string;
  display_name: string;
  reading_language: string;
  avatar_url: string | null;
  avatar_preset?: number | null;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface PhoneAuthResponse extends AuthResponse {
  is_new_user: boolean;
}

export interface ProfileUpdate {
  // 1..14 picks a drawing, 0 goes back to initials.
  avatar_preset?: number;
  display_name?: string;
  reading_language?: ReadingLanguage;
  understood_languages?: ReadingLanguage[];
  realtime_translation_enabled?: boolean;
  gender?: Gender;
}
