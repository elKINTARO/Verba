import { useMutation } from "@tanstack/react-query";

import { messagesService } from "@/services/messages";

export function useReportTranslation() {
  return useMutation({
    mutationFn: ({ messageId, comment }: { messageId: string; comment: string | null }) =>
      messagesService.reportTranslation(messageId, comment),
  });
}
