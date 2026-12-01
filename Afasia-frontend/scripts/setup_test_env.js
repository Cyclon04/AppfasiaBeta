/* eslint-disable @typescript-eslint/no-require-imports */
process.env.EXPO_PUBLIC_ASR_MODE = 'DETERMINISTIC_MOCK';
const Module = require('module');
const originalRequire = Module.prototype.require;

// In-memory mock storage for AsyncStorage in CLI tests
const memoryStorage = {};
const mockAsyncStorage = {
  getItem: async (key) => memoryStorage[key] || null,
  setItem: async (key, val) => { memoryStorage[key] = String(val); },
  removeItem: async (key) => { delete memoryStorage[key]; },
  clear: async () => { Object.keys(memoryStorage).forEach((k) => delete memoryStorage[k]); },
};

// Mock expo-av for Node environment
const mockExpoAv = {
  Audio: {
    setAudioModeAsync: async () => {},
    requestPermissionsAsync: async () => ({ granted: true }),
    Sound: {
      createAsync: async (_source, _options, onStatus) => {
        setTimeout(() => {
          onStatus?.({ isLoaded: true, didJustFinish: true });
        }, 50);
        return {
          sound: {
            stopAsync: async () => {},
            unloadAsync: async () => {},
          },
        };
      },
    },
    Recording: class {
      prepareToRecordAsync() {}
      setProgressUpdateInterval() {}
      setOnRecordingStatusUpdate(cb) {
        cb({ metering: -34.0 });
      }
      startAsync() {}
      stopAndUnloadAsync() {}
      getStatusAsync() { return { durationMillis: 1000 }; }
      getURI() { return 'file:///mock_speech.wav'; }
    },
    RecordingOptionsPresets: {
      LOW_QUALITY: {},
      HIGH_QUALITY: {},
    },
  },
};

// Mock expo-speech for Node environment
const mockExpoSpeech = {
  speak: (_text, options) => {
    setTimeout(() => {
      options?.onDone?.();
    }, 50);
  },
  stop: () => {},
  isSpeakingAsync: async () => false,
};

// Mock expo-file-system for Node environment
const mockExpoFileSystem = {
  cacheDirectory: 'file:///mock_cache_dir/',
  getInfoAsync: async () => ({ exists: true }),
  downloadAsync: async (fromUrl, toUri) => ({ uri: toUri, status: 200 }),
  makeDirectoryAsync: async () => {},
};

// Mock expo-local-authentication for Node environment
const mockLocalAuthentication = {
  hasHardwareAsync: async () => false,
  isEnrolledAsync: async () => false,
  supportedAuthenticationTypesAsync: async () => [],
  authenticateAsync: async () => ({ success: true }),
  AuthenticationType: {
    FINGERPRINT: 1,
    FACIAL_RECOGNITION: 2,
    IRIS: 3,
  },
};

Module.prototype.require = function (modulePath) {
  if (modulePath === 'react-native') {
    return require('react-native-web');
  }
  if (modulePath === 'expo-local-authentication') {
    return mockLocalAuthentication;
  }
  if (modulePath === '@react-native-async-storage/async-storage') {
    return mockAsyncStorage;
  }
  if (modulePath === 'expo-av') {
    return mockExpoAv;
  }
  if (modulePath === 'expo-speech') {
    return mockExpoSpeech;
  }
  if (modulePath === 'expo-file-system' || modulePath === 'expo-file-system/legacy') {
    return mockExpoFileSystem;
  }
  if (modulePath === 'expo-font') {
    return {
      useFonts: () => [true, null],
      loadAsync: async () => {},
    };
  }
  if (modulePath.startsWith('@expo/vector-icons')) {
    const React = require('react');
    const MockIcon = (props) => React.createElement('span', props, null);
    MockIcon.font = { Ionicons: 'mock-font' };
    return new Proxy({}, {
      get: () => MockIcon,
    });
  }
  if (modulePath.endsWith('.png') || modulePath.endsWith('.jpg') || modulePath.endsWith('.jpeg')) {
    return modulePath;
  }
  return originalRequire.apply(this, arguments);
};

['.png', '.jpg', '.jpeg', '.gif', '.svg'].forEach((ext) => {
  require.extensions[ext] = (module, filename) => {
    module.exports = filename;
  };
});
