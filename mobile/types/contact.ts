export interface ContactPerson {
  id: string;
  display_name: string;
  alias: string | null;
  phone: string | null;
  reading_language: string;
  avatar_url: string | null;
  avatar_preset?: number | null;
  is_contact: boolean;
}

export function personName(person: ContactPerson): string {
  return person.alias?.trim() || person.display_name;
}
