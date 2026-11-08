import { fireEvent, render, waitFor } from "@testing-library/react-native";
import { Text } from "react-native";

import { darkColors, lightColors } from "@/constants/theme";
import { ThemeProvider, useTheme } from "@/hooks/useTheme";
import * as themePref from "@/services/themePref";

jest.mock("@/services/themePref", () => ({
  getThemePreference: jest.fn(async () => "system"),
  setThemePreference: jest.fn(async () => {}),
}));

function Probe() {
  const { colors, setPreference } = useTheme();
  return (
    <>
      <Text testID="surface">{colors.surface}</Text>
      <Text testID="go-dark" onPress={() => setPreference("dark")}>
        dark
      </Text>
      <Text testID="go-light" onPress={() => setPreference("light")}>
        light
      </Text>
    </>
  );
}

async function renderThemed() {
  return render(
    <ThemeProvider>
      <Probe />
    </ThemeProvider>,
  );
}

beforeEach(() => {
  (themePref.getThemePreference as jest.Mock).mockResolvedValue("system");
  (themePref.setThemePreference as jest.Mock).mockClear();
});

it("an explicit choice overrides the scheme and is persisted", async () => {
  const { getByTestId } = await renderThemed();

  fireEvent.press(getByTestId("go-dark"));
  await waitFor(() => expect(getByTestId("surface").props.children).toBe(darkColors.surface));
  expect(themePref.setThemePreference).toHaveBeenCalledWith("dark");

  fireEvent.press(getByTestId("go-light"));
  await waitFor(() => expect(getByTestId("surface").props.children).toBe(lightColors.surface));
  expect(themePref.setThemePreference).toHaveBeenLastCalledWith("light");
});

it("applies a stored preference on mount", async () => {
  (themePref.getThemePreference as jest.Mock).mockResolvedValue("dark");
  const { getByTestId } = await renderThemed();

  await waitFor(() => expect(getByTestId("surface").props.children).toBe(darkColors.surface));
});
