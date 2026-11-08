import { render } from "@testing-library/react-native";
import React, { useEffect } from "react";
import { Alert, Platform } from "react-native";

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { reading_language: "uk" } }),
}));

import { useConfirm } from "@/hooks/useConfirm";
import { STRINGS } from "@/i18n/strings";

const QUESTION = STRINGS.admin_revoke_confirm.uk;

function Ask({ action }: { action: () => void }) {
  const confirm = useConfirm();
  useEffect(() => {
    confirm(QUESTION, action, "admin_revoke_access");
  }, [confirm, action]);
  return null;
}

describe("asking before something irreversible", () => {
  it("does nothing when the answer is no", async () => {
    Platform.OS = "web";
    window.confirm = jest.fn(() => false);
    const action = jest.fn();

    await render(<Ask action={action} />);

    expect(window.confirm).toHaveBeenCalledWith(QUESTION);
    expect(action).not.toHaveBeenCalled();
  });

  it("goes ahead when the answer is yes", async () => {
    Platform.OS = "web";
    window.confirm = jest.fn(() => true);
    const action = jest.fn();

    await render(<Ask action={action} />);

    expect(action).toHaveBeenCalled();
  });

  it("still asks on a phone, where window.confirm does not exist", async () => {
    Platform.OS = "ios";
    const alert = jest.spyOn(Alert, "alert").mockImplementation(() => {});
    const action = jest.fn();

    await render(<Ask action={action} />);

    expect(action).not.toHaveBeenCalled();
    const buttons = alert.mock.calls[0][2] ?? [];
    expect(buttons.map((b) => b.style)).toEqual(["cancel", "destructive"]);
    buttons[1].onPress?.();
    expect(action).toHaveBeenCalled();
    alert.mockRestore();
  });
});
