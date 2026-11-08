import { fireEvent, render } from "@testing-library/react-native";
import { StyleSheet } from "react-native";

import { CodeInput } from "@/components/CodeInput";
import { PhoneField } from "@/components/PhoneField";
import { SearchField } from "@/components/SearchField";
import { TextField } from "@/components/TextField";
import { COUNTRIES } from "@/constants/countries";
import { control, lightColors, radius } from "@/constants/theme";

jest.mock("@/i18n/useT", () => ({
  useT: () => (key: string) => key,
  useUiLang: () => "uk",
}));

const styleOf = (node: { props: { style?: unknown } }) =>
  StyleSheet.flatten(node.props.style as never) as Record<string, unknown>;

describe("TextField", () => {
  async function renderField(props: Partial<React.ComponentProps<typeof TextField>> = {}) {
    const view = await render(<TextField label="Ім'я" testID="name" {...props} />);
    return { ...view, input: view.getByTestId("name") };
  }

  it("fills the field with the surface tone and rounds it like the mockup", async () => {
    const { input } = await renderField();

    expect(styleOf(input)).toMatchObject({
      backgroundColor: lightColors.field,
      borderRadius: radius.field,
      minHeight: control.field,
    });
  });

  it("shows its label above the field", async () => {
    const { getByText } = await renderField();

    expect(getByText("Ім'я")).toBeTruthy();
  });

  it("outlines the field in the accent while it has focus", async () => {
    const { input, getByTestId } = await renderField();

    expect(styleOf(input).borderColor).toBe("transparent");
    await fireEvent(input, "focus");

    expect(styleOf(getByTestId("name")).borderColor).toBe(lightColors.accent);
  });

  it("outlines the field in red when it holds a mistake", async () => {
    const { input } = await renderField({ error: true });

    expect(styleOf(input).borderColor).toBe(lightColors.danger);
  });

  it("still hands focus and blur to the caller", async () => {
    const onFocus = jest.fn();
    const onBlur = jest.fn();
    const { input } = await renderField({ onFocus, onBlur });

    await fireEvent(input, "focus");
    await fireEvent(input, "blur");

    expect(onFocus).toHaveBeenCalledTimes(1);
    expect(onBlur).toHaveBeenCalledTimes(1);
  });
});

it("sets the label of a text field in spaced capitals", async () => {
  const { getByText } = await render(<TextField label="Ім'я" />);

  expect(styleOf(getByText("Ім'я"))).toMatchObject({ letterSpacing: 1.1, textTransform: "uppercase" });
});

describe("SearchField", () => {
  it("draws the search glyph from the icon set and fills with the field tone", async () => {
    const { getByTestId } = await render(
      <SearchField value="" onChangeText={jest.fn()} placeholder="Пошук" testID="chat-search" />,
    );

    expect(getByTestId("svg-icon-search")).toBeTruthy();
    expect(styleOf(getByTestId("chat-search-field"))).toMatchObject({
      backgroundColor: lightColors.field,
      borderRadius: radius.field,
    });
  });
});

describe("PhoneField", () => {
  const ukraine = COUNTRIES[0];

  it("fills both the country pill and the number with the field tone", async () => {
    const { getByTestId } = await render(
      <PhoneField country={ukraine} digits="" onChange={jest.fn()} />,
    );

    expect(styleOf(getByTestId("phone-input"))).toMatchObject({
      backgroundColor: lightColors.field,
      minHeight: control.field,
    });
  });

  it("shows the little arrow that says the country pill opens a list", async () => {
    const { getByTestId } = await render(
      <PhoneField country={ukraine} digits="" onChange={jest.fn()} />,
    );

    expect(getByTestId("svg-icon-chevron-down")).toBeTruthy();
  });

  it("turns the number's outline red on a mistake", async () => {
    const { getByTestId } = await render(
      <PhoneField country={ukraine} digits="" onChange={jest.fn()} errored />,
    );

    expect(styleOf(getByTestId("phone-input")).borderColor).toBe(lightColors.danger);
  });
});

describe("CodeInput", () => {
  it("is one field that shows the hint it is given", async () => {
    const { getByTestId } = await render(
      <CodeInput value="" onChange={jest.fn()} placeholder="6 цифр" />,
    );

    expect(getByTestId("code-input").props.placeholder).toBe("6 цифр");
  });

  it("shows what is typed as plain text in that one field", async () => {
    const { getByTestId } = await render(<CodeInput value="481" onChange={jest.fn()} />);

    expect(getByTestId("code-input").props.value).toBe("481");
  });

  it("spaces out the digits it holds but not the hint it shows while empty", async () => {
    const empty = await render(<CodeInput value="" onChange={jest.fn()} placeholder="6 цифр" />);
    const filled = await render(<CodeInput value="48" onChange={jest.fn()} placeholder="6 цифр" />);

    expect(styleOf(empty.getByTestId("code-input")).letterSpacing).toBeUndefined();
    expect(styleOf(filled.getByTestId("code-input")).letterSpacing).toBe(2);
  });

  it("outlines the field in red when the code was refused", async () => {
    const { getByTestId } = await render(<CodeInput value="481592" onChange={jest.fn()} invalid />);

    expect(styleOf(getByTestId("code-input")).borderColor).toBe(lightColors.danger);
  });

  it("tints the field once the code is accepted", async () => {
    const { getByTestId } = await render(
      <CodeInput value="481592" onChange={jest.fn()} accepted />,
    );

    expect(styleOf(getByTestId("code-input"))).toMatchObject({
      backgroundColor: lightColors.accentSoft,
      borderColor: lightColors.accent,
    });
  });
});
