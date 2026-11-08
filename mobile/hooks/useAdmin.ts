import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { adminService } from "@/services/admin";

export const ADMIN_PEOPLE_KEY = ["admin", "people"];

export const ADMIN_USAGE_DAYS = 30;

export function useAdminPeople() {
  return useQuery({ queryKey: ADMIN_PEOPLE_KEY, queryFn: () => adminService.people() });
}

export function useAdminUsage() {
  return useQuery({
    queryKey: ["admin", "usage", ADMIN_USAGE_DAYS],
    queryFn: () => adminService.usage(ADMIN_USAGE_DAYS),
  });
}

export const ADMIN_REPORTS_KEY = ["admin", "translation-reports"];

export function useTranslationReports(status: "new" | "reviewed") {
  return useQuery({
    queryKey: [...ADMIN_REPORTS_KEY, status],
    queryFn: () => adminService.translationReports(status),
  });
}

export function useReviewTranslationReport() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (reportId: string) => adminService.reviewTranslationReport(reportId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ADMIN_REPORTS_KEY }),
  });
}

export const ADMIN_CONTENT_REPORTS_KEY = ["admin", "content-reports"];

export function useContentReports(status: "new" | "reviewed") {
  return useQuery({
    queryKey: [...ADMIN_CONTENT_REPORTS_KEY, status],
    queryFn: () => adminService.contentReports(status),
  });
}

export function useActOnContentReport() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (v: { reportId: string; action: "dismiss" | "remove" | "ban" | "unban" }) =>
      adminService.actOnContentReport(v.reportId, v.action),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ADMIN_CONTENT_REPORTS_KEY });
      queryClient.invalidateQueries({ queryKey: ADMIN_PEOPLE_KEY });
    },
  });
}

export function useContentReportFile() {
  return useMutation({ mutationFn: (reportId: string) => adminService.contentReportFile(reportId) });
}

function useRefreshPeople() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: ADMIN_PEOPLE_KEY });
}

export function useAllowPhone() {
  const refresh = useRefreshPeople();
  return useMutation({
    mutationFn: (v: { phone: string; note: string | null }) =>
      adminService.allow(v.phone, v.note),
    onSuccess: refresh,
  });
}

export function useDisallowPhone() {
  const refresh = useRefreshPeople();
  return useMutation({
    mutationFn: (phone: string) => adminService.disallow(phone),
    onSuccess: refresh,
  });
}

export function useSetAdmin() {
  const refresh = useRefreshPeople();
  return useMutation({
    mutationFn: (v: { userId: string; isAdmin: boolean }) =>
      adminService.setAdmin(v.userId, v.isAdmin),
    onSuccess: refresh,
  });
}

export function useAppointAdmin() {
  return useMutation({ mutationFn: (phone: string) => adminService.appoint(phone) });
}
