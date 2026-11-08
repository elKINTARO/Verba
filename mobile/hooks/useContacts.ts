import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo } from "react";

import { CHATS_KEY } from "@/hooks/useChats";
import { contactsService } from "@/services/contacts";
import type { Chat } from "@/types/chat";
import type { ContactPerson } from "@/types/contact";

export const CONTACTS_KEY = ["contacts"];
export const PHONE_LOOKUP_KEY = ["phone-lookup"];

export const MAX_MISSING_DIGITS = 4;

export function canLookUp(digits: string, country: { digits: number }): boolean {
  const typed = digits.replace(/\D/g, "").length;
  return typed > 0 && typed >= Math.max(5, country.digits - MAX_MISSING_DIGITS);
}

export function useContacts() {
  return useQuery({
    queryKey: CONTACTS_KEY,
    queryFn: () => contactsService.list(),
    select: (data) => data.contacts,
  });
}

export function useAliases(): Map<string, string> {
  const { data } = useContacts();
  return useMemo(() => {
    const map = new Map<string, string>();
    for (const person of data ?? []) {
      const alias = person.alias?.trim();
      if (alias) map.set(person.id, alias);
    }
    return map;
  }, [data]);
}

export function useFindByPhone(phone: string, enabled: boolean) {
  const digits = phone.replace(/\D/g, "");
  return useQuery({
    queryKey: [...PHONE_LOOKUP_KEY, digits],
    queryFn: () => contactsService.findByPhone(digits),
    enabled,
    select: (data) => data.people,
  });
}

function useRefreshBoth() {
  const queryClient = useQueryClient();
  return () => {
    queryClient.invalidateQueries({ queryKey: CONTACTS_KEY });
    queryClient.invalidateQueries({ queryKey: PHONE_LOOKUP_KEY });
  };
}

export function useAddContact() {
  const refresh = useRefreshBoth();
  return useMutation({
    mutationFn: (person: Pick<ContactPerson, "id" | "phone">) =>
      contactsService.add(person.id, person.phone),
    onSuccess: refresh,
  });
}

export function useRenameContact() {
  const refresh = useRefreshBoth();
  return useMutation({
    mutationFn: (v: { userId: string; alias: string | null }) =>
      contactsService.rename(v.userId, v.alias),
    onSuccess: refresh,
  });
}

export function useRemoveContact() {
  const refresh = useRefreshBoth();
  return useMutation({
    mutationFn: (userId: string) => contactsService.remove(userId),
    onSuccess: refresh,
  });
}

export function useContact(userId: string | undefined): ContactPerson | undefined {
  const { data } = useContacts();
  const queryClient = useQueryClient();
  if (!userId) return undefined;

  const known = data?.find((person) => person.id === userId);
  if (known) return known;

  for (const [, page] of queryClient.getQueriesData<{ people: ContactPerson[] }>({
    queryKey: PHONE_LOOKUP_KEY,
  })) {
    const found = page?.people.find((person) => person.id === userId);
    if (found) return found;
  }

  for (const chat of queryClient.getQueryData<Chat[]>(CHATS_KEY) ?? []) {
    const participant = chat.participants.find((p) => p.id === userId);
    if (participant) {
      return {
        id: participant.id,
        display_name: participant.display_name,
        alias: null,
        phone: null,
        reading_language: participant.reading_language,
        avatar_url: participant.avatar_url ?? null,
        is_contact: false,
      };
    }
  }
  return undefined;
}
