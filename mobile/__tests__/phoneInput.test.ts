import {
  COUNTRIES,
  DEFAULT_COUNTRY,
  digitsOnly,
  formatE164,
  formatNational,
  OTHER_COUNTRY,
  parseEntry,
  toE164,
} from "@/constants/countries";

const UA = COUNTRIES.find((c) => c.code === "UA")!;
const FR = COUNTRIES.find((c) => c.code === "FR")!;
const GB = COUNTRIES.find((c) => c.code === "GB")!;

describe("formatNational", () => {
  it("groups a Ukrainian number the way the design shows it", () => {
    expect(formatNational("671234567", UA)).toBe("67 123 45 67");
  });

  it("groups by each country's own pattern", () => {
    expect(formatNational("612345678", FR)).toBe("6 12 34 56 78");
    expect(formatNational("7911123456", GB)).toBe("7911 123456");
  });

  it("formats partial input as it is typed", () => {
    expect(formatNational("6", UA)).toBe("6");
    expect(formatNational("671", UA)).toBe("67 1");
    expect(formatNational("67123", UA)).toBe("67 123");
  });

  it("keeps digits past the pattern instead of hiding them", () => {
    expect(formatNational("6712345678999", UA)).toBe("67 123 45 67 8999");
  });

  it("returns nothing for nothing", () => {
    expect(formatNational("", UA)).toBe("");
  });
});

describe("digitsOnly", () => {
  it("strips everything the phone keypad and autofill can produce", () => {
    expect(digitsOnly("+380 (67) 123-45-67")).toBe("380671234567");
    expect(digitsOnly("67 123 45 67")).toBe("671234567");
  });
});

describe("toE164", () => {
  it("builds what the backend validates against", () => {
    expect(toE164("671234567", UA)).toBe("+380671234567");
    expect(toE164("2025550147", COUNTRIES.find((c) => c.code === "US")!)).toBe("+12025550147");
  });

  it("never carries formatting through", () => {
    const e164 = toE164(digitsOnly("67 123 45 67"), UA);
    expect(e164).toMatch(/^\+[1-9]\d{7,14}$/);
  });
});

describe("parseEntry", () => {
  it("takes the country code off an autofilled number instead of sending it twice", () => {
    const entry = parseEntry("+33766067844", FR);

    expect(entry.digits).toBe("766067844");
    expect(formatNational(entry.digits, entry.country)).toBe("7 66 06 78 44");
    expect(toE164(entry.digits, entry.country)).toBe("+33766067844");
  });

  it("moves the picker to the country the autofilled number actually belongs to", () => {
    const entry = parseEntry("+33 7 66 06 78 44", UA);

    expect(entry.country.code).toBe("FR");
    expect(toE164(entry.digits, entry.country)).toBe("+33766067844");
  });

  it("leaves a number typed without a plus completely alone", () => {
    const US = COUNTRIES.find((c) => c.code === "US")!;
    expect(parseEntry("1234567890", US)).toEqual({ country: US, digits: "1234567890" });
    expect(parseEntry("67 123 45 67", UA)).toEqual({ country: UA, digits: "671234567" });
  });

  it("prefers the longest dial code, so +380 is not read as +38", () => {
    expect(parseEntry("+380671234567", FR).country.code).toBe("UA");
    expect(parseEntry("+12025550147", FR).country.code).toBe("US");
  });

  it("sends a code we do not list as it was written, instead of dialling it inside Ukraine", () => {
    const entry = parseEntry("+81312345678", UA);

    expect(entry.country).toBe(OTHER_COUNTRY);
    expect(toE164(entry.digits, entry.country)).toBe("+81312345678");
  });

  it("recognises a listed country once enough of its code has been typed", () => {
    let entry = parseEntry("+3", UA);
    expect(entry.country).toBe(OTHER_COUNTRY);

    entry = parseEntry(`${formatNational(entry.digits, entry.country)}1`, entry.country);
    expect(entry.country.code).toBe("NL");
    expect(entry.digits).toBe("");
  });

  it("keeps an unlisted number whole as it is typed without its plus", () => {
    const entry = parseEntry("81 312 345 678", OTHER_COUNTRY);

    expect(entry).toEqual({ country: OTHER_COUNTRY, digits: "81312345678" });
  });

  it("reads a Dutch mobile the way people write it at home", () => {
    const NL = COUNTRIES.find((c) => c.code === "NL")!;

    expect(toE164(parseEntry("06 12345678", NL).digits, NL)).toBe("+31612345678");
    expect(formatE164("+31612345678")).toBe("+31 6 1234 5678");
  });

  it("survives a bare plus mid-typing", () => {
    expect(parseEntry("+", UA)).toEqual({ country: UA, digits: "" });
  });

  it("drops the trunk prefix people write at home", () => {
    expect(parseEntry("07 66 06 78 44", FR).digits).toBe("766067844");
    expect(parseEntry("067 123 45 67", UA).digits).toBe("671234567");
    expect(parseEntry("07911 123456", GB).digits).toBe("7911123456");
  });

  it("keeps Italy's leading zero, which is part of the number", () => {
    const IT = COUNTRIES.find((c) => c.code === "IT")!;
    expect(parseEntry("06 123 456 78", IT).digits).toBe("0612345678");
    expect(parseEntry("06 123 456 789", IT).digits).toBe("06123456789");
  });

  it("does not swallow the first key while the number is still being typed", () => {
    for (const typed of ["0", "07", "076", "0766067", "076606784"]) {
      expect(parseEntry(typed, FR).digits).toBe(typed);
    }
  });

  it("drops both the country code and the trunk when someone writes both", () => {
    expect(parseEntry("+33 07 66 06 78 44", UA)).toEqual({
      country: FR,
      digits: "766067844",
    });
  });

  it("strips a country code that arrived without its plus", () => {
    expect(parseEntry("380681827552", UA).digits).toBe("681827552");
    expect(parseEntry("33766067844", FR).digits).toBe("766067844");
  });

  it("only strips the country it is already on, never guesses another", () => {
    const DE = COUNTRIES.find((c) => c.code === "DE")!;
    expect(parseEntry("15123456789", DE).digits).toBe("15123456789");
    const US = COUNTRIES.find((c) => c.code === "US")!;
    expect(parseEntry("12025550147", US).digits).toBe("2025550147");
  });

  it("still leaves a national number of the right length untouched", () => {
    expect(parseEntry("671234567", UA).digits).toBe("671234567");
    expect(parseEntry("766067844", FR).digits).toBe("766067844");
  });

  it("leaves an already-correct number alone", () => {
    expect(parseEntry("766067844", FR).digits).toBe("766067844");
    expect(parseEntry("+33766067844", UA).digits).toBe("766067844");
  });

  it("round-trips every country through its own trunk prefix", () => {
    for (const country of COUNTRIES) {
      if (!country.trunk) continue;
      const national = "5".repeat(country.digits);
      expect(parseEntry(country.trunk + national, country).digits).toBe(national);
    }
  });

  it("round-trips every country: what we display can be re-entered unchanged", () => {
    for (const country of COUNTRIES) {
      const e164 = toE164("5".repeat(country.digits), country);
      const entry = parseEntry(formatE164(e164), DEFAULT_COUNTRY);
      expect(toE164(entry.digits, entry.country)).toBe(e164);
    }
  });
});

