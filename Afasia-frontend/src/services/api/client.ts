import AsyncStorage from '@react-native-async-storage/async-storage';
import axios, { AxiosInstance } from 'axios';

let isPlatformAndroid = false;
try {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const rn = require('react-native');
  isPlatformAndroid = rn?.Platform?.OS === 'android';
} catch {
  isPlatformAndroid = false;
}

export const STORAGE_KEYS = {
  AUTH_TOKEN: 'appfasia_auth_token',
  ACTIVE_PATIENT_ID: 'appfasia_active_patient_id',
  API_URL: 'appfasia_api_url',
  PARENTAL_OFFLINE_HASH: '@appfasia:parental_offline_hash',
} as const;

let unauthorizedHandler: (() => void) | null = null;
let isHandlingUnauthorized = false;

export const setUnauthorizedHandler = (handler: (() => void) | null): void => {
  unauthorizedHandler = handler;
};

// Default endpoint based on platform or EXPO_PUBLIC_API_URL environment variable
const envApiUrl = process.env.EXPO_PUBLIC_API_URL;

export const DEFAULT_API_URL =
  envApiUrl ||
  (isPlatformAndroid ? 'http://10.0.2.2:8000' : 'http://localhost:8000');

let cachedApiUrl: string = DEFAULT_API_URL;

export const resolveAssetUrl = (path?: string | null): string | null => {
  if (!path) return null;
  if (
    path.startsWith('http://') ||
    path.startsWith('https://') ||
    path.startsWith('file://') ||
    path.startsWith('blob:') ||
    path.startsWith('data:')
  ) {
    return path;
  }
  const cleanPath = path.startsWith('/') ? path.substring(1) : path;
  return `${cachedApiUrl}/${cleanPath}`;
};

export const setApiBaseUrl = async (url: string): Promise<void> => {
  const sanitized = url.trim().replace(/\/+$/, '');
  cachedApiUrl = sanitized;
  await AsyncStorage.setItem(STORAGE_KEYS.API_URL, sanitized);
  apiClient.defaults.baseURL = sanitized;
};

export const getApiBaseUrl = async (): Promise<string> => {
  try {
    const stored = await AsyncStorage.getItem(STORAGE_KEYS.API_URL);
    if (stored) {
      cachedApiUrl = stored;
    }
  } catch {
    // Keep cached default
  }
  return cachedApiUrl;
};

export const apiClient: AxiosInstance = axios.create({
  baseURL: DEFAULT_API_URL,
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request interceptor to attach JWT token, X-Patient-Id, and ensure baseURL is fresh
apiClient.interceptors.request.use(
  async (config) => {
    try {
      const storedUrl = await AsyncStorage.getItem(STORAGE_KEYS.API_URL);
      if (storedUrl && config.baseURL !== storedUrl) {
        cachedApiUrl = storedUrl;
        config.baseURL = storedUrl;
      }
      const token = await AsyncStorage.getItem(STORAGE_KEYS.AUTH_TOKEN);
      if (token && config.headers) {
        config.headers.Authorization = `Bearer ${token}`;
      }
      const activePatientId = await AsyncStorage.getItem(STORAGE_KEYS.ACTIVE_PATIENT_ID);
      if (activePatientId && config.headers && !config.headers['X-Patient-Id']) {
        config.headers['X-Patient-Id'] = activePatientId;
      }
      if (typeof FormData !== 'undefined' && config.data instanceof FormData && config.headers) {
        delete config.headers['Content-Type'];
      }
    } catch {
      // Ignore storage errors in request interceptor
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Response interceptor for unified error formatting & global 401 session cleanup
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error.response?.status;
    const reqUrl = String(error.config?.url || '');
    const isAuthCheckRoute =
      reqUrl.includes('/auth/login') ||
      reqUrl.includes('/auth/register') ||
      reqUrl.includes('/auth/verify-password');
    if (status === 401 && !isAuthCheckRoute && unauthorizedHandler && !isHandlingUnauthorized) {
      isHandlingUnauthorized = true;
      try {
        unauthorizedHandler();
      } finally {
        setTimeout(() => {
          isHandlingUnauthorized = false;
        }, 500);
      }
    }

    const detail = error.response?.data?.detail;
    const formattedDetail = Array.isArray(detail)
      ? detail.map((d: { msg?: string }) => d?.msg || JSON.stringify(d)).join('; ')
      : detail;
    const message =
      formattedDetail ||
      error.response?.data?.message ||
      error.message ||
      'Error de conexión con el servidor';
    return Promise.reject(new Error(String(message)));
  }
);
