import AsyncStorage from '@react-native-async-storage/async-storage';
import {
  Guardian,
  GuardianUpdateRequest,
  LoginRequest,
  RegisterRequest,
  TokenResponse,
} from '../../types/auth';
import { apiClient, STORAGE_KEYS } from './client';

const SESSION_SCOPED_EXACT_KEYS = [
  STORAGE_KEYS.AUTH_TOKEN,
  STORAGE_KEYS.ACTIVE_PATIENT_ID,
  STORAGE_KEYS.PARENTAL_OFFLINE_HASH,
  '@appfasia:telemetry_outbox_queue',
  'appfasia_offline_telemetry_queue',
  '@appfasia:tutor_notes_outbox',
  '@appfasia:notifications_muted',
];

const SESSION_SCOPED_PREFIXES = [
  '@appfasia:cached_recipe:',
  'appfasia_draft_telemetry_',
  'appfasia_draft_meta_',
];

/**
 * Deterministic salted FNV-1a/mix digest for offline guardian password verification
 * when the device has no connectivity. Not a substitute for server-side bcrypt.
 */
function computeOfflinePasswordDigest(identifier: string, password: string): string {
  const input = `appfasia-gate:${identifier.trim().toLowerCase()}:${password}`;
  let h1 = 0x811c9dc5;
  let h2 = 0x9e3779b9;
  for (let i = 0; i < input.length; i++) {
    const ch = input.charCodeAt(i);
    h1 ^= ch;
    h1 = Math.imul(h1, 0x01000193);
    h2 ^= ch + ((i + 1) * 31);
    h2 = Math.imul(h2, 0x85ebca6b);
  }
  return `${(h1 >>> 0).toString(16).padStart(8, '0')}${(h2 >>> 0).toString(16).padStart(8, '0')}`;
}

async function storeOfflinePasswordDigest(email: string | undefined, password: string): Promise<void> {
  if (!email || !password) return;
  try {
    const digest = computeOfflinePasswordDigest(email, password);
    await AsyncStorage.setItem(STORAGE_KEYS.PARENTAL_OFFLINE_HASH, digest);
  } catch {
    // Ignore storage errors
  }
}

export const authService = {
  async register(data: RegisterRequest): Promise<TokenResponse> {
    const response = await apiClient.post<TokenResponse>('/api/v1/auth/register', data);
    if (response.data.access_token) {
      await AsyncStorage.setItem(STORAGE_KEYS.AUTH_TOKEN, response.data.access_token);
      await storeOfflinePasswordDigest(data.email, data.password);
    }
    return response.data;
  },

  async login(data: LoginRequest): Promise<TokenResponse> {
    const response = await apiClient.post<TokenResponse>('/api/v1/auth/login', data);
    if (response.data.access_token) {
      await AsyncStorage.setItem(STORAGE_KEYS.AUTH_TOKEN, response.data.access_token);
      await storeOfflinePasswordDigest(data.email, data.password);
    }
    return response.data;
  },

  async getMe(): Promise<Guardian> {
    const response = await apiClient.get<Guardian & { guardian_id?: string }>('/api/v1/auth/me');
    const raw = response.data;
    return {
      ...raw,
      id: raw.id || raw.guardian_id || 'GRD_DEMO_DEFAULT',
      guardian_id: raw.guardian_id || raw.id || 'GRD_DEMO_DEFAULT',
    };
  },

  async updateProfile(data: GuardianUpdateRequest): Promise<Guardian> {
    const response = await apiClient.put<Guardian & { guardian_id?: string }>(
      '/api/v1/auth/me',
      data
    );
    const raw = response.data;
    if (data.new_password) {
      await storeOfflinePasswordDigest(raw.email || data.email, data.new_password);
    }
    return {
      ...raw,
      id: raw.id || raw.guardian_id || 'GRD_DEMO_DEFAULT',
      guardian_id: raw.guardian_id || raw.id || 'GRD_DEMO_DEFAULT',
    };
  },

  async verifyPassword(password: string, email?: string): Promise<boolean> {
    try {
      const response = await apiClient.post<{ verified: boolean }>('/api/v1/auth/verify-password', {
        password,
      });
      const ok = !!response.data?.verified;
      if (ok && email) {
        await storeOfflinePasswordDigest(email, password);
      }
      return ok;
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message.toLowerCase() : '';
      const isNetworkFailure =
        msg.includes('network') ||
        msg.includes('timeout') ||
        msg.includes('econnrefused') ||
        msg.includes('conexión');

      if (!isNetworkFailure && email) {
        try {
          const loginRes = await this.login({ email, password });
          return !!loginRes.access_token;
        } catch {
          return false;
        }
      }

      // Offline fallback: verify against locally cached salted digest for this guardian
      if (email) {
        try {
          const storedDigest = await AsyncStorage.getItem(STORAGE_KEYS.PARENTAL_OFFLINE_HASH);
          if (storedDigest) {
            return storedDigest === computeOfflinePasswordDigest(email, password);
          }
        } catch {
          // Ignore storage error
        }
      }
      return false;
    }
  },

  async logout(): Promise<void> {
    try {
      const allKeys = await AsyncStorage.getAllKeys();
      const prefixedKeys = allKeys.filter((k) =>
        SESSION_SCOPED_PREFIXES.some((prefix) => k.startsWith(prefix))
      );
      const keysToRemove = Array.from(new Set([...SESSION_SCOPED_EXACT_KEYS, ...prefixedKeys]));
      await AsyncStorage.multiRemove(keysToRemove);
    } catch {
      await AsyncStorage.removeItem(STORAGE_KEYS.AUTH_TOKEN);
      await AsyncStorage.removeItem(STORAGE_KEYS.ACTIVE_PATIENT_ID);
      await AsyncStorage.removeItem(STORAGE_KEYS.PARENTAL_OFFLINE_HASH);
    }
  },

  async getStoredToken(): Promise<string | null> {
    return AsyncStorage.getItem(STORAGE_KEYS.AUTH_TOKEN);
  },
};
