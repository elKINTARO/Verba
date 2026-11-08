import { fireEvent, render } from "@testing-library/react-native";
import { StyleSheet } from "react-native";

jest.mock("@/hooks/useAuth", () => ({ useSession: () => ({ data: { reading_language: "uk" } }) }));

import { ONBOARDING_STEPS, StepDots } from "@/components/StepDots";
import { StepHeader } from "@/components/StepHeader";
import { lightColors, stepDots } from "@/constants/theme";

const styleOf = (node: { props: { style?: unknown } }) =>
  StyleSheet.flatten(node.props.style as never) as Record<string, unknown>;

it("draws one dot for each step the sign-up really has", async () => {
  const { getAllByTestId } = await render(<StepDots step="phone" />);

  expect(getAllByTestId(/^step-dot-/)).toHaveLength(ONBOARDING_STEPS.length);
  expect(ONBOARDING_STEPS).toEqual(["welcome", "phone", "verify", "about", "gender"]);
});

it("stretches the current dot and paints it and the passed ones in the accent colour", async () => {
  const { getByTestId } = await render(<StepDots step="verify" />);

  expect(styleOf(getByTestId("step-dot-verify"))).toMatchObject({
    width: stepDots.active,
    backgroundColor: lightColors.accent,
  });
  expect(styleOf(getByTestId("step-dot-welcome")).backgroundColor).toBe(lightColors.accent);
  expect(styleOf(getByTestId("step-dot-about"))).toMatchObject({
    width: stepDots.size,
    backgroundColor: lightColors.border,
  });
});

it("tells a screen reader which step this is, without any words", async () => {
  const { getByRole } = await render(<StepDots step="about" />);

  expect(getByRole("progressbar").props.accessibilityValue).toEqual({ min: 1, max: 5, now: 4 });
});

it("shows a back arrow only when there is somewhere to go back to", async () => {
  const onBack = jest.fn();
  const first = await render(<StepHeader step="welcome" />);
  const second = await render(<StepHeader step="phone" onBack={onBack} />);

  expect(first.queryByTestId("step-back")).toBeNull();
  await fireEvent.press(second.getByTestId("step-back"));
  expect(onBack).toHaveBeenCalledTimes(1);
});
