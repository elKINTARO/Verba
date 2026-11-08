import { type QueryClient, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { refreshChats } from "@/hooks/useChats";
import { MESSAGES_KEY } from "@/hooks/useMessages";
import { preferredLang } from "@/i18n/preferredLang";
import { ApiError } from "@/services/api";
import { authService } from "@/services/auth";
import { clearToken, COOKIE_SESSION, getToken, setToken } from "@/services/token";
import { forgetVoiceCache } from "@/services/voicePlayback";
import type { AuthResponse, ProfileUpdate, User } from "@/types/user";

export const SESSION_KEY = ["session"];

function forgetAccountData(queryClient: QueryClient) {
  forgetVoiceCache();
  queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== SESSION_KEY[0] });
}

export function forgetSession(queryClient: QueryClient) {
  forgetAccountData(queryClient);
  queryClient.setQueryData(SESSION_KEY, null);
}

export function useSession() {
  return useQuery<User | null>({
    queryKey: SESSION_KEY,
    queryFn: async ({ client }) => {
      if (!COOKIE_SESSION && !(await getToken())) return null;
      try {
        return await authService.getMe();
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
          await clearToken().catch(() => {});
          forgetAccountData(client);
          return null;
        }
        throw err;
      }
    },
  });
}

function usePersistSession() {
  const queryClient = useQueryClient();
  return async (data: AuthResponse) => {
    await setToken(data.access_token);
    queryClient.setQueryData(SESSION_KEY, data.user);
  };
}

export function useRequestPhoneCode() {
  return useMutation({
    mutationFn: (phone: string) => authService.requestPhoneCode(phone, preferredLang()),
  });
}

export function useVerifyPhoneCode() {
  const persist = usePersistSession();
  return useMutation({
    mutationFn: (v: { phone: string; code: string }) =>
      authService.verifyPhoneCode(v.phone, v.code),
    onSuccess: persist,
  });
}

export function useLogout() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: clearToken,
    onSuccess: () => forgetSession(queryClient),
  });
}

export function useLogoutAll() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      await authService.logoutAll();
      await clearToken().catch(() => {});
    },
    onSuccess: () => forgetSession(queryClient),
  });
}

export function useDeleteAccount() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      await authService.deleteAccount();
      await clearToken().catch(() => {});
    },
    onSuccess: () => {
      forgetVoiceCache();
      queryClient.setQueryData(SESSION_KEY, null);
      queryClient.clear();
      queryClient.setQueryData(SESSION_KEY, null);
    },
  });
}

export function useUpdateProfile() {
  const queryClient = useQueryClient();
  return useMutation({
    scope: { id: "profile" },
    mutationFn: (patch: ProfileUpdate) => authService.updateMe(patch),
    onMutate: async (patch) => {
      await queryClient.cancelQueries({ queryKey: SESSION_KEY });
      const previous = queryClient.getQueryData<User>(SESSION_KEY);
      if (previous) queryClient.setQueryData(SESSION_KEY, { ...previous, ...patch });
      return { previous };
    },
    onError: (_err, _patch, context) => {
      if (context?.previous) queryClient.setQueryData(SESSION_KEY, context.previous);
    },
    onSuccess: (user, patch) => {
      queryClient.setQueryData(SESSION_KEY, user);
      if (patch.understood_languages || patch.reading_language) {
        queryClient.invalidateQueries({ queryKey: MESSAGES_KEY });
        refreshChats(queryClient);
      }
    },
  });
}
