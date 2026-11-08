export interface ComposerKey {
  key: string;
  shiftKey?: boolean;
  isComposing?: boolean;
}

export function shouldSendOnEnter(event: ComposerKey, hasHardwareKeyboard: boolean): boolean {
  if (event.key !== "Enter") return false;
  if (event.shiftKey) return false;
  if (event.isComposing) return false;
  return hasHardwareKeyboard;
}

export function hasHardwareKeyboard(): boolean {
  if (typeof window === "undefined" || !window.matchMedia) return false;
  return window.matchMedia("(pointer: fine)").matches;
}
