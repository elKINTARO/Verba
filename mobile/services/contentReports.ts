import { apiFetch } from "@/services/api";

export type ReportReason = "spam" | "harassment" | "threat" | "hate" | "sexual" | "other";

export const REPORT_REASONS: ReportReason[] = [
  "spam",
  "harassment",
  "threat",
  "hate",
  "sexual",
  "other",
];

export const contentReportsService = {
  report(chatId: string, messageId: string, reason: ReportReason, comment: string | null) {
    return apiFetch<null>(`/chats/${chatId}/messages/${messageId}/report-content`, {
      method: "POST",
      body: { reason, comment },
      auth: true,
    });
  },
};
