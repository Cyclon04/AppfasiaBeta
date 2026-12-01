import AsyncStorage from '@react-native-async-storage/async-storage';
import * as FileSystem from 'expo-file-system/legacy';
import { apiClient, resolveAssetUrl } from '../api/client';
import { SessionRecipe } from '../../types/recipe';
import { TelemetryEvent, TelemetryLog } from '../../types/telemetry';

const OUTBOX_STORAGE_KEY = '@appfasia:telemetry_outbox_queue';
const LEGACY_OUTBOX_KEY = 'appfasia_offline_telemetry_queue';
const TUTOR_NOTES_OUTBOX_KEY = '@appfasia:tutor_notes_outbox';
const CACHED_RECIPE_PREFIX = '@appfasia:cached_recipe:';
const DRAFT_EVENTS_PREFIX = 'appfasia_draft_telemetry_';
const DRAFT_META_PREFIX = 'appfasia_draft_meta_';
const DAILY_DOSAGE_PREFIX = '@appfasia:daily_dosage:';

let isPlatformWeb = typeof window !== 'undefined';
let rnAppState: { addEventListener?: (type: string, handler: (state: string) => void) => unknown } | null = null;
try {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const rn = require('react-native');
  if (rn?.Platform?.OS) {
    isPlatformWeb = rn.Platform.OS === 'web';
  }
  rnAppState = rn?.AppState || null;
} catch {
  isPlatformWeb = true;
}

export interface OutboxSyncResult {
  syncedCount: number;
  remainingCount: number;
}

export interface QueuedTutorNoteItem {
  id: string;
  patientId: string;
  tags: string[];
  milestones: string[];
  note: string;
  queuedAtUnix: number;
}

export interface DraftSessionMeta {
  sessionId: string;
  patientId: string;
  startTimeUnix: number;
  ambientSnrReadings: number[];
  minigamesTriggered: number;
  tutorContextTags?: string[];
  tutorReportedMilestones?: string[];
}

const DOSAGE_LIMITS_BY_LEVEL: Record<number, number> = {
  1: 720,
  2: 720,
  3: 1080,
  4: 1500,
  5: 1500,
};

const MAX_OUTBOX_RETRIES = 4;

function isPermanentClientError(err: unknown): boolean {
  const anyErr = err as { response?: { status?: number }; message?: string };
  const status = anyErr?.response?.status;
  if (typeof status === 'number' && status >= 400 && status < 500 && status !== 408 && status !== 429) {
    return true;
  }
  const msg = String(anyErr?.message || '').toLowerCase();
  return msg.includes('status code 400') || msg.includes('status code 403') || msg.includes('status code 404') || msg.includes('status code 422');
}

export class OfflineSyncManager {
  private static autoSyncRegistered = false;
  private static isSyncInProgress = false;
  private static activeSessionId: string | null = null;

  public static setActiveSessionId(sessionId: string | null): void {
    this.activeSessionId = sessionId;
  }

  private static getTodayKey(): string {
    const now = new Date();
    const yyyy = now.getFullYear();
    const mm = String(now.getMonth() + 1).padStart(2, '0');
    const dd = String(now.getDate()).padStart(2, '0');
    return `${yyyy}-${mm}-${dd}`;
  }

  public static getDailyDosageLimitForLevel(level: number): number {
    return DOSAGE_LIMITS_BY_LEVEL[level] || 720;
  }

  public static async recordDailyDosageSeconds(
    patientId: string,
    durationSec: number
  ): Promise<void> {
    if (!patientId || durationSec <= 0) return;
    try {
      const key = `${DAILY_DOSAGE_PREFIX}${patientId}:${this.getTodayKey()}`;
      const existing = await this.getDailyDosageUsedSeconds(patientId);
      const updated = existing + Math.round(durationSec);
      await AsyncStorage.setItem(key, String(updated));
    } catch {
      // Ignore storage error
    }
  }

