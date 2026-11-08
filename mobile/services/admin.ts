import { apiFetch } from "@/services/api";
import type { AdminPerson, AdminUsage, ContentReport, TranslationReport } from "@/types/admin";

export const adminService = {
  people() {
    return apiFetch<AdminPerson[]>("/admin/users", { auth: true });
  },

  usage(days: number) {
    return apiFetch<AdminUsage>(`/admin/usage?days=${days}`, { auth: true });
  },

  translationReports(status: "new" | "reviewed") {
    return apiFetch<TranslationReport[]>(`/admin/translation-reports?status=${status}`, {
      auth: true,
    });
  },

  reviewTranslationReport(reportId: string) {
    return apiFetch<null>(`/admin/translation-reports/${reportId}`, {
      method: "PATCH",
      auth: true,
    });
  },

  contentReports(status: "new" | "reviewed") {
    return apiFetch<ContentReport[]>(`/admin/content-reports?status=${status}`, { auth: true });
  },

  actOnContentReport(reportId: string, action: "dismiss" | "remove" | "ban" | "unban") {
    return apiFetch<null>(`/admin/content-reports/${reportId}/${action}`, {
      method: "POST",
      auth: true,
    });
  },

  contentReportFile(reportId: string) {
    return apiFetch<{ url: string }>(`/admin/content-reports/${reportId}/attachment`, {
      auth: true,
    });
  },

  allow(phone: string, note: string | null) {
    return apiFetch<null>("/admin/allowed-phones", {
      method: "POST",
      body: { phone, note },
      auth: true,
    });
  },

  disallow(phone: string) {
    return apiFetch<null>("/admin/allowed-phones", {
      method: "DELETE",
      body: { phone },
      auth: true,
    });
  },

  appoint(phone: string) {
    return apiFetch<null>("/admin/admins", { method: "POST", body: { phone }, auth: true });
  },

  setAdmin(userId: string, isAdmin: boolean) {
    return apiFetch<null>(`/admin/users/${userId}/admin`, {
      method: "PATCH",
      body: { is_admin: isAdmin },
      auth: true,
    });
  },
};
