export const REACTIONS = ["👍", "❤️", "😂", "😮", "😢", "🙏"] as const;

export type Reaction = (typeof REACTIONS)[number];

export const QUICK_REACTION: Reaction = REACTIONS[0];
