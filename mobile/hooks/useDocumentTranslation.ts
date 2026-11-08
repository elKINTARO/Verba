import { useMutation, useQueryClient } from "@tanstack/react-query";

import { patchAttachmentTranslation } from "@/hooks/attachmentTranslationCache";
import { requestDocumentTranslation } from "@/services/attachments";
import type { DocumentTranslation } from "@/types/attachment";

export function useDocumentTranslation(chatId: string) {
  const queryClient = useQueryClient();
  return useMutation<DocumentTranslation, Error, { messageId: string; attachmentId: string }>({
    mutationFn: ({ attachmentId }) => requestDocumentTranslation(attachmentId),
    onSuccess: (translation, { messageId, attachmentId }) =>
      patchAttachmentTranslation(queryClient, chatId, messageId, attachmentId, translation),
  });
}