  public static async getDailyDosageUsedSeconds(patientId: string): Promise<number> {
    if (!patientId) return 0;
    try {
      const key = `${DAILY_DOSAGE_PREFIX}${patientId}:${this.getTodayKey()}`;
      const raw = await AsyncStorage.getItem(key);
      const parsed = raw ? parseInt(raw, 10) : 0;
      return Number.isFinite(parsed) && parsed > 0 ? parsed : 0;
    } catch {
      return 0;
    }
  }

  /**
   * Registers background->foreground and browser online event listeners
   * to flush offline telemetry and tutor notes automatically.
   */
  public static registerAutoSync(): void {
    if (this.autoSyncRegistered) return;
    this.autoSyncRegistered = true;

    const triggerFlush = () => {
      void this.flushAllPending();
    };

    if (typeof window !== 'undefined' && typeof window.addEventListener === 'function') {
      window.addEventListener('online', triggerFlush);
    }

    if (rnAppState && typeof rnAppState.addEventListener === 'function') {
      try {
        rnAppState.addEventListener('change', (nextState: string) => {
          if (nextState === 'active') {
            triggerFlush();
          }
        });
      } catch {
        // Ignore in headless CLI environments
      }
    }
  }

  public static async flushAllPending(): Promise<OutboxSyncResult> {
    if (this.isSyncInProgress) {
      const pending = await this.getPendingOutbox();
      return { syncedCount: 0, remainingCount: pending.length };
    }
    this.isSyncInProgress = true;
    try {
      await this.recoverOrphanDrafts(this.activeSessionId || undefined);
      await this.syncPendingTutorNotes();
      return await this.syncPendingOutbox();
    } finally {
      this.isSyncInProgress = false;
    }
  }

  private static getCacheFilename(url: string): string {
    const sanitized = url.replace(/[^a-zA-Z0-9._-]/g, '_');
    return sanitized.length > 80 ? sanitized.substring(sanitized.length - 80) : sanitized;
  }

  public static async cacheAssetLocally(url?: string): Promise<string | undefined> {
    if (!url || url.trim().length === 0) return undefined;

    if (url.startsWith('file://') || url.startsWith('data:') || url.startsWith('blob:')) {
      return url;
    }

    const fullUrl = resolveAssetUrl(url);
    if (!fullUrl) return url;

    if (isPlatformWeb || !FileSystem.cacheDirectory) {
      return fullUrl;
    }

    try {
      const cacheDir = `${FileSystem.cacheDirectory}appfasia_media_cache/`;
      const dirInfo = await FileSystem.getInfoAsync(cacheDir);
      if (!dirInfo.exists) {
        await FileSystem.makeDirectoryAsync(cacheDir, { intermediates: true });
      }

      const filename = this.getCacheFilename(fullUrl);
      const localFileUri = `${cacheDir}${filename}`;

      const fileInfo = await FileSystem.getInfoAsync(localFileUri);
      if (fileInfo.exists) {
        return localFileUri;
      }

      const downloadResult = await FileSystem.downloadAsync(fullUrl, localFileUri);
      if (downloadResult.status === 200) {
        return downloadResult.uri;
      }
      return fullUrl;
    } catch (err) {
      console.warn(`[OfflineSyncManager] Failed caching asset ${url}:`, err);
      return fullUrl;
    }
  }

