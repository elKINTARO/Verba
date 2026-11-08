import { useMutation, useQueryClient } from "@tanstack/react-query";

import { patchVoiceMessage } from "@/hooks/voiceCache";
import { ApiError } from "@/services/api";
import { voiceService } from "@/services/voice";

export function useVoiceText(chatId: string) {
  const queryClient = useQueryClient();
  const patch = (
    messageId: string,
    change: Parameters<typeof patchVoiceMessage>[3],
  ) => patchVoiceMessage(queryClient, chatId, messageId, change);

  return useMutation({
    mutationFn: (messageId: string) => voiceService.requestVoiceText(chatId, messageId),
    onMutate: (messageId) =>
      patch(messageId, (item) =>
        item.attachment?.transcript?.status === "done"
          ? { message: { translation_pending: true, translation_failed: false } }
          : { transcript: { status: "pending" }, message: { voice_budget_spent: false } },
      ),
    onSuccess: (transcript, messageId) =>
      patch(messageId, (item) => {
        const current = item.attachment?.transcript;
        return !current || current.status === "pending" ? { transcript } : {};
      }),
    onError: (error, messageId) =>
      patch(messageId, (item) => {
        if (item.attachment?.transcript?.status === "done") {
          return { message: { translation_pending: false, translation_failed: true } };
        }
        const code = error instanceof ApiError ? error.code : "failed";
        if (code === "voice_budget_spent") {
          return { transcript: null, message: { voice_budget_spent: true } };
        }
        return {
          transcript: { status: "failed", failure: code === "not_found" ? "message_gone" : code },
        };
      }),
  });
}
