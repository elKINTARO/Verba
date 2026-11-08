import { fireEvent, render } from "@testing-library/react-native";
import React, { useState } from "react";

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

import { PhoneField } from "@/components/PhoneField";
import { DEFAULT_COUNTRY, OTHER_COUNTRY, toE164, type Country } from "@/constants/countries";

let entered = "";

function Harness() {
  const [country, setCountry] = useState<Country>(DEFAULT_COUNTRY);
  const [digits, setDigits] = useState("");
  entered = toE164(digits, country);
  return (
    <PhoneField
      country={country}
      digits={digits}
      onChange={(next, typed) => {
        setCountry(next);
        setDigits(typed);
      }}
    />
  );
}

it("offers a way in for a number from a country the list does not have", async () => {
  const view = await render(<Harness />);

  await fireEvent.press(view.getByText("+380"));
  await fireEvent.press(view.getByText(`${OTHER_COUNTRY.flag}  Інша країна  +`));
  await fireEvent.changeText(view.getByTestId("phone-input"), "81 3 1234 5678");

  expect(entered).toBe("+81312345678");
});

it("never turns a foreign number into a Ukrainian one", async () => {
  const view = await render(<Harness />);

  await fireEvent.changeText(view.getByTestId("phone-input"), "+81312345678");

  expect(entered).toBe("+81312345678");
  expect(view.getByText(OTHER_COUNTRY.flag)).toBeTruthy();
});
