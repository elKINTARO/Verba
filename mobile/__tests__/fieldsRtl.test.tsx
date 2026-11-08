import { render } from "@testing-library/react-native";
import { StyleSheet } from "react-native";

import { TextField } from "@/components/TextField";

jest.mock("@/services/layoutDirection", () => ({
  ...jest.requireActual("@/services/layoutDirection"),
  RTL_LAYOUT: true,
}));

it("leaves an Arabic label joined — capitals and letter spacing would break its letters apart", async () => {
  const { getByText } = await render(<TextField label="الاسم" />);

  const style = StyleSheet.flatten(getByText("الاسم").props.style);

  expect(style.letterSpacing).toBeUndefined();
  expect(style.textTransform).toBeUndefined();
});