  public static async prefetchSessionAssets(recipe: SessionRecipe): Promise<SessionRecipe> {
    const clonedRecipe: SessionRecipe = JSON.parse(JSON.stringify(recipe));

    for (const activity of clonedRecipe.activities) {
      const cfg = activity.config;

      if (cfg.display_image_url) {
        cfg.display_image_url =
          (await this.cacheAssetLocally(cfg.display_image_url)) || cfg.display_image_url;
      }
      if (cfg.audio_stimulus_url) {
        cfg.audio_stimulus_url =
          (await this.cacheAssetLocally(cfg.audio_stimulus_url)) || cfg.audio_stimulus_url;
      }
      if (cfg.instruction_audio_url) {
        cfg.instruction_audio_url =
          (await this.cacheAssetLocally(cfg.instruction_audio_url)) || cfg.instruction_audio_url;
      }
      if (cfg.scaffolding_audio_url) {
        cfg.scaffolding_audio_url =
          (await this.cacheAssetLocally(cfg.scaffolding_audio_url)) || cfg.scaffolding_audio_url;
      }

      if (cfg.options && cfg.options.length > 0) {
        for (const opt of cfg.options) {
          if (opt.image_url) {
            opt.image_url = (await this.cacheAssetLocally(opt.image_url)) || opt.image_url;
          }
        }
      }

      if (cfg.fallback_ts_options && cfg.fallback_ts_options.length > 0) {
        for (const fb of cfg.fallback_ts_options) {
          if (fb.image_url) {
            fb.image_url = (await this.cacheAssetLocally(fb.image_url)) || fb.image_url;
          }
        }
      }

      if (cfg.categorizable_items && cfg.categorizable_items.length > 0) {
        for (const ci of cfg.categorizable_items) {
          if (ci.image_url) {
            ci.image_url = (await this.cacheAssetLocally(ci.image_url)) || ci.image_url;
          }
        }
      }

      if (cfg.categories && cfg.categories.length > 0) {
        for (const cat of cfg.categories) {
          if (cat.image_url) {
            cat.image_url = (await this.cacheAssetLocally(cat.image_url)) || cat.image_url;
          }
        }
      }
    }

    if (clonedRecipe.contingency_minigame?.config) {
      const miniCfg = clonedRecipe.contingency_minigame.config as Record<string, unknown>;
      if (Array.isArray(miniCfg.pairs)) {
        for (const pair of miniCfg.pairs as Array<Record<string, unknown>>) {
          if (typeof pair.image_url === 'string') {
            pair.image_url = (await this.cacheAssetLocally(pair.image_url)) || pair.image_url;
          }
          if (typeof pair.audio_url === 'string') {
            pair.audio_url = (await this.cacheAssetLocally(pair.audio_url)) || pair.audio_url;
          }
        }
      }
    }

    return clonedRecipe;
  }

  // -------------------------------------------------------------
  // CACHED SESSION RECIPES (OFFLINE KIDS SESSION CONTINUITY)
  // -------------------------------------------------------------

  public static async saveCachedRecipe(
    patientId: string,
    mode: string,
    recipe: SessionRecipe
  ): Promise<void> {
    try {
      const key = `${CACHED_RECIPE_PREFIX}${patientId}:${mode}`;
      await AsyncStorage.setItem(key, JSON.stringify(recipe));
    } catch {
      // Ignore storage errors
    }
  }

  public static async getCachedRecipe(
    patientId: string,
    mode: string
  ): Promise<SessionRecipe | null> {
    try {
      const key = `${CACHED_RECIPE_PREFIX}${patientId}:${mode}`;
      const raw = await AsyncStorage.getItem(key);
      if (!raw) return null;
      const recipe = JSON.parse(raw) as SessionRecipe;
      const stamp = Date.now().toString(36).toUpperCase();
      return {
        ...recipe,
        session_id: `SES_OFFLINE_${stamp}`,
      };
    } catch {
      return null;
    }
  }

  // -------------------------------------------------------------
  // ORPHAN TELEMETRY DRAFT RECOVERY
  // -------------------------------------------------------------

  public static async saveDraftMetadata(meta: DraftSessionMeta): Promise<void> {
    try {
      await AsyncStorage.setItem(`${DRAFT_META_PREFIX}${meta.sessionId}`, JSON.stringify(meta));
    } catch {
      // Ignore
    }
  }

  public static async clearDraftMetadata(sessionId: string): Promise<void> {
    try {
      await AsyncStorage.removeItem(`${DRAFT_META_PREFIX}${sessionId}`);
    } catch {
      // Ignore
    }
  }

