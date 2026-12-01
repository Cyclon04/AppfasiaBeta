import AsyncStorage from '@react-native-async-storage/async-storage';
import { ClinicalEvaluationOutputSchema, TelemetryStatusResponse } from '../../types/clinical';
import { SessionMode, SessionRecipe } from '../../types/recipe';
import {
  AudioEvaluationResponse,
  AudioUploadResponse,
  TelemetryLog,
  TelemetrySubmitResponse,
} from '../../types/telemetry';
import { OfflineSyncManager } from '../sync/OfflineSyncManager';
import { apiClient, STORAGE_KEYS } from './client';

let isPlatformWeb = typeof window !== 'undefined';
try {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const rn = require('react-native');
  if (rn?.Platform?.OS) {
    isPlatformWeb = rn.Platform.OS === 'web';
  }
} catch {
  isPlatformWeb = true;
}

export type AudioInputSource =
  | Blob
  | File
  | { uri: string; name: string; type: string }
  | string;

function inferAudioMimeAndFilename(uri: string, fallbackFilename: string): { mime: string; name: string } {
  const lower = uri.toLowerCase();
  const baseName = fallbackFilename.replace(/\.[a-z0-9]+$/i, '');
  if (lower.endsWith('.m4a') || lower.includes('audio/mp4')) {
    return { mime: 'audio/mp4', name: `${baseName}.m4a` };
  }
  if (lower.endsWith('.webm') || lower.includes('audio/webm')) {
    return { mime: 'audio/webm', name: `${baseName}.webm` };
  }
  if (lower.endsWith('.mp3') || lower.includes('audio/mpeg')) {
    return { mime: 'audio/mpeg', name: `${baseName}.mp3` };
  }
  if (lower.endsWith('.ogg') || lower.includes('audio/ogg')) {
    return { mime: 'audio/ogg', name: `${baseName}.ogg` };
  }
  return { mime: 'audio/wav', name: fallbackFilename };
}

async function appendAudioToFormData(
  formData: FormData,
  audioSource: AudioInputSource,
  fallbackFilename: string
): Promise<boolean> {
  if (typeof audioSource === 'string') {
    if (!audioSource.trim()) {
      return false;
    }
    if (isPlatformWeb && (audioSource.startsWith('blob:') || audioSource.startsWith('data:'))) {
      const resp = await fetch(audioSource);
      const blob = await resp.blob();
      const { name } = inferAudioMimeAndFilename(blob.type || audioSource, fallbackFilename);
      formData.append('audio_file', blob, name);
      return true;
    }
    const { mime, name } = inferAudioMimeAndFilename(audioSource, fallbackFilename);
    // Native file:// URI
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    formData.append('audio_file', {
      uri: audioSource,
      name,
      type: mime,
    } as any);
    return true;
  }

  if (typeof Blob !== 'undefined' && audioSource instanceof Blob) {
    formData.append('audio_file', audioSource, fallbackFilename);
    return true;
  }

  if (typeof audioSource === 'object' && audioSource && 'uri' in audioSource) {
    if (audioSource.uri.startsWith('file:///mock_')) {
      return false;
    }
    if (
      isPlatformWeb &&
      (audioSource.uri.startsWith('blob:') || audioSource.uri.startsWith('data:'))
    ) {
      const resp = await fetch(audioSource.uri);
      const blob = await resp.blob();
      formData.append('audio_file', blob, audioSource.name || fallbackFilename);
      return true;
    }
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    formData.append('audio_file', audioSource as any);
    return true;
  }

  return false;
}

