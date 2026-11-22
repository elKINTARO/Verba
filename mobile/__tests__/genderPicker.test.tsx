import { render } from "@testing-library/react-native";
import React from "react";

import { GenderPicker } from "@/components/GenderPicker";
import { STRINGS } from "@/i18n/strings";

jest.mock("@/i18n/useT", () => ({
  useT: () => (key: string) => jest.requireActual("@/i18n/strings").STRINGS[key].uk,
  useUiLang: () => "uk",
}));

it("shows under each choice what it does to a translation", async () => {
  const view = await render(<GenderPicker value="female" onChange={jest.fn()} />);

  expect(view.getByText("«Я прийшов, я написав»")).toBeTruthy();
  expect(view.getByText("«Я прийшла, я написала»")).toBeTruthy();
  expect(view.getByText(STRINGS.gender_unspecified_hint.uk)).toBeTruthy();
});
