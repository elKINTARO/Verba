import { fireEvent, render, waitFor } from "@testing-library/react-native";
import React from "react";

const mockBack = jest.fn();
const mockReplace = jest.fn();
let mockParams: Record<string, string> = {};

jest.mock("expo-router", () => ({
  useRouter: () => ({ back: mockBack, replace: mockReplace, canGoBack: () => true }),
  useLocalSearchParams: () => mockParams,
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

const mockMutate = jest.fn();
jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "u1", display_name: "Ada", reading_language: "en" } }),
  useUpdateProfile: () => ({ mutate: mockMutate, isPending: false, error: null }),
}));

import LanguageScreen from "@/app/(auth)/language";

function completeSave() {
  const [, options] = mockMutate.mock.calls[0];
  options.onSuccess();
}

beforeEach(() => {
  mockBack.mockClear();
  mockReplace.mockClear();
  mockMutate.mockClear();
  mockParams = {};
});

async function pressDone() {
  const { getByText } = await render(<LanguageScreen />);
  fireEvent.press(getByText("Done"));
  await waitFor(() => expect(mockMutate).toHaveBeenCalled());
  completeSave();
}

it("a visit from Settings goes back to Settings", async () => {
  await pressDone();

  expect(mockBack).toHaveBeenCalled();
  expect(mockReplace).not.toHaveBeenCalled();
});

it("keeps the back arrow on the settings picker", async () => {
  const { queryByTestId } = await render(<LanguageScreen />);
  expect(queryByTestId("icon-chevron-back")).not.toBeNull();
});
