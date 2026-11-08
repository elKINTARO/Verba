import appJson from "../app.json";
import easJson from "../eas.json";

const expo = appJson.expo;

describe("EAS build profiles", () => {
  it("the preview profile bakes in the API URL", () => {
    const url = easJson.build.preview.env?.EXPO_PUBLIC_API_URL;
    expect(url).toBeTruthy();
    expect(url?.startsWith("https://")).toBe(true);
  });

  it("no profile points at a cleartext URL", () => {
    for (const [name, profile] of Object.entries(easJson.build)) {
      const url = (profile as { env?: Record<string, string> }).env?.EXPO_PUBLIC_API_URL;
      if (url) expect(`${name}:${url.startsWith("https://")}`).toBe(`${name}:true`);
    }
  });
});

it("iOS refuses arbitrary cleartext loads", () => {
  const ats = expo.ios.infoPlist?.NSAppTransportSecurity;
  expect(ats?.NSAllowsArbitraryLoads).toBe(false);
});

it("Android does not switch cleartext traffic back on", () => {
  const android = expo.android as Record<string, unknown>;
  expect(android.usesCleartextTraffic).toBeUndefined();

  const properties = (expo.plugins as unknown[]).find(
    (plugin) => Array.isArray(plugin) && plugin[0] === "expo-build-properties",
  ) as [string, { android?: { usesCleartextTraffic?: boolean } }] | undefined;
  expect(properties?.[1]?.android?.usesCleartextTraffic ?? false).toBe(false);
});

it("the app follows the device appearance", () => {
  expect(expo.userInterfaceStyle).toBe("automatic");
});

describe("the microphone", () => {
  const plugins = expo.plugins as unknown[];
  const options = (name: string) =>
    (plugins.find((p) => Array.isArray(p) && p[0] === name) as [string, Record<string, unknown>])[1];

  it("is asked for by the audio plugin, in words that say why, and Android may record", () => {
    const audio = options("expo-audio");
    expect(String(audio.microphonePermission).trim()).not.toBe("");
    expect(audio.recordAudioAndroid).toBe(true);
  });

  it("is not also asked for by the photo picker", () => {
    expect(options("expo-image-picker").microphonePermission).toBe(false);
  });
});
