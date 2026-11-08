import { WS_URL } from "@/services/config";
import { reportError } from "@/services/errorReporting";

export interface Frame {
  type: string;
  payload: Record<string, any>;
}

type Listener = (frame: Frame) => void;

export function reportHandlerError(frameType: string, error: unknown): void {
  if (__DEV__) {
    console.warn(`ws handler failed on "${frameType}":`, error);
  }
  reportError(error, { frame_type: frameType });
}

const MAX_BACKOFF_MS = 15_000;
const UNAUTHORIZED_CODE = 4401;
const TOO_MANY_CODE = 4429;

const CONNECT_TIMEOUT_MS = 10_000;

class ChatSocket {
  private ws: WebSocket | null = null;
  private listeners = new Set<Listener>();
  private reconnectListeners = new Set<() => void>();
  private unauthorizedListeners = new Set<() => void>();
  private downListeners = new Set<() => void>();
  private token: string | null = null;
  private attempt = 0;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private connectTimer: ReturnType<typeof setTimeout> | null = null;
  private wanted = false;
  private authenticated = false;

  connect(token: string | null) {
    this.token = token;
    this.wanted = true;
    this.open();
  }

  disconnect() {
    this.wanted = false;
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
    this.attempt = 0;
    if (this.ws) this.abandon(this.ws);
    this.downListeners.forEach((listener) => listener());
  }

  reconnectNow() {
    if (!this.wanted || this.authenticated) return;
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
    if (this.ws) this.abandon(this.ws);
    this.open();
  }

  private abandon(ws: WebSocket) {
    if (this.connectTimer) clearTimeout(this.connectTimer);
    this.connectTimer = null;
    if (this.ws === ws) this.ws = null;
    this.authenticated = false;
    ws.onopen = null;
    ws.onmessage = null;
    ws.onclose = null;
    ws.onerror = null;
    ws.close();
  }

  send(frame: Frame): boolean {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN || !this.authenticated) return false;
    this.ws.send(JSON.stringify(frame));
    return true;
  }

  subscribe(listener: Listener) {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  }

  onReconnect(listener: () => void) {
    this.reconnectListeners.add(listener);
    return () => {
      this.reconnectListeners.delete(listener);
    };
  }

  onDown(listener: () => void) {
    this.downListeners.add(listener);
    return () => {
      this.downListeners.delete(listener);
    };
  }

  onUnauthorized(listener: () => void) {
    this.unauthorizedListeners.add(listener);
    return () => {
      this.unauthorizedListeners.delete(listener);
    };
  }

  private open() {
    if (!this.wanted) return;
    if (this.ws && (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)) {
      return;
    }
    const ws = new WebSocket(`${WS_URL}/ws`);
    this.ws = ws;
    this.authenticated = false;

    if (this.connectTimer) clearTimeout(this.connectTimer);
    this.connectTimer = setTimeout(() => {
      this.connectTimer = null;
      if (this.ws !== ws || this.authenticated) return;
      this.abandon(ws);
      this.scheduleReconnect();
    }, CONNECT_TIMEOUT_MS);

    ws.onopen = () => {
      if (this.ws !== ws) return;
      ws.send(JSON.stringify({ type: "auth", payload: { token: this.token } }));
    };

    ws.onmessage = (event) => {
      if (this.ws !== ws) return;
      if (!this.authenticated) {
        this.authenticated = true;
        if (this.connectTimer) clearTimeout(this.connectTimer);
        this.connectTimer = null;
        const recovered = this.attempt > 0;
        this.attempt = 0;
        if (recovered) this.reconnectListeners.forEach((listener) => listener());
      }
      let frame: Frame;
      try {
        const parsed = JSON.parse(String(event.data));
        if (!parsed || typeof parsed.type !== "string") return;
        frame = { type: parsed.type, payload: parsed.payload ?? {} };
      } catch {
        return;
      }
      this.listeners.forEach((listener) => {
        try {
          listener(frame);
        } catch (error) {
          reportHandlerError(frame.type, error);
        }
      });
    };

    ws.onclose = (event) => {
      if (this.ws !== ws) return;
      this.ws = null;
      this.authenticated = false;
      if (this.connectTimer) clearTimeout(this.connectTimer);
      this.connectTimer = null;
      this.downListeners.forEach((listener) => listener());
      if (event?.code === UNAUTHORIZED_CODE) {
        this.wanted = false;
        this.unauthorizedListeners.forEach((listener) => listener());
        return;
      }
      if (event?.code === TOO_MANY_CODE) {
        this.wanted = false;
        return;
      }
      this.scheduleReconnect();
    };

    ws.onerror = () => {
    };
  }

  private scheduleReconnect() {
    if (!this.wanted || this.timer) return;
    const window = Math.min(1000 * 2 ** this.attempt, MAX_BACKOFF_MS);
    const delay = window / 2 + Math.random() * (window / 2);
    this.attempt += 1;
    this.timer = setTimeout(() => {
      this.timer = null;
      this.open();
    }, delay);
  }
}

export const chatSocket = new ChatSocket();
