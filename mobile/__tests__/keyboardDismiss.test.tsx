import { act, fireEvent, render } from "@testing-library/react-native";
import React from "react";
import { Keyboard } from "react-native";

const mockPush = jest.fn();
jest.mock("expo-router", () => ({
  useRouter: () => ({ push: mockPush, replace: jest.fn(), back: jest.fn(), canGoBack: () => false }),
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

const mockSave = jest.fn();
jest.mock("@/hooks/useAuth", () => ({
  useRequestPhoneCode: () => ({ mutate: jest.fn(), isPending: false, error: null }),
  useSession: () => ({ data: { id: "u1", display_name: "", reading_language: "en" } }),
  useUpdateProfile: () => ({ mutate: mockSave, isPending: false, error: null }),
}));

jest.mock("@/i18n/useT", () => ({
  useT: () => (key: string) => key,
  useUiLang: () => "en",
}));

import AboutScreen from "@/app/(auth)/about";
import PhoneScreen from "@/app/(auth)/phone";
import { CodeInput } from "@/components/CodeInput";

let dismiss: jest.SpyInstance;

beforeEach(() => {
  mockSave.mockClear();
  dismiss = jest.spyOn(Keyboard, "dismiss").mockImplementation(() => {});
});

afterEach(() => {
  dismiss.mockRestore();
});

const type = (input: unknown, text: string) =>
  act(async () => fireEvent.changeText(input as never, text));

describe("the verification code", () => {
  function Harness({ initial = "" }: { initial?: string }) {
    const [code, setCode] = React.useState(initial);
    return <CodeInput value={code} onChange={setCode} length={6} />;
  }

  it("puts the keyboard away on the last digit", async () => {
    const { getByTestId } = await render(<Harness />);

    await type(getByTestId("code-input"), "481592");

    expect(dismiss).toHaveBeenCalledTimes(1);
  });

  it("stays out of the way while the code is still incomplete", async () => {
    const { getByTestId } = await render(<Harness />);

    await type(getByTestId("code-input"), "4815");

    expect(dismiss).not.toHaveBeenCalled();
  });

  it("does not fight someone who taps back in to correct a digit", async () => {
    const { getByTestId } = await render(<Harness initial="481592" />);

    await type(getByTestId("code-input"), "481592");

    expect(dismiss).not.toHaveBeenCalled();
  });
});

describe("the name, which has no length that means finished", () => {
  const submit = (input: unknown) =>
    act(async () => fireEvent(input as never, "submitEditing"));

  it("acts on the keyboard's own done key, which used to do nothing", async () => {
    const { getByPlaceholderText } = await render(<AboutScreen />);
    const input = getByPlaceholderText("placeholder_name");

    await act(async () => fireEvent.changeText(input, "Ada"));
    await submit(input);

    expect(mockSave).toHaveBeenCalledWith(
      expect.objectContaining({ display_name: "Ada" }),
      expect.anything(),
    );
  });

  it("ignores it while the field is empty", async () => {
    const { getByPlaceholderText } = await render(<AboutScreen />);

    await submit(getByPlaceholderText("placeholder_name"));

    expect(mockSave).not.toHaveBeenCalled();
  });

  it("ignores a name that is only spaces", async () => {
    const { getByPlaceholderText } = await render(<AboutScreen />);
    const input = getByPlaceholderText("placeholder_name");

    await act(async () => fireEvent.changeText(input, "   "));
    await submit(input);

    expect(mockSave).not.toHaveBeenCalled();
  });
});

describe("the phone number", () => {
  it("puts the keyboard away once the number is complete", async () => {
    const { getByTestId } = await render(<PhoneScreen />);

    await type(getByTestId("phone-input"), "671234567");

    expect(dismiss).toHaveBeenCalledTimes(1);
  });

  it("says nothing while the number is half typed", async () => {
    const { getByTestId } = await render(<PhoneScreen />);

    await type(getByTestId("phone-input"), "67123");

    expect(dismiss).not.toHaveBeenCalled();
  });

  it("dismisses once after autofill, counting the country's own length", async () => {
    const { getByTestId } = await render(<PhoneScreen />);

    await type(getByTestId("phone-input"), "+33766067844");

    expect(dismiss).toHaveBeenCalledTimes(1);
  });

  it("lets a longer-than-listed number keep going", async () => {
    const { getByTestId, getByText } = await render(<PhoneScreen />);

    await type(getByTestId("phone-input"), "+4915123456789");
    expect(getByText("+49")).toBeTruthy();
    dismiss.mockClear();

    await type(getByTestId("phone-input"), "151234567890");

    expect(dismiss).not.toHaveBeenCalled();
  });
});