export const sessionService = {
  async getRecipe(
    patientId: string,
    mode: SessionMode = 'REGULAR_LESSON'
  ): Promise<SessionRecipe> {
    try {
      const response = await apiClient.get<SessionRecipe>(
        `/api/v1/sessions/recipe/${patientId}`,
        {
          params: { mode },
        }
      );
      const recipe = response.data;
      await OfflineSyncManager.saveCachedRecipe(patientId, mode, recipe);
      return recipe;
    } catch (err) {
      const cached = await OfflineSyncManager.getCachedRecipe(patientId, mode);
      if (cached) {
        return cached;
      }
      throw err;
    }
  },

  async startDiagnostic(
    patientId: string,
    ageYears: number
  ): Promise<SessionRecipe> {
    const response = await apiClient.post<SessionRecipe>('/api/v1/diagnostic/start', {
      patient_id: patientId,
      age_years: ageYears,
    });
    await OfflineSyncManager.saveCachedRecipe(patientId, 'DIAGNOSTIC', response.data);
    return response.data;
  },

  async evaluateDiagnostic(
    sessionId: string
  ): Promise<ClinicalEvaluationOutputSchema> {
    const response = await apiClient.post<ClinicalEvaluationOutputSchema>(
      `/api/v1/diagnostic/evaluate/${sessionId}`,
      undefined,
      { timeout: 35000 }
    );
    return response.data;
  },

  async getEvaluation(
    sessionId: string
  ): Promise<ClinicalEvaluationOutputSchema> {
    const response = await apiClient.get<ClinicalEvaluationOutputSchema>(
      `/api/v1/sessions/${sessionId}/evaluation`
    );
    return response.data;
  },

  async getTelemetryStatus(
    sessionId: string
  ): Promise<TelemetryStatusResponse> {
    const response = await apiClient.get<TelemetryStatusResponse>(
      `/api/v1/telemetry/status/${sessionId}`
    );
    return response.data;
  },

  async submitTelemetry(log: TelemetryLog): Promise<TelemetrySubmitResponse> {
    const response = await apiClient.post<TelemetrySubmitResponse>(
      '/api/v1/telemetry/submit',
      log
    );
    return response.data;
  },

  async uploadAudio(
    audioBlob: AudioInputSource,
    sessionId: string,
    activityId: string,
    patientId?: string
  ): Promise<AudioUploadResponse> {
    const resolvedPatientId =
      patientId ||
      (await AsyncStorage.getItem(STORAGE_KEYS.ACTIVE_PATIENT_ID)) ||
      'PAT_001';

    const formData = new FormData();
    const attached = await appendAudioToFormData(
      formData,
      audioBlob,
      `${sessionId}_${activityId}.wav`
    );
    if (!attached) {
      return {
        status: 'skipped_mock_uri',
        session_id: sessionId,
        patient_id: resolvedPatientId,
        activity_id: activityId,
      };
    }

    formData.append('session_id', sessionId);
    formData.append('patient_id', resolvedPatientId);
    formData.append('activity_id', activityId);

    const headers = isPlatformWeb ? {} : { 'Content-Type': 'multipart/form-data' };
    const response = await apiClient.post<AudioUploadResponse>(
      '/api/v1/telemetry/audio/upload',
      formData,
      { headers }
    );
    return response.data;
  },

  async evaluateAudio(params: {
    audioUri?: string | null;
    sessionId: string;
    patientId: string;
    activityId: string;
    targetWord: string;
    expectedPhonemes: string[];
    targetPhoneme?: string;
    minIpfThreshold?: number;
    utteranceHint?: string;
  }): Promise<AudioEvaluationResponse> {
    const formData = new FormData();
    if (params.audioUri) {
      await appendAudioToFormData(
        formData,
        params.audioUri,
        `${params.sessionId}_${params.activityId}.webm`
      );
    }
    const expectedJson = JSON.stringify(params.expectedPhonemes || []);
    formData.append('target_word', params.targetWord);
    formData.append('expected_phonemes', expectedJson);
    formData.append('expected_phonemes_json', expectedJson);
    if (params.targetPhoneme) {
      formData.append('target_phoneme', params.targetPhoneme);
    }
    formData.append('min_ipf_threshold', String(params.minIpfThreshold ?? 80.0));
    if (params.utteranceHint) {
      formData.append('utterance_hint', params.utteranceHint);
    }
    formData.append('session_id', params.sessionId);
    formData.append('patient_id', params.patientId);
    formData.append('activity_id', params.activityId);

    const headers = isPlatformWeb ? {} : { 'Content-Type': 'multipart/form-data' };
    const response = await apiClient.post<AudioEvaluationResponse>(
      '/api/v1/audio/evaluate',
      formData,
      { headers }
    );
    return response.data;
  },
};