  public static async recoverOrphanDrafts(activeSessionId?: string): Promise<number> {
    try {
      const allKeys = await AsyncStorage.getAllKeys();
      const metaKeys = allKeys.filter((k) => k.startsWith(DRAFT_META_PREFIX));
      let recovered = 0;

      for (const metaKey of metaKeys) {
        const sessionId = metaKey.substring(DRAFT_META_PREFIX.length);
        if (activeSessionId && sessionId === activeSessionId) {
          continue;
        }
        const rawMeta = await AsyncStorage.getItem(metaKey);
        const rawEvents = await AsyncStorage.getItem(`${DRAFT_EVENTS_PREFIX}${sessionId}`);
        if (rawMeta && rawEvents) {
          const meta = JSON.parse(rawMeta) as DraftSessionMeta;
          const events = JSON.parse(rawEvents) as TelemetryEvent[];
          if (Array.isArray(events) && events.length > 0) {
            const avgSnr =
              meta.ambientSnrReadings && meta.ambientSnrReadings.length > 0
                ? Math.round(
                    (meta.ambientSnrReadings.reduce((a, b) => a + b, 0) /
                      meta.ambientSnrReadings.length) *
                      10
                  ) / 10
                : -32.0;
            const endTimeUnix = Math.max(
              meta.startTimeUnix + 1,
              Math.floor(Date.now() / 1000)
            );
            const orphanLog: TelemetryLog = {
              session_id: meta.sessionId,
              patient_id: meta.patientId,
              start_time_unix: meta.startTimeUnix,
              end_time_unix: endTimeUnix,
              termination_reason: 'ABORTED_BY_USER',
              ambient_snr_avg_dbfs: avgSnr,
              tutor_context_tags: meta.tutorContextTags || [],
              tutor_reported_milestones: meta.tutorReportedMilestones || [],
              events,
              minigames_triggered: meta.minigamesTriggered || 0,
            };
            await this.saveToOutbox(orphanLog);
            recovered++;
          }
        }
        await AsyncStorage.removeItem(metaKey);
        await AsyncStorage.removeItem(`${DRAFT_EVENTS_PREFIX}${sessionId}`);
      }
      return recovered;
    } catch {
      return 0;
    }
  }

  // -------------------------------------------------------------
  // OFFLINE TUTOR NOTES & MILESTONES QUEUE
  // -------------------------------------------------------------

