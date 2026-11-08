const memory = new Map<string, string>();

export function readLocal(key: string): string | null {
  try {
    const value = globalThis.localStorage?.getItem(key);
    if (value != null) return value;
  } catch {
  }
  return memory.get(key) ?? null;
}

export function writeLocal(key: string, value: string): void {
  memory.set(key, value);
  try {
    globalThis.localStorage?.setItem(key, value);
  } catch {
  }
}

export function removeLocal(key: string): void {
  memory.delete(key);
  try {
    globalThis.localStorage?.removeItem(key);
  } catch {
  }
}
