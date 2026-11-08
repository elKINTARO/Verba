export interface Country {
  code: string;
  flag: string;
  dial: string;
  name: string;
  groups: number[];
  digits: number;
  trunk: string;
}

export const COUNTRIES: Country[] = [
  { code: "UA", flag: "🇺🇦", dial: "+380", name: "Україна",       groups: [2, 3, 2, 2],    digits: 9,  trunk: "0" },
  { code: "PL", flag: "🇵🇱", dial: "+48",  name: "Polska",         groups: [3, 3, 3],       digits: 9,  trunk: ""  },
  { code: "DE", flag: "🇩🇪", dial: "+49",  name: "Deutschland",    groups: [3, 3, 4],       digits: 10, trunk: "0" },
  { code: "FR", flag: "🇫🇷", dial: "+33",  name: "France",         groups: [1, 2, 2, 2, 2], digits: 9,  trunk: "0" },
  { code: "IT", flag: "🇮🇹", dial: "+39",  name: "Italia",         groups: [3, 3, 4],       digits: 10, trunk: ""  },
  { code: "ES", flag: "🇪🇸", dial: "+34",  name: "España",         groups: [3, 3, 3],       digits: 9,  trunk: ""  },
  { code: "GB", flag: "🇬🇧", dial: "+44",  name: "United Kingdom", groups: [4, 6],          digits: 10, trunk: "0" },
  { code: "US", flag: "🇺🇸", dial: "+1",   name: "United States",  groups: [3, 3, 4],       digits: 10, trunk: "1" },
  { code: "NL", flag: "🇳🇱", dial: "+31",  name: "Nederland",      groups: [1, 4, 4],       digits: 9,  trunk: "0" },
];

export const OTHER_COUNTRY: Country = {
  code: "ZZ",
  flag: "🌐",
  dial: "+",
  name: "",
  groups: [3, 3, 3, 3, 3],
  digits: 8,
  trunk: "",
};

export const DEFAULT_COUNTRY = COUNTRIES[0];

export function digitsOnly(value: string): string {
  return value.replace(/\D/g, "");
}

export function formatNational(digits: string, country: Country): string {
  const parts: string[] = [];
  let rest = digits;
  for (const size of country.groups) {
    if (!rest) break;
    parts.push(rest.slice(0, size));
    rest = rest.slice(size);
  }
  if (rest) parts.push(rest);
  return parts.join(" ");
}

export function toE164(digits: string, country: Country): string {
  const { trunk } = country;
  const national = trunk && digits.startsWith(trunk) ? digits.slice(trunk.length) : digits;
  return `${country.dial}${national}`;
}

function withoutTrunk(digits: string, country: Country): string {
  const { trunk } = country;
  if (!trunk || !digits.startsWith(trunk) || digits.length <= country.digits) return digits;
  return digits.slice(trunk.length);
}

export function parseEntry(text: string, current: Country): { country: Country; digits: string } {
  const digits = digitsOnly(text);
  if (!text.trimStart().startsWith("+") && current !== OTHER_COUNTRY) {
    const own = current.dial.slice(1);
    const national =
      digits.startsWith(own) && digits.length > current.digits ? digits.slice(own.length) : digits;
    return { country: current, digits: withoutTrunk(national, current) };
  }
  if (!digits) return { country: current, digits };

  const match = [...COUNTRIES]
    .sort((a, b) => b.dial.length - a.dial.length)
    .find((c) => digits.startsWith(c.dial.slice(1)));
  if (!match) return { country: OTHER_COUNTRY, digits };

  return { country: match, digits: withoutTrunk(digits.slice(match.dial.length - 1), match) };
}

export function formatE164(e164: string): string {
  const match = [...COUNTRIES]
    .sort((a, b) => b.dial.length - a.dial.length)
    .find((c) => e164.startsWith(c.dial));
  if (!match) return e164;
  const national = formatNational(e164.slice(match.dial.length), match);
  return national ? `${match.dial} ${national}` : match.dial;
}