describe("the country list", () => {
  it("defaults to Ukraine, matching the design", () => {
    expect(DEFAULT_COUNTRY.code).toBe("UA");
  });

  it("has no duplicate dial codes, which would make the picker ambiguous", () => {
    const dials = COUNTRIES.map((c) => c.dial);
    expect(new Set(dials).size).toBe(dials.length);
  });

  it("declares a digit count consistent with its own grouping", () => {
    for (const country of COUNTRIES) {
      const grouped = country.groups.reduce((sum, n) => sum + n, 0);
      expect(grouped).toBe(country.digits);
    }
  });

  it("produces a valid E.164 number for every country at full length", () => {
    for (const country of COUNTRIES) {
      const full = "5".repeat(country.digits);
      expect(toE164(full, country)).toMatch(/^\+[1-9]\d{7,14}$/);
    }
  });
});

describe("formatE164", () => {
  it("makes a stored number readable again, as the verify screen shows it", () => {
    expect(formatE164("+380671234567")).toBe("+380 67 123 45 67");
    expect(formatE164("+12025550147")).toBe("+1 202 555 0147");
  });

  it("round-trips whatever the phone screen produced", () => {
    for (const country of COUNTRIES) {
      const digits = "5".repeat(country.digits);
      const shown = formatE164(toE164(digits, country));
      expect(digitsOnly(shown)).toBe(digitsOnly(toE164(digits, country)));
    }
  });

  it("has no dial code that is a prefix of another", () => {
    for (const a of COUNTRIES) {
      for (const b of COUNTRIES) {
        if (a === b) continue;
        expect(`${a.code} dial ${a.dial} shadows ${b.code} ${b.dial}`).toBe(
          b.dial.startsWith(a.dial)
            ? `no shadowing between ${a.code} and ${b.code}`
            : `${a.code} dial ${a.dial} shadows ${b.code} ${b.dial}`,
        );
      }
    }
  });

  it("leaves an unknown country's number alone rather than mis-grouping it", () => {
    expect(formatE164("+81312345678")).toBe("+81312345678");
  });

  it("does not crash on an empty or partial value", () => {
    expect(formatE164("")).toBe("");
    expect(formatE164("+380")).toBe("+380");
  });
});

describe("a half-typed number in the form people write at home", () => {
  const IT = COUNTRIES.find((c) => c.code === "IT")!;

  it("goes on the wire without the domestic prefix, or it matches nobody", () => {
    expect(toE164("050123", UA)).toBe("+38050123");
    expect(toE164("06123", FR)).toBe("+336123");
    expect(toE164("07911", GB)).toBe("+447911");
  });

  it("still shows what was typed — the field must not eat the first key", () => {
    expect(parseEntry("050123", UA).digits).toBe("050123");
    expect(parseEntry("06123", FR).digits).toBe("06123");
  });

  it("leaves Italy's leading zero alone, there it is part of the number", () => {
    expect(toE164("0612345678", IT)).toBe("+390612345678");
  });

  it("agrees with the full number, whichever way it was reached", () => {
    expect(toE164("0501234567", UA)).toBe(toE164("501234567", UA));
    expect(toE164(parseEntry("0501234567", UA).digits, UA)).toBe("+380501234567");
  });
});
