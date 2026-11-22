import { fireEvent, render } from "@testing-library/react-native";
import React from "react";

const mockReplace = jest.fn();
const mockPush = jest.fn();
const mockMutate = jest.fn();
let mockUser: Record<string, unknown> = {
  id: "me",
  display_name: "Olena",
  phone: "+380671234567",
  reading_language: "uk",
  gender: null,
};
let mockError: unknown = null;

jest.mock("expo-router", () => ({
  useRouter: () => ({ back: jest.fn(), replace: mockReplace, push: mockPush, canGoBack: () => true }),
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: mockUser }),
  useUpdateProfile: () => ({
    mutate: (patch: unknown, options?: { onSuccess?: () => void }) => {
      mockMutate(patch);
      options?.onSuccess?.();
    },
    isPending: false,
    isSuccess: false,
    get error() {
      return mockError;
    },
  }),
}));

import GenderScreen from "@/app/(auth)/gender";
import AboutScreen from "@/app/(auth)/about";
import ProfileScreen from "@/app/(auth)/profile";

beforeEach(() => {
  mockReplace.mockReset();
  mockPush.mockReset();
  mockMutate.mockReset();
  mockUser = { ...mockUser, gender: null };
  mockError = null;
});

describe("the question itself", () => {
  it("offers all three answers, not asking to pick one of two", async () => {
    const view = await render(<GenderScreen />);

    expect(view.getByText("Чоловік")).toBeTruthy();
    expect(view.getByText("Жінка")).toBeTruthy();
    expect(view.getByText("Не вказувати")).toBeTruthy();
  });

  it("says who sees it: nobody", async () => {
    const view = await render(<GenderScreen />);

    expect(view.getByText(/Її ніхто не бачить/)).toBeTruthy();
  });

  it("will not go on until something is chosen", async () => {
    const view = await render(<GenderScreen />);

    await fireEvent.press(view.getByText("Далі"));

    expect(mockMutate).not.toHaveBeenCalled();
  });

  it("saves the answer and goes on into the app", async () => {
    const view = await render(<GenderScreen />);

    await fireEvent.press(view.getByTestId("gender-unspecified"));
    await fireEvent.press(view.getByText("Далі"));

    expect(mockMutate).toHaveBeenCalledWith({ gender: "unspecified" });
    expect(mockReplace).toHaveBeenCalledWith("/");
  });
});

it("comes before the name during sign-up, and leads on to it", async () => {
  mockUser = { ...mockUser, display_name: "" };
  const view = await render(<GenderScreen />);

  await fireEvent.press(view.getByTestId("gender-female"));
  await fireEvent.press(view.getByText("Далі"));

  expect(mockPush).toHaveBeenCalledWith("/(auth)/about");
  mockUser = { ...mockUser, display_name: "Olena" };
});

it("still follows the name for an older account sent here from the app", async () => {
  const view = await render(<AboutScreen />);

  await fireEvent.press(view.getByText("Почати спілкування"));

  expect(mockReplace).toHaveBeenCalledWith("/(auth)/gender");
});

describe("changing it later in the profile", () => {
  it("shows the answer already given", async () => {
    mockUser = { ...mockUser, gender: "male" };
    const view = await render(<ProfileScreen />);

    expect(view.getByTestId("gender-male").props.accessibilityState.selected).toBe(true);
    expect(view.getByTestId("gender-female").props.accessibilityState.selected).toBe(false);
  });

  it("saves a new answer at the tap, with nothing else in the request", async () => {
    mockUser = { ...mockUser, gender: "male" };
    const view = await render(<ProfileScreen />);

    await fireEvent.press(view.getByTestId("gender-female"));

    expect(mockMutate).toHaveBeenCalledWith({ gender: "female" });
  });
});
