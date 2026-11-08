import { apiFetch } from "@/services/api";
import type { PhoneAuthResponse, ProfileUpdate, User } from "@/types/user";

export const authService = {
  requestPhoneCode(phone: string, language: string) {
    return apiFetch<null>("/auth/phone/request-code", {
      method: "POST",
      body: { phone, language },
    });
  },

  verifyPhoneCode(phone: string, code: string) {
    return apiFetch<PhoneAuthResponse>("/auth/phone/verify", {
      method: "POST",
      body: { phone, code },
    });
  },

  getMe() {
    return apiFetch<User>("/users/me", { auth: true });
  },

  updateMe(patch: ProfileUpdate) {
    return apiFetch<User>("/users/me", { method: "PATCH", body: patch, auth: true });
  },

  logoutAll() {
    return apiFetch<null>("/users/me/logout-all", { method: "POST", auth: true });
  },

  deleteAccount() {
    return apiFetch<null>("/users/me", { method: "DELETE", auth: true });
  },
};
