import type { Attachment } from "@/types/attachment";
import type { UserSummary } from "@/types/user";

export type DeleteScope = "me" | "everyone";

export interface LastMessage {
  id: string;
  sender_id: string;
  original_text: string;
  source_lang?: string | null;
  translated_text?: string | null;
  created_at: string;
  deleted_at: string | null;
  attachment?: Attachment | null;
}

export type StylePreference = "auto" | "business" | "casual" | "blunt" | "gentle";

export interface Chat {
  id: string;
  type: string;
  title: string | null;
  participants: UserSummary[];
  last_message: LastMessage | null;
  unread_count: number;
  style_preference: StylePreference;
  realtime_translation_enabled: boolean;
  others_read_at?: string | null;
  blocked_by_me?: boolean;
  pinned: boolean;
  archived: boolean;
  created_at: string;
}

export interface Reaction {
  emoji: string;
  user_ids: string[];
}

export interface Message {
  id: string;
  chat_id: string;
  sender_id: string;
  source_lang: string;
  original_text: string;
  style: string;
  reply_to_id: string | null;
  created_at: string;
  translated_text: string | null;
  translation_pending?: boolean;
  translation_failed?: boolean;
  voice_budget_spent?: boolean;
  deleted_at: string | null;
  edited_at?: string | null;
  reactions?: Reaction[];
  attachment?: Attachment | null;
}

export type ChatEventKind =
  | "member_added"
  | "member_removed"
  | "member_left"
  | "group_renamed";

export interface ChatEvent {
  id: string;
  chat_id: string;
  actor_id: string;
  actor_name: string;
  target_id?: string | null;
  target_name?: string | null;
  kind: ChatEventKind;
  title?: string | null;
  created_at: string;
}

export interface MessagePage {
  messages: Message[];
  events: ChatEvent[];
  senders?: UserSummary[];
  next_cursor: string | null;
  prev_cursor?: string | null;
}

export interface MessageHit {
  message_id: string;
  chat_id: string;
  sender_id: string;
  text: string;
  created_at: string;
}

export interface SearchResults {
  messages: MessageHit[];
  truncated: boolean;
}

export interface PendingMessage {
  client_msg_id: string;
  text: string;
  created_at: string;
  attempted_at?: string;
  reply_to_id?: string | null;
  attachment?: Attachment | null;
  failed?: boolean;
}