  public static async getPendingTutorNotes(): Promise<QueuedTutorNoteItem[]> {
    try {
      const raw = await AsyncStorage.getItem(TUTOR_NOTES_OUTBOX_KEY);
      if (!raw) return [];
      const parsed = JSON.parse(raw);
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  }

  public static async queueTutorNote(params: {
    patientId: string;
    tags: string[];
    milestones?: string[];
    note?: string;
  }): Promise<void> {
    try {
      const queue = await this.getPendingTutorNotes();
      queue.push({
        id: `NOTE_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
        patientId: params.patientId,
        tags: params.tags,
        milestones: params.milestones || [],
        note: params.note || '',
        queuedAtUnix: Math.floor(Date.now() / 1000),
      });
      await AsyncStorage.setItem(TUTOR_NOTES_OUTBOX_KEY, JSON.stringify(queue));
    } catch {
      // Ignore storage error
    }
  }

  public static async syncPendingTutorNotes(): Promise<number> {
    const queue = await this.getPendingTutorNotes();
    if (queue.length === 0) return 0;

    const remaining: QueuedTutorNoteItem[] = [];
    let synced = 0;

    for (const item of queue) {
      try {
        await apiClient.post(`/api/v1/patients/${item.patientId}/tutor-note`, {
          tags: item.tags,
          milestones: item.milestones,
          note: item.note,
        });
        synced++;
      } catch (err) {
        const retries = ((item as QueuedTutorNoteItem & { _retries?: number })._retries || 0) + 1;
        if (!isPermanentClientError(err) && retries < MAX_OUTBOX_RETRIES) {
          remaining.push({ ...item, _retries: retries } as QueuedTutorNoteItem);
        }
      }
    }

    try {
      if (remaining.length === 0) {
        await AsyncStorage.removeItem(TUTOR_NOTES_OUTBOX_KEY);
      } else {
        await AsyncStorage.setItem(TUTOR_NOTES_OUTBOX_KEY, JSON.stringify(remaining));
      }
    } catch {
      // Ignore
    }

    return synced;
  }

  // -------------------------------------------------------------
  // UNIFIED OUTBOX PERSISTENT TELEMETRY QUEUE
  // -------------------------------------------------------------

  public static async getPendingOutbox(): Promise<TelemetryLog[]> {
    try {
      const rawPrimary = await AsyncStorage.getItem(OUTBOX_STORAGE_KEY);
      const rawLegacy = await AsyncStorage.getItem(LEGACY_OUTBOX_KEY);

      const primary: TelemetryLog[] = rawPrimary ? JSON.parse(rawPrimary) : [];
      const legacy: TelemetryLog[] = rawLegacy ? JSON.parse(rawLegacy) : [];

      const bySession = new Map<string, TelemetryLog>();
      for (const item of [...legacy, ...primary]) {
        if (item && item.session_id) {
          bySession.set(item.session_id, item);
        }
      }

      if (legacy.length > 0) {
        await AsyncStorage.removeItem(LEGACY_OUTBOX_KEY);
        await AsyncStorage.setItem(
          OUTBOX_STORAGE_KEY,
          JSON.stringify(Array.from(bySession.values()))
        );
      }

      return Array.from(bySession.values());
    } catch {
      return [];
    }
  }

  public static async saveToOutbox(log: TelemetryLog): Promise<void> {
    try {
      const queue = await this.getPendingOutbox();
      const filtered = queue.filter((item) => item.session_id !== log.session_id);
      filtered.push(log);
      await AsyncStorage.setItem(OUTBOX_STORAGE_KEY, JSON.stringify(filtered));
    } catch (err) {
      console.warn('[OfflineSyncManager] Error saving to outbox queue:', err);
    }
  }

  public static async syncPendingOutbox(): Promise<OutboxSyncResult> {
    const queue = await this.getPendingOutbox();
    if (queue.length === 0) {
      return { syncedCount: 0, remainingCount: 0 };
    }

    const remainingLogs: TelemetryLog[] = [];
    let syncedCount = 0;

    for (const log of queue) {
      const cleanPayload: TelemetryLog = { ...log };
      const retryCount = (cleanPayload as TelemetryLog & { _retries?: number })._retries || 0;
      delete (cleanPayload as TelemetryLog & { _retries?: number })._retries;

      try {
        const response = await apiClient.post<{ session_id?: string }>(
          '/api/v1/telemetry/submit',
          cleanPayload
        );
        if (response.data && response.data.session_id) {
          if (cleanPayload.session_id.startsWith('SES_DIAG_')) {
            try {
              await apiClient.post(`/api/v1/diagnostic/evaluate/${cleanPayload.session_id}`, undefined, {
                timeout: 35000,
              });
            } catch {
              // Diagnostic evaluation can still be retried if needed
            }
          }
          syncedCount++;
        } else if (retryCount + 1 < MAX_OUTBOX_RETRIES) {
          remainingLogs.push({ ...cleanPayload, _retries: retryCount + 1 } as TelemetryLog);
        }
      } catch (err) {
        if (!isPermanentClientError(err) && retryCount + 1 < MAX_OUTBOX_RETRIES) {
          remainingLogs.push({ ...cleanPayload, _retries: retryCount + 1 } as TelemetryLog);
        }
      }
    }

    try {
      if (remainingLogs.length === 0) {
        await AsyncStorage.removeItem(OUTBOX_STORAGE_KEY);
      } else {
        await AsyncStorage.setItem(OUTBOX_STORAGE_KEY, JSON.stringify(remainingLogs));
      }
    } catch (err) {
      console.warn('[OfflineSyncManager] Error updating outbox queue:', err);
    }

    return {
      syncedCount,
      remainingCount: remainingLogs.length,
    };
  }

  public static async clearOutbox(): Promise<void> {
    try {
      await AsyncStorage.removeItem(OUTBOX_STORAGE_KEY);
      await AsyncStorage.removeItem(LEGACY_OUTBOX_KEY);
    } catch {
      // Ignored
    }
  }
}
