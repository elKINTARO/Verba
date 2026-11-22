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

  it("fills the field with the sand tone and rounds it like the mockup", async () => {
    const { input } = await renderField();

    expect(styleOf(input)).toMatchObject({
      backgroundColor: lightColors.field,
      borderRadius: radius.entry,
      minHeight: control.entry,
    });
  });

  it("shows its label above the field", async () => {
    const { getByText } = await renderField();

    expect(getByText("Ім'я")).toBeTruthy();
  });

  it("turns white with a sky outline while it has focus", async () => {
    const { input, getByTestId } = await renderField();

    expect(styleOf(input).borderColor).toBe("transparent");
    await fireEvent(input, "focus");

    expect(styleOf(getByTestId("name"))).toMatchObject({
      borderColor: lightColors.lensSky,
      backgroundColor: lightColors.surface,
    });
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

it("sets the label of a text field in plain case, as the mockup does", async () => {
  const { getByText } = await render(<TextField label="Ім'я" />);

  expect(styleOf(getByText("Ім'я")).textTransform).toBeUndefined();
});

describe("SearchField", () => {
  it("draws the search glyph from the icon set and fills with the field tone", async () => {
    const { getByTestId } = await render(
      <SearchField value="" onChangeText={jest.fn()} placeholder="Пошук" testID="chat-search" />,
    );

    expect(getByTestId("svg-icon-search")).toBeTruthy();
    expect(styleOf(getByTestId("chat-search-field"))).toMatchObject({
      backgroundColor: lightColors.field,
      borderRadius: radius.pill,
    });
  });
});

describe("PhoneField", () => {
  const ukraine = COUNTRIES[0];

  it("fills the number with the field tone at the mockup's height", async () => {
    const { getByTestId } = await render(
      <PhoneField country={ukraine} digits="" onChange={jest.fn()} />,
    );

    expect(styleOf(getByTestId("phone-input"))).toMatchObject({
      backgroundColor: lightColors.field,
      minHeight: control.entry,
    });
  });

  it("names the country by its code on a lens tag, not a flag", async () => {
    const { getByText, queryByText } = await render(
      <PhoneField country={ukraine} digits="" onChange={jest.fn()} />,
    );

    expect(getByText("UA")).toBeTruthy();
    expect(queryByText(ukraine.flag)).toBeNull();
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
  it("draws one cell per digit and fills them from what is typed", async () => {
    const { getByTestId, getByText } = await render(<CodeInput value="481" onChange={jest.fn()} />);

    expect(getByTestId("code-cell-5")).toBeTruthy();
    expect(getByTestId("code-input").props.value).toBe("481");
    expect(getByText("4")).toBeTruthy();
    expect(getByText("1")).toBeTruthy();
  });

  it("marks the cell the next digit goes into while the field has focus", async () => {
    const { getByTestId } = await render(<CodeInput value="48" onChange={jest.fn()} />);

    await fireEvent(getByTestId("code-input"), "focus");

    expect(styleOf(getByTestId("code-cell-2")).borderColor).toBe(lightColors.lensSky);
    expect(styleOf(getByTestId("code-cell-3")).borderColor).toBe("transparent");
  });

  it("outlines every cell in red when the code was refused", async () => {
    const { getByTestId } = await render(<CodeInput value="481592" onChange={jest.fn()} invalid />);

    expect(styleOf(getByTestId("code-cell-0")).borderColor).toBe(lightColors.danger);
    expect(styleOf(getByTestId("code-cell-5")).borderColor).toBe(lightColors.danger);
  });

  it("tints the cells once the code is accepted", async () => {
    const { getByTestId } = await render(
      <CodeInput value="481592" onChange={jest.fn()} accepted />,
    );

    expect(styleOf(getByTestId("code-cell-0")).backgroundColor).toBe(lightColors.accentSoft);
  });
});
