import { apiFetch } from "@/services/api";
import type { VoiceTranscript } from "@/types/attachment";

export const voiceService = {
  requestVoiceText(chatId: string, messageId: string) {
    return apiFetch<VoiceTranscript>(`/chats/${chatId}/messages/${messageId}/voice-text`, {
      method: "POST",
      auth: true,
    });
  },
};
