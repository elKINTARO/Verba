import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const sourceDir = path.join(root, "assets/verba/icons");
const outFile = path.join(root, "constants/icons.generated.ts");

const SOURCES = {
  "back": "icon-about-5.svg",
  "chevron-right": "icon-about-3.svg",
  "chevron-down": "icon-chevron-down.svg",
  "chevron-up": "icon-translate-arrow.svg",
  "plus": "icon-new-chat.svg",
  "search": "icon-unnamed-fbd096.svg",
  "info": "icon-about-2.svg",
  "moon": "icon-quiet-hours.svg",
  "contrast": "icon-appearance.svg",
  "sparkles": "icon-ai-translate-2.svg",
  "chats": "icon-all-chats.svg",
  "message-text": "icon-notification-text.svg",
  "archive": "icon-archive.svg",
  "download": "icon-autodownload-2.svg",
  "cloud-upload": "icon-backup-2.svg",
  "ban": "icon-blocked-2.svg",
  "camera-translate": "icon-camera-translate.svg",
  "captions": "icon-captions.svg",
  "lock": "icon-code-sms.svg",
  "trash": "icon-delete-account-3.svg",
  "device": "icon-devices.svg",
  "font-size": "icon-font-size.svg",
  "users": "icon-groups.svg",
  "help": "icon-help-2.svg",
  "heart": "icon-invite.svg",
  "globe": "icon-understood-languages.svg",
  "logout": "icon-logout-5.svg",
  "laptop-phone": "icon-logout-all.svg",
  "profile-card": "icon-name-profile.svg",
  "bell": "icon-notifications-2.svg",
  "clock": "icon-online-status.svg",
  "file": "icon-privacy-2.svg",
  "check-all": "icon-read-receipts.svg",
  "storage": "icon-storage-2.svg",
  "phone": "icon-who-can-call-2.svg",
  "phone-call": "icon-tab-calls-2.svg",
  "chat-dots": "icon-tab-chats-2.svg",
  "community": "icon-tab-communities-2.svg",
  "address-book": "icon-tab-contacts-2.svg",
  "news": "icon-tab-news-2.svg",
  "settings": "icon-tab-settings-2.svg",
  "refresh": "icon-tab-updates-2.svg",
  "shield-check": "icon-two-step.svg",
  "unread-chat": "icon-unread.svg",
  "target": "icon-who-can-see-2.svg",
  "verba": "icon-welcome-language.svg",
};

const ACCENT_COLORS = new Set(["#6eaae1", "#4f8fd0"]);
const SHAPES = new Set(["path", "circle", "rect"]);
const DROPPED = new Set(["id", "stroke", "fill"]);

function camel(name) {
  return name.replace(/-([a-z])/g, (_, letter) => letter.toUpperCase());
}

function role(color) {
  if (!color || color === "none") return undefined;
  return ACCENT_COLORS.has(color.toLowerCase()) ? "accent" : "ink";
}

function parse(file, source) {
  const header = source.match(/<svg\b[^>]*>/)[0];
  const viewBox = header.match(/viewBox="([^"]*)"/)[1];
  const [, , width, height] = viewBox.split(/\s+/).map(Number);
  const nodes = [];
  const drawing = source
    .replace(/<defs>[\s\S]*?<\/defs>/g, "")
    .replace(/<g\b([^>]*)>([\s\S]*?)<\/g>/g, (_, attrs, inner) => {
      const dim = attrs.match(/\sopacity="([^"]*)"/);
      if (!dim) return inner;
      return inner.replace(/<(path|circle|rect)\b([^>]*?)(\/?)>/g, (match, tag, rest, end) =>
        /\sopacity=/.test(rest) ? match : `<${tag} opacity="${dim[1]}"${rest}${end}>`,
      );
    });
  for (const [, tag, attrs] of drawing.matchAll(/<(\w+)\b([^>]*?)\/?>/g)) {
    if (tag === "svg" || tag === "g") continue;
    if (!SHAPES.has(tag)) throw new Error(`${file}: unsupported <${tag}>`);
    const all = Object.fromEntries([...attrs.matchAll(/([\w-]+)="([^"]*)"/g)].map(([, k, v]) => [k, v]));
    const props = {};
    for (const [key, value] of Object.entries(all)) {
      if (DROPPED.has(key)) continue;
      props[camel(key)] = /^-?\d+(\.\d+)?$/.test(value) ? Number(value) : value;
    }
    const node = { tag, props };
    const stroke = role(all.stroke);
    const fill = role(all.fill);
    if (stroke) node.stroke = stroke;
    if (fill) node.fill = fill;
    nodes.push(node);
  }
  if (nodes.length === 0) throw new Error(`${file}: no shapes`);
  return { source: file, width, height, viewBox, nodes };
}

const icons = {};
for (const [name, file] of Object.entries(SOURCES)) {
  const full = path.join(sourceDir, file);
  if (!fs.existsSync(full)) throw new Error(`missing source ${file} for ${name}`);
  icons[name] = parse(file, fs.readFileSync(full, "utf8"));
}

const body = JSON.stringify(icons, null, 2).replace(/"([A-Za-z][\w]*)":/g, "$1:").replace(/^(\s*)(\w+-[\w-]+):/gm, '$1"$2":');
const header = `export type IconPaint = "ink" | "accent";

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

`;
fs.writeFileSync(
  outFile,
  `${header}export const icons = ${body} satisfies Record<string, IconDefinition>;\n\nexport type IconName = keyof typeof icons;\n`,
);
console.log(`wrote ${Object.keys(icons).length} icons to ${path.relative(root, outFile)}`);
