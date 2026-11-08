import { useMutation, useQueryClient } from "@tanstack/react-query";

import { BLOCKED_KEY } from "@/hooks/useBlocks";
import { CHATS_KEY } from "@/hooks/useChats";
import { blocksService } from "@/services/blocks";
import { contentReportsService, type ReportReason } from "@/services/contentReports";

export type ContentReportInput = {
  chatId: string;
  messageId: string;
  authorId: string;
  reason: ReportReason;
  comment: string | null;
  alsoBlock: boolean;
};

export function useReportContent() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (v: ContentReportInput) => {
      await contentReportsService.report(v.chatId, v.messageId, v.reason, v.comment);
      if (!v.alsoBlock) return { blockFailed: false };
      try {
        await blocksService.block(v.authorId);
      } catch {
        return { blockFailed: true };
      }
      queryClient.invalidateQueries({ queryKey: BLOCKED_KEY });
      queryClient.invalidateQueries({ queryKey: CHATS_KEY });
      return { blockFailed: false };
    },
  });
}
