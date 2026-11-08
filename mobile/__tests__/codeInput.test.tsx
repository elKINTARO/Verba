import { fireEvent, render } from "@testing-library/react-native";
import React from "react";

import { CodeInput } from "@/components/CodeInput";

async function renderInput(value = "", onChange = jest.fn()) {
  const view = await render(<CodeInput value={value} onChange={onChange} />);
  const inputs = view.getAllByTestId("code-input");
  expect(inputs).toHaveLength(1);
  return { ...view, input: inputs[0], onChange };
}

it("renders what is typed in its one field", async () => {
  const { input } = await renderInput("481");

  expect(input.props.value).toBe("481");
});

it("accepts a pasted code in one change", async () => {
  const { input, onChange } = await renderInput();

  fireEvent.changeText(input, "481592");

  expect(onChange).toHaveBeenCalledWith("481592");
});

it("keeps only digits, so an autofilled 'Code: 123456' cannot poison the field", async () => {
  const { input, onChange } = await renderInput();

  fireEvent.changeText(input, "Code: 481-592");

  expect(onChange).toHaveBeenCalledWith("481592");
});

it("never grows past the code length", async () => {
  const { input, onChange } = await renderInput();

  fireEvent.changeText(input, "4815926789");

  expect(onChange).toHaveBeenCalledWith("481592");
});

it("backspaces like one field", async () => {
  const { input, onChange } = await renderInput("4815");

  fireEvent.changeText(input, "481");

  expect(onChange).toHaveBeenCalledWith("481");
});

it("advertises the OS one-time-code autofill", async () => {
  const { input } = await renderInput();

  expect(input.props.textContentType).toBe("oneTimeCode");
  expect(["sms-otp", "one-time-code"]).toContain(input.props.autoComplete);
  expect(input.props.keyboardType).toBe("number-pad");
});
