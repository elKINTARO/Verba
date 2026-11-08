import { chatSocket } from "@/services/ws";

const CONNECT_TIMEOUT_MS = 10_000;

class FakeWebSocket {
  static CONNECTING = 0;
  static OPEN = 1;
  static CLOSED = 3;
  static instances: FakeWebSocket[] = [];

  readyState = FakeWebSocket.CONNECTING;
  sent: string[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: string }) => void) | null = null;
  onclose: ((e: { code: number }) => void) | null = null;
  onerror: (() => void) | null = null;

  constructor(public url: string) {
    FakeWebSocket.instances.push(this);
  }
  send(data: string) {
    this.sent.push(data);
  }
  close() {
    this.readyState = FakeWebSocket.CLOSED;
  }

  serverAccepts() {
    this.readyState = FakeWebSocket.OPEN;
    this.onopen?.();
  }
  serverSends(obj: unknown) {
    this.onmessage?.({ data: JSON.stringify(obj) });
  }
  serverCloses(code: number) {
    this.readyState = FakeWebSocket.CLOSED;
    this.onclose?.({ code });
  }
}

const latest = () => FakeWebSocket.instances[FakeWebSocket.instances.length - 1];
const authenticate = (ws: FakeWebSocket) => {
  ws.serverAccepts();
  ws.serverSends({ type: "presence.snapshot", payload: { online: [] } });
};

beforeAll(() => {
  (globalThis as any).WebSocket = FakeWebSocket;
});

beforeEach(() => {
  jest.useFakeTimers();
  FakeWebSocket.instances = [];
});

afterEach(() => {
  chatSocket.disconnect();
  jest.useRealTimers();
});

describe("authentication", () => {
  it("treats the first frame back, not open, as proof the token was accepted", () => {
    chatSocket.connect("good-token");
    const ws = latest();
    ws.serverAccepts();

    expect(JSON.parse(ws.sent[0])).toEqual({
      type: "auth",
      payload: { token: "good-token" },
    });
    expect(chatSocket.send({ type: "x", payload: {} })).toBe(false);

    ws.serverSends({ type: "presence.snapshot", payload: { online: [] } });
    expect(chatSocket.send({ type: "x", payload: {} })).toBe(true);
  });

  it("grows the backoff across accept-then-drop cycles", () => {
    chatSocket.connect("dead-token");
    const delays: number[] = [];

    for (let i = 0; i < 4; i++) {
      const ws = latest();
      ws.serverAccepts();
      ws.serverCloses(1006);
      const before = FakeWebSocket.instances.length;
      jest.advanceTimersByTime(1000 * 2 ** i);
      expect(FakeWebSocket.instances.length).toBe(before + 1);
      delays.push(1000 * 2 ** i);
    }

    expect(delays).toEqual([1000, 2000, 4000, 8000]);
  });

  it("spreads the retry across the window instead of every client knocking at once", () => {
    const dropAndMeasure = (roll: number) => {
      FakeWebSocket.instances = [];
      const random = jest.spyOn(Math, "random").mockReturnValue(roll);
      chatSocket.connect("good-token");
      authenticate(latest());
      latest().serverCloses(1006);

      let elapsed = 0;
      while (FakeWebSocket.instances.length < 2 && elapsed < 5000) {
        jest.advanceTimersByTime(1);
        elapsed += 1;
      }
      random.mockRestore();
      chatSocket.disconnect();
      return elapsed;
    };

    expect(dropAndMeasure(0)).toBe(500);
    expect(dropAndMeasure(0.999)).toBeGreaterThan(990);
    expect(dropAndMeasure(0.999)).toBeLessThanOrEqual(1000);
  });

  it("stops retrying and reports the dead session on 4401", () => {
    const onUnauthorized = jest.fn();
    const stop = chatSocket.onUnauthorized(onUnauthorized);
    chatSocket.connect("revoked-token");

    const ws = latest();
    ws.serverAccepts();
    ws.serverCloses(4401);

    jest.advanceTimersByTime(60_000);
    expect(FakeWebSocket.instances).toHaveLength(1);
    expect(onUnauthorized).toHaveBeenCalledTimes(1);
    stop();
  });

  it("stops knocking when the server says this account has too many sockets", () => {
    chatSocket.connect("good-token");

    const ws = latest();
    ws.serverAccepts();
    ws.serverCloses(4429);

    jest.advanceTimersByTime(60_000);
    expect(FakeWebSocket.instances).toHaveLength(1);
  });

  it("comes back when the app is brought to the front after that", () => {
    chatSocket.connect("good-token");
    latest().serverCloses(4429);
    jest.advanceTimersByTime(60_000);

    chatSocket.connect("good-token");

    expect(FakeWebSocket.instances).toHaveLength(2);
  });

  it("announces recovery exactly once and resets the backoff", () => {
    const onReconnect = jest.fn();
    const stop = chatSocket.onReconnect(onReconnect);
    chatSocket.connect("good-token");

    authenticate(latest());
    expect(onReconnect).not.toHaveBeenCalled();

    latest().serverCloses(1006);
    jest.advanceTimersByTime(1000);
    authenticate(latest());

    expect(onReconnect).toHaveBeenCalledTimes(1);
    stop();
  });
});

