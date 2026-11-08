export interface UsageModel {
  model: string;
  translations: number;
  cached: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number | null;
}

export interface UsageDay {
  day: string;
  translations: number;
  cost_usd: number;
}

export interface AdminUsage {
  since: string;
  translations: number;
  documents: number;
  cached: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  saved_usd: number;
  unpriced_translations: number;
  models: UsageModel[];
  daily: UsageDay[];
}

export interface TranslationReport {
  id: string;
  source_lang: string;
  target_lang: string;
  style: string;
  original_text: string;
  translated_text: string;
  comment: string | null;
  created_at: string;
  reviewed_at: string | null;
}

export interface ReportedLine {
  sender: string;
  sent_at: string;
  source_lang: string;
  original_text: string;
  translated_text: string | null;
}

export interface ContentReport {
  id: string;
  reason: string;
  comment: string | null;
  status: "open" | "dismissed" | "removed" | "banned";
  reporter_name: string;
  reported_name: string;
  author_banned: boolean;
  can_unban: boolean;
  message: ReportedLine;
  context: ReportedLine[];
  attachment: { kind: string; file_name: string } | null;
  file_available: boolean;
  created_at: string;
  reviewed_at: string | null;
}

export interface AdminPerson {
  phone: string | null;
  note: string | null;
  has_access: boolean;
  has_account: boolean;
  user_id: string | null;
  display_name: string | null;
  is_admin: boolean;
}
