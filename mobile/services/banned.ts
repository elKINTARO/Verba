type Listener = () => void;

let banned = false;
const listeners = new Set<Listener>();

export function isBanned(): boolean {
  return banned;
}

export function markBanned(): void {
  if (banned) return;
  banned = true;
  listeners.forEach((listener) => listener());
}

export function clearBanned(): void {
  if (!banned) return;
  banned = false;
  listeners.forEach((listener) => listener());
}

export function subscribeBanned(listener: Listener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
