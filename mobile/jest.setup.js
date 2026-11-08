require("react-native-reanimated").setUpTests();

jest.mock("expo-secure-store", () => {
  const store = new Map();
  return {
    getItemAsync: jest.fn(async (k) => (store.has(k) ? store.get(k) : null)),
    setItemAsync: jest.fn(async (k, v) => void store.set(k, v)),
    deleteItemAsync: jest.fn(async (k) => void store.delete(k)),
  };
});

jest.mock("expo-constants", () => ({ expoConfig: { hostUri: "127.0.0.1:8081" } }));

jest.mock("expo-notifications", () => ({
  setNotificationChannelAsync: jest.fn(async () => {}),
  setNotificationHandler: jest.fn(),
  scheduleNotificationAsync: jest.fn(async () => "notification-id"),
  getPermissionsAsync: jest.fn(async () => ({ granted: true })),
  requestPermissionsAsync: jest.fn(async () => ({ granted: true })),
  getExpoPushTokenAsync: jest.fn(async () => ({ data: "ExponentPushToken[jest]" })),
  addNotificationResponseReceivedListener: jest.fn(() => ({ remove: jest.fn() })),
  getLastNotificationResponseAsync: jest.fn(async () => null),
  clearLastNotificationResponse: jest.fn(),
  setBadgeCountAsync: jest.fn(async () => true),
  getPresentedNotificationsAsync: jest.fn(async () => []),
  dismissNotificationAsync: jest.fn(async () => {}),
  AndroidImportance: { HIGH: 4 },
}));

jest.mock("@expo/vector-icons/Ionicons", () => {
  const { View } = require("react-native");
  const React = require("react");
  return {
    __esModule: true,
    default: ({ name, ...rest }) => React.createElement(View, { testID: `icon-${name}`, ...rest }),
  };
});
jest.mock("@expo/vector-icons/MaterialCommunityIcons", () => {
  const { View } = require("react-native");
  const React = require("react");
  return {
    __esModule: true,
    default: ({ name, ...rest }) => React.createElement(View, { testID: `icon-${name}`, ...rest }),
  };
});

jest.mock("@/services/measure", () => ({
  measureInWindow: (_node, then) => then({ x: 40, y: 300, width: 220, height: 60 }),
}));

jest.mock("react-native-safe-area-context", () => ({
  SafeAreaProvider: ({ children }) => children,
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

jest.mock("expo-audio", () => ({
  useAudioRecorder: jest.fn(),
  useAudioRecorderState: jest.fn(),
  useAudioPlayer: jest.fn(() => ({
    replace: jest.fn(),
    play: jest.fn(),
    pause: jest.fn(),
    seekTo: jest.fn(async () => {}),
  })),
  useAudioPlayerStatus: jest.fn(() => ({ currentTime: 0, didJustFinish: false, playing: false })),
  createAudioPlayer: jest.fn(),
  setAudioModeAsync: jest.fn(async () => {}),
  requestRecordingPermissionsAsync: jest.fn(async () => ({ granted: true, canAskAgain: true })),
  getRecordingPermissionsAsync: jest.fn(async () => ({ granted: true, canAskAgain: true })),
  AudioModule: {
    requestRecordingPermissionsAsync: jest.fn(async () => ({ granted: true, canAskAgain: true })),
  },
  RecordingPresets: { HIGH_QUALITY: {}, LOW_QUALITY: {} },
  IOSOutputFormat: { MPEG4AAC: "aac " },
  AudioQuality: { MIN: 0, LOW: 32, MEDIUM: 64, HIGH: 96, MAX: 127 },
}));
