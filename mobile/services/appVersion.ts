import Constants from "expo-constants";
import * as Updates from "expo-updates";

export function appVersion(): string {
  const version = `Verba ${Constants.expoConfig?.version ?? ""}`.trim();
  const update = Updates.isEmbeddedLaunch ? null : Updates.updateId;
  return update ? `${version} · ${update.slice(0, 8)}` : version;
}