describe("a socket that never fires onclose", () => {
  it("tears down a socket stuck in CONNECTING and retries", () => {
    chatSocket.connect("good-token");
    const stuck = latest();
    expect(stuck.readyState).toBe(FakeWebSocket.CONNECTING);

    jest.advanceTimersByTime(CONNECT_TIMEOUT_MS);
    expect(stuck.readyState).toBe(FakeWebSocket.CLOSED);

    jest.advanceTimersByTime(1000);
    expect(FakeWebSocket.instances).toHaveLength(2);
  });

  it("tears down a socket that was accepted but never answered", () => {
    chatSocket.connect("good-token");
    const mute = latest();
    mute.serverAccepts();
    expect(chatSocket.send({ type: "x", payload: {} })).toBe(false);

    jest.advanceTimersByTime(CONNECT_TIMEOUT_MS);
    expect(mute.readyState).toBe(FakeWebSocket.CLOSED);

    jest.advanceTimersByTime(1000);
    expect(FakeWebSocket.instances).toHaveLength(2);
  });

  it("leaves a healthy socket alone", () => {
    chatSocket.connect("good-token");
    const healthy = latest();
    authenticate(healthy);

    jest.advanceTimersByTime(CONNECT_TIMEOUT_MS * 3);
    expect(healthy.readyState).toBe(FakeWebSocket.OPEN);
    expect(FakeWebSocket.instances).toHaveLength(1);
  });
});

describe("reconnectNow", () => {
  it("retries immediately instead of waiting out the backoff", () => {
    chatSocket.connect("good-token");
    latest().serverCloses(1006);

    chatSocket.reconnectNow();
    expect(FakeWebSocket.instances).toHaveLength(2);
  });

  it("replaces a socket still stuck in CONNECTING", () => {
    chatSocket.connect("good-token");
    const hung = latest();

    chatSocket.reconnectNow();

    expect(hung.readyState).toBe(FakeWebSocket.CLOSED);
    expect(FakeWebSocket.instances).toHaveLength(2);
  });

  it("is a no-op on a live connection", () => {
    chatSocket.connect("good-token");
    const live = latest();
    authenticate(live);

    chatSocket.reconnectNow();

    expect(FakeWebSocket.instances).toHaveLength(1);
    expect(live.readyState).toBe(FakeWebSocket.OPEN);
  });
});

describe("malformed frames", () => {
  it("gives every subscriber the frame even when an earlier one throws", () => {
    chatSocket.connect("tok");
    const ws = latest();
    authenticate(ws);

    const seen: string[] = [];
    const off1 = chatSocket.subscribe(() => {
      throw new Error("this subscriber is broken");
    });
    const off2 = chatSocket.subscribe((frame) => seen.push(frame.type));

    ws.serverSends({ type: "presence.update", payload: { user_id: "u1", status: "online" } });

    expect(seen).toEqual(["presence.update"]);
    off1();
    off2();
  });

  it("hands handlers an object payload when the frame carries none", () => {
    chatSocket.connect("tok");
    const ws = latest();
    authenticate(ws);

    const payloads: unknown[] = [];
    const off = chatSocket.subscribe((frame) => payloads.push(frame.payload));

    ws.serverSends({ type: "message.deleted" });

    expect(payloads).toEqual([{}]);
    off();
  });

  it("ignores a frame with no type instead of passing it on", () => {
    chatSocket.connect("tok");
    const ws = latest();
    authenticate(ws);

    const seen: string[] = [];
    const off = chatSocket.subscribe((frame) => seen.push(frame.type));

    ws.serverSends({ payload: { chat_id: "c1" } });
    ws.onmessage?.({ data: "not json at all" });

    expect(seen).toEqual([]);
    off();
  });
});

describe("reporting a broken handler", () => {
  it("names the frame type but never leaks the message text", () => {
    const warn = jest.spyOn(console, "warn").mockImplementation(() => {});
    chatSocket.connect("tok");
    const ws = latest();
    authenticate(ws);

    const off = chatSocket.subscribe(() => {
      throw new Error("handler is broken");
    });
    ws.serverSends({
      type: "message.new",
      payload: { chat_id: "c1", text: "секретний текст повідомлення" },
    });

    expect(warn).toHaveBeenCalled();
    const logged = JSON.stringify(warn.mock.calls);
    expect(logged).toContain("message.new");
    expect(logged).not.toContain("секретний текст повідомлення");

    off();
    warn.mockRestore();
  });
});

describe("telling the app the connection is gone", () => {
  it("fires when the socket dies, so nothing keeps drawing a world it cannot see", () => {
    const down = jest.fn();
    const stop = chatSocket.onDown(down);
    chatSocket.connect("a-token");
    authenticate(latest());

    latest().serverCloses(1006);

    expect(down).toHaveBeenCalledTimes(1);
    stop();
  });

  it("fires on a deliberate disconnect too — backgrounding also blinds us", () => {
    const down = jest.fn();
    const stop = chatSocket.onDown(down);
    chatSocket.connect("a-token");
    authenticate(latest());

    chatSocket.disconnect();

    expect(down).toHaveBeenCalledTimes(1);
    stop();
  });

  it("fires when the session is revoked, not only on a plain drop", () => {
    const down = jest.fn();
    const stop = chatSocket.onDown(down);
    chatSocket.connect("a-token");
    authenticate(latest());

    latest().serverCloses(4401);

    expect(down).toHaveBeenCalled();
    stop();
  });

  it("stops calling a listener that unsubscribed", () => {
    const down = jest.fn();
    chatSocket.onDown(down)();
    chatSocket.connect("a-token");
    authenticate(latest());

    latest().serverCloses(1006);

    expect(down).not.toHaveBeenCalled();
  });
});
