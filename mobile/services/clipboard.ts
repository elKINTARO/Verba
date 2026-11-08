import { Clipboard } from "react-native";

export function copyText(text: string): boolean {
  try {
    const result: unknown = Clipboard.setString(text);
    return result !== false;
  } catch {
    return false;
  }
}
