import { readsInOriginal } from "@/services/readsInOriginal";
import type { VoiceTranscript } from "@/types/attachment";
import type { User } from "@/types/user";

export type VoiceTextState =
  | "collapsed"
  | "transcribing"
  | "original_only"
  | "translating"
  | "both"
  | "empty"
  | "failed"
  | "budget"
  | "translation_failed";

export type VoiceTextInput = {
  expanded: boolean;
  transcript: VoiceTranscript | null | undefined;
  user: Pick<User, "reading_language" | "understood_languages"> | null | undefined;
  sourceLang: string;
  translatedText: string | null | undefined;
  translationPending: boolean;
  translationFailed: boolean;
  budgetSpent: boolean;
};

const FINAL_FAILURES = ["voice_too_long", "message_gone"];

export function voiceTextLanguage(transcript: VoiceTranscript | null | undefined, sourceLang: string) {
  return transcript?.language || sourceLang;
}

export function voiceTextState(input: VoiceTextInput): VoiceTextState {
  const { transcript } = input;
  if (!input.expanded) return "collapsed";
  if (input.budgetSpent && transcript?.status !== "done") return "budget";
  if (!transcript || transcript.status === "pending") return "transcribing";
  if (transcript.status === "empty") return "empty";
  if (transcript.status === "failed") return "failed";
  if (input.translatedText) return "both";
  const reads = readsInOriginal(input.user, voiceTextLanguage(transcript, input.sourceLang));
  if (input.translationFailed) return "translation_failed";
  if (reads && !input.translationPending) return "original_only";
  return "translating";
}

export function canRetryTranscript(transcript: VoiceTranscript | null | undefined): boolean {
  return !FINAL_FAILURES.includes(transcript?.failure ?? "");
}

export function canAskTranslation(
  user: Pick<User, "reading_language"> | null | undefined,
  language: string,
): boolean {
  return !!user && user.reading_language !== language;
}

export function needsVoiceTextRequest(input: VoiceTextInput): boolean {
  const state = voiceTextState({ ...input, expanded: true, budgetSpent: false });
  return state === "transcribing" || (state === "translating" && !input.translationPending);
}
