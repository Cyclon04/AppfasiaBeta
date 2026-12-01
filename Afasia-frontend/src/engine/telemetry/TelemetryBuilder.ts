import AsyncStorage from '@react-native-async-storage/async-storage';
import { OfflineSyncManager } from '../../services/sync/OfflineSyncManager';
import { TelemetryEvent, TelemetryLog, TerminationReason } from '../../types/telemetry';

export class TelemetryBuilder {
  public static buildLog(params: {
    sessionId: string;
    patientId: string;
    startTimeUnix: number;
    endTimeUnix: number;
    terminationReason: TerminationReason;
    ambientSnrReadings: number[];
    events: TelemetryEvent[];
    minigamesTriggered: number;
    basalEstablished?: boolean;
    tutorContextTags?: string[];
    tutorReportedMilestones?: string[];
  }): TelemetryLog {
    const avgSnr =
      params.ambientSnrReadings.length > 0
        ? params.ambientSnrReadings.reduce((sum, val) => sum + val, 0) /
          params.ambientSnrReadings.length
        : -32.0;

    return {
      session_id: params.sessionId,
      patient_id: params.patientId,
      start_time_unix: params.startTimeUnix,
      end_time_unix: Math.max(params.startTimeUnix, params.endTimeUnix),
      termination_reason: params.terminationReason,
      ambient_snr_avg_dbfs: Math.round(avgSnr * 10) / 10,
      basal_established: params.basalEstablished,
      tutor_context_tags: params.tutorContextTags || [],
      tutor_reported_milestones: params.tutorReportedMilestones || [],
      events: params.events,
      minigames_triggered: params.minigamesTriggered,
    };
  }

  public static async saveOffline(log: TelemetryLog): Promise<void> {
    await OfflineSyncManager.saveToOutbox(log);
  }

  public static async getOfflineQueue(): Promise<TelemetryLog[]> {
    return OfflineSyncManager.getPendingOutbox();
  }

  public static async clearOfflineQueue(): Promise<void> {
    await OfflineSyncManager.clearOutbox();
  }

  public static async saveIncrementalDraft(
    sessionId: string,
    events: TelemetryEvent[]
  ): Promise<void> {
    try {
      const key = `appfasia_draft_telemetry_${sessionId}`;
      await AsyncStorage.setItem(key, JSON.stringify(events));
    } catch {
      // Storage error fallback
    }
  }

  public static async getIncrementalDraft(
    sessionId: string
  ): Promise<TelemetryEvent[] | null> {
    try {
      const key = `appfasia_draft_telemetry_${sessionId}`;
      const data = await AsyncStorage.getItem(key);
      if (!data) return null;
      return JSON.parse(data) as TelemetryEvent[];
    } catch {
      return null;
    }
  }

  public static async clearIncrementalDraft(sessionId: string): Promise<void> {
    try {
      const key = `appfasia_draft_telemetry_${sessionId}`;
      await AsyncStorage.removeItem(key);
      await OfflineSyncManager.clearDraftMetadata(sessionId);
    } catch {
      // Ignored
    }
  }

  public static async syncPendingLogs(): Promise<number> {
    const res = await OfflineSyncManager.syncPendingOutbox();
    return res.syncedCount;
  }
}
