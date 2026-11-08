import { apiFetch } from "@/services/api";
import type { ContactPerson } from "@/types/contact";

export const contactsService = {
  list() {
    return apiFetch<{ contacts: ContactPerson[] }>("/contacts", { auth: true });
  },

  findByPhone(phone: string) {
    return apiFetch<{ people: ContactPerson[] }>("/contacts/search", {
      method: "POST",
      body: { phone },
      auth: true,
    });
  },

  add(userId: string, phone: string | null) {
    return apiFetch<ContactPerson>("/contacts", {
      method: "POST",
      body: { user_id: userId, phone },
      auth: true,
    });
  },

  rename(userId: string, alias: string | null) {
    return apiFetch<ContactPerson>(`/contacts/${userId}`, {
      method: "PATCH",
      body: { alias },
      auth: true,
    });
  },

  remove(userId: string) {
    return apiFetch<null>(`/contacts/${userId}`, { method: "DELETE", auth: true });
  },
};
