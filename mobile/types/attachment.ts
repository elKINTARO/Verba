export interface DocumentTranslation {
  status: string;
  target_lang: string;
  file_name?: string | null;
  content_type?: string | null;
  failure?: string | null;
}

export interface VoiceTranscript {
  status: "pending" | "done" | "empty" | "failed";
  language?: string | null;
  text?: string | null;
  failure?: string | null;
}

export interface Attachment {
  id: string;
  kind: "image" | "file" | "audio";
  file_name: string;
  content_type: string;
  size_bytes: number;
  width?: number | null;
  height?: number | null;
  duration_ms?: number | null;
  translation?: DocumentTranslation | null;
  transcript?: VoiceTranscript | null;
}
