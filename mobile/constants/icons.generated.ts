export type IconPaint = "ink" | "accent";

export type IconNode = {
  tag: "path" | "circle" | "rect";
  props: Record<string, string | number | undefined>;
  stroke?: IconPaint;
  fill?: IconPaint;
};

export type IconDefinition = {
  source: string;
  width: number;
  height: number;
  viewBox: string;
  nodes: IconNode[];
};

export const icons = {
  back: {
    source: "back.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M15 5l-7 7 7 7",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "chevron-right": {
    source: "chevron-right.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M9 5l7 7-7 7",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "chevron-down": {
    source: "chevron-down.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M6 9l6 6 6-6",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "chevron-up": {
    source: "chevron-up.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M6 15l6-6 6 6",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  plus: {
    source: "plus.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M12 5v14M5 12h14",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  search: {
    source: "search.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M4.5 11a6.5 6.5 0 1 0 13 0a6.5 6.5 0 1 0 -13 0M20 20l-4.4-4.4",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  info: {
    source: "info.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0M12 11v5M12 7.5v.01",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  moon: {
    source: "moon.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  contrast: {
    source: "contrast.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0M12 3v18M12 7l4.5-2.4M12 11.5l7-4M12 16l8-4.5",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  sparkles: {
    source: "sparkles.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M12 3l1.8 4.7 4.7 1.8-4.7 1.8L12 16l-1.8-4.7-4.7-1.8 4.7-1.8zM18.5 15l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8z",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  chats: {
    source: "chats.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M5 4h14a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3h-8l-5 3.5V18H5a3 3 0 0 1-3-3V7a3 3 0 0 1 3-3z",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "message-text": {
    source: "message-text.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M5 4h14a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3h-8l-5 3.5V18H5a3 3 0 0 1-3-3V7a3 3 0 0 1 3-3zM7 9.5h10M7 13h6",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  archive: {
    source: "archive.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M4.5 4h15.0a1.5 1.5 0 0 1 1.5 1.5v2.0a1.5 1.5 0 0 1 -1.5 1.5h-15.0a1.5 1.5 0 0 1 -1.5 -1.5v-2.0a1.5 1.5 0 0 1 1.5 -1.5zM5 9v9a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V9M10 13h4",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  download: {
    source: "download.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M12 4v11M7.5 10.5L12 15l4.5-4.5M5 19h14",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "cloud-upload": {
    source: "cloud-upload.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M7 18a4.5 4.5 0 0 1-.5-9 6 6 0 0 1 11.3 1.6A3.8 3.8 0 0 1 17.5 18M12 20v-8M9 14.5l3-3 3 3",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  ban: {
    source: "ban.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0M5.6 5.6l12.8 12.8",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "camera-translate": {
    source: "camera-translate.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M4 8h3l2-3h6l2 3h3a1 1 0 0 1 1 1v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V9a1 1 0 0 1 1-1zM7.7 13.5a2.8 2.8 0 1 0 5.6 0a2.8 2.8 0 1 0 -5.6 0M10.7 13.5a2.8 2.8 0 1 0 5.6 0a2.8 2.8 0 1 0 -5.6 0",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  captions: {
    source: "captions.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M6 5h12a3 3 0 0 1 3 3v8a3 3 0 0 1 -3 3h-12a3 3 0 0 1 -3 -3v-8a3 3 0 0 1 3 -3zM7 10h4M13 10h4M7 14h10",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  lock: {
    source: "lock.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M8 10h8a3 3 0 0 1 3 3v5a3 3 0 0 1 -3 3h-8a3 3 0 0 1 -3 -3v-5a3 3 0 0 1 3 -3zM8 10V7a4 4 0 0 1 8 0v3",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  trash: {
    source: "trash.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M4 7h16M9 7V4.5h6V7M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  device: {
    source: "device.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M9.5 2.5h5.0a2.5 2.5 0 0 1 2.5 2.5v14.0a2.5 2.5 0 0 1 -2.5 2.5h-5.0a2.5 2.5 0 0 1 -2.5 -2.5v-14.0a2.5 2.5 0 0 1 2.5 -2.5zM11 18.5h2",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "font-size": {
    source: "font-size.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M3.5 19l5-14 5 14M5.3 14h6.4M14.5 19l3-8 3 8M15.4 16.5h4.2",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  users: {
    source: "users.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M5.5 8a3.5 3.5 0 1 0 7 0a3.5 3.5 0 1 0 -7 0M3 20a6 6 0 0 1 12 0M16 4.6a3.4 3.4 0 0 1 0 6.8M18 14.3a6 6 0 0 1 3 5.7",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  help: {
    source: "help.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.6M12 17v.01",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  heart: {
    source: "heart.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M12 20s-7.5-4.6-7.5-10.2A4.3 4.3 0 0 1 12 7a4.3 4.3 0 0 1 7.5 2.8C19.5 15.4 12 20 12 20z",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  globe: {
    source: "globe.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0M3 12h18M12 3c2.5 2.6 3.8 5.6 3.8 9s-1.3 6.4-3.8 9c-2.5-2.6-3.8-5.6-3.8-9S9.5 5.6 12 3z",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  logout: {
    source: "logout.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M10 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h4M15 8l4 4-4 4M19 12H9",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "laptop-phone": {
    source: "laptop-phone.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M5 5h9a2 2 0 0 1 2 2v6a2 2 0 0 1 -2 2h-9a2 2 0 0 1 -2 -2v-6a2 2 0 0 1 2 -2zM2 18h12M18.5 9h2.0a1.5 1.5 0 0 1 1.5 1.5v8.0a1.5 1.5 0 0 1 -1.5 1.5h-2.0a1.5 1.5 0 0 1 -1.5 -1.5v-8.0a1.5 1.5 0 0 1 1.5 -1.5z",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "profile-card": {
    source: "profile-card.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M6 5h12a3 3 0 0 1 3 3v8a3 3 0 0 1 -3 3h-12a3 3 0 0 1 -3 -3v-8a3 3 0 0 1 3 -3zM6.5 11a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0 -5 0M5.5 17a3.5 3.5 0 0 1 7 0M15 10h3M15 13.5h3",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  bell: {
    source: "bell.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M6 16v-5a6 6 0 0 1 12 0v5l1.5 2h-15zM10 21h4",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  clock: {
    source: "clock.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0M12 7.5V12l3 2",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  file: {
    source: "file.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M7 3h7l5 5v11a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2zM14 3v5h5",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "check-all": {
    source: "check-all.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M2.5 12.5l4.5 4.5 9-9.5M11.5 16.5l1 1L21.5 8",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  storage: {
    source: "storage.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  phone: {
    source: "phone.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M6.5 3.5h2.8l1.7 4.4-2.1 1.3a11 11 0 0 0 5.9 5.9l1.3-2.1 4.4 1.7v2.8a2 2 0 0 1-2.1 2A16.5 16.5 0 0 1 4.5 5.6a2 2 0 0 1 2-2.1z",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "phone-call": {
    source: "phone-call.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M6.5 3.5h2.8l1.7 4.4-2.1 1.3a11 11 0 0 0 5.9 5.9l1.3-2.1 4.4 1.7v2.8a2 2 0 0 1-2.1 2A16.5 16.5 0 0 1 4.5 5.6a2 2 0 0 1 2-2.1zM15 3a6 6 0 0 1 6 6M15 6.5a2.5 2.5 0 0 1 2.5 2.5",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "chat-dots": {
    source: "chat-dots.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M5 4h14a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3h-8l-5 3.5V18H5a3 3 0 0 1-3-3V7a3 3 0 0 1 3-3zM8 11h.01M12 11h.01M16 11h.01",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  community: {
    source: "community.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M9 8a3 3 0 1 0 6 0a3 3 0 1 0 -6 0M6.5 19a5.5 5.5 0 0 1 11 0M3 10a2 2 0 1 0 4 0a2 2 0 1 0 -4 0M2 18a3.5 3.5 0 0 1 3-3.4M17 10a2 2 0 1 0 4 0a2 2 0 1 0 -4 0M22 18a3.5 3.5 0 0 0-3-3.4",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "address-book": {
    source: "address-book.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M7.5 3h9.0a2.5 2.5 0 0 1 2.5 2.5v13.0a2.5 2.5 0 0 1 -2.5 2.5h-9.0a2.5 2.5 0 0 1 -2.5 -2.5v-13.0a2.5 2.5 0 0 1 2.5 -2.5zM9.5 10a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0 -5 0M8.5 16.5a3.5 3.5 0 0 1 7 0M3 7h2M3 12h2M3 17h2",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  news: {
    source: "news.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M6 4h12a3 3 0 0 1 3 3v10a3 3 0 0 1 -3 3h-12a3 3 0 0 1 -3 -3v-10a3 3 0 0 1 3 -3zM7 8.5h10M7 12h10M7 15.5h6",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  settings: {
    source: "settings.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M4 7h9M17 7h3M4 17h3M11 17h9M13 7a2 2 0 1 0 4 0a2 2 0 1 0 -4 0M7 17a2 2 0 1 0 4 0a2 2 0 1 0 -4 0",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  refresh: {
    source: "refresh.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M20 11a8 8 0 0 0-14.5-4.5L4 8M4 4v4h4M4 13a8 8 0 0 0 14.5 4.5L20 16M20 20v-4h-4",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "shield-check": {
    source: "shield-check.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M12 3l7.5 3v6c0 4.6-3.2 8-7.5 9-4.3-1-7.5-4.4-7.5-9V6zM9 12l2 2 4-4",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "unread-chat": {
    source: "unread-chat.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M14 4H5a3 3 0 0 0-3 3v8a3 3 0 0 0 3 3h1v3.5l5-3.5h8a3 3 0 0 0 3-3v-4M17 5.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0 -5 0",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  target: {
    source: "target.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0M7 12a5 5 0 1 0 10 0a5 5 0 1 0 -10 0M11 12a1 1 0 1 0 2 0a1 1 0 1 0 -2 0",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  verba: {
    source: "verba.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M3 12a6 6 0 1 0 12 0a6 6 0 1 0 -12 0M9 12a6 6 0 1 0 12 0a6 6 0 1 0 -12 0M10.8 10.6L12 13l1.2-2.4",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  close: {
    source: "close.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M6 6l12 12M18 6L6 18",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  check: {
    source: "check.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M5 12.5l4.5 4.5L19 7",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  send: {
    source: "send.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M12 19V6M6 11.5l6-6 6 6",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  mic: {
    source: "mic.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M12 3h0a3 3 0 0 1 3 3v5a3 3 0 0 1 -3 3h0a3 3 0 0 1 -3 -3v-5a3 3 0 0 1 3 -3zM5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  translate: {
    source: "translate.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M3 12a6 6 0 1 0 12 0a6 6 0 1 0 -12 0M9 12a6 6 0 1 0 12 0a6 6 0 1 0 -12 0M10.8 10.6L12 13l1.2-2.4",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  edit: {
    source: "edit.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  pin: {
    source: "pin.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M9 4h6l-1 5 3 3v2H7v-2l3-3zM12 14v6",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  reply: {
    source: "reply.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M9 14L4 9l5-5M4 9h10a6 6 0 0 1 6 6v4",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  copy: {
    source: "copy.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M11 8h6a3 3 0 0 1 3 3v6a3 3 0 0 1 -3 3h-6a3 3 0 0 1 -3 -3v-6a3 3 0 0 1 3 -3zM16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  camera: {
    source: "camera.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M4 8h3l2-3h6l2 3h3a1 1 0 0 1 1 1v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V9a1 1 0 0 1 1-1zM8.5 13a3.5 3.5 0 1 0 7 0a3.5 3.5 0 1 0 -7 0",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  gallery: {
    source: "gallery.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M6 4h12a3 3 0 0 1 3 3v10a3 3 0 0 1 -3 3h-12a3 3 0 0 1 -3 -3v-10a3 3 0 0 1 3 -3zM7.2 10a1.8 1.8 0 1 0 3.6 0a1.8 1.8 0 1 0 -3.6 0M21 16l-5-5-9 9",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  attach: {
    source: "attach.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M20.5 11.5l-8.3 8.3a5 5 0 0 1-7.1-7.1l8.3-8.3a3.3 3.3 0 0 1 4.7 4.7l-8.3 8.3a1.7 1.7 0 0 1-2.4-2.4l7.6-7.6",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  user: {
    source: "user.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M8 8a4 4 0 1 0 8 0a4 4 0 1 0 -8 0M4 21a8 8 0 0 1 16 0",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "gender-male": {
    source: "gender-male.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M5 14a5 5 0 1 0 10 0a5 5 0 1 0 -10 0M13.5 10.5L20 4M15 4h5v5",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "gender-female": {
    source: "gender-female.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M7 9a5 5 0 1 0 10 0a5 5 0 1 0 -10 0M12 14v8M9 19h6",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  minus: {
    source: "minus.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M5 12h14",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  share: {
    source: "share.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M12 3v12M7.5 7.5L12 3l4.5 4.5M5 13v6a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-6",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "arrow-down": {
    source: "arrow-down.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M12 5v13M6 12.5l6 6 6-6",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "close-circle": {
    source: "close-circle.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0M9 9l6 6M15 9l-6 6",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "check-circle": {
    source: "check-circle.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0M8 12.5l3 3 5-6",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "user-plus": {
    source: "user-plus.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M6 8a4 4 0 1 0 8 0a4 4 0 1 0 -8 0M3 21a7 7 0 0 1 14 0M19 8v6M16 11h6",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "user-minus": {
    source: "user-minus.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M6 8a4 4 0 1 0 8 0a4 4 0 1 0 -8 0M3 21a7 7 0 0 1 14 0M16 11h6",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  flag: {
    source: "flag.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M5 21V4M5 4h11l-2 4 2 4H5",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  warning: {
    source: "warning.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M12 4l9 16H3zM12 10v4M12 17v.01",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  more: {
    source: "more.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M12 5v.01M12 12v.01M12 19v.01",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  play: {
    source: "play.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M8 5.5v13a1 1 0 0 0 1.5.9l10-6.5a1 1 0 0 0 0-1.7l-10-6.6A1 1 0 0 0 8 5.5z",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  pause: {
    source: "pause.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M7.5 5h1.0a1.5 1.5 0 0 1 1.5 1.5v11.0a1.5 1.5 0 0 1 -1.5 1.5h-1.0a1.5 1.5 0 0 1 -1.5 -1.5v-11.0a1.5 1.5 0 0 1 1.5 -1.5zM15.5 5h1.0a1.5 1.5 0 0 1 1.5 1.5v11.0a1.5 1.5 0 0 1 -1.5 1.5h-1.0a1.5 1.5 0 0 1 -1.5 -1.5v-11.0a1.5 1.5 0 0 1 1.5 -1.5z",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "radio-on": {
    source: "radio-on.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0M8 12a4 4 0 1 0 8 0a4 4 0 1 0 -8 0",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  "radio-off": {
    source: "radio-off.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  smile: {
    source: "smile.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0M9 9.5v.01M15 9.5v.01M8.5 14a4 4 0 0 0 7 0",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  sad: {
    source: "sad.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0M9 9.5v.01M15 9.5v.01M8.5 16.5a4 4 0 0 1 7 0",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  briefcase: {
    source: "briefcase.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M6 7h12a3 3 0 0 1 3 3v7a3 3 0 0 1 -3 3h-12a3 3 0 0 1 -3 -3v-7a3 3 0 0 1 3 -3zM9 7V5.5A1.5 1.5 0 0 1 10.5 4h3A1.5 1.5 0 0 1 15 5.5V7M3 12.5h18",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  },
  flame: {
    source: "flame.svg",
    width: 24,
    height: 24,
    viewBox: "0 0 24 24",
    nodes: [
      {
        tag: "path",
        props: {
          d: "M12 21a6.5 6.5 0 0 0 6.5-6.5c0-3.5-2.5-5.5-3.5-8.5-1.5 1.5-2 3-2 4.5-1-1-2.5-2.5-2.5-5.5C8 7 5.5 10 5.5 14.5A6.5 6.5 0 0 0 12 21z",
          strokeWidth: 1.75,
          strokeLinecap: "round",
          strokeLinejoin: "round"
        },
        stroke: "ink"
      }
    ]
  }
} satisfies Record<string, IconDefinition>;

export type IconName = keyof typeof icons;
