import { sessionService } from '../api/sessionService';
import {
  ASRResult,
  calculatePositionalPhonemeIpf,
  MockASRService,
  SimulatedASRBehavior,
  spanishWordToPhonemes,
} from './MockASRService';
import { NoiseVADService } from './NoiseVADService';

export interface SpeechEvalParams {
  audioUri?: string | null;
  utteranceHint?: string | null;
  sessionId: string;
  patientId: string;
  activityId: string;
  targetWord: string;
  expectedPhonemes: string[];
  targetPhoneme?: string;
  minIpfThreshold?: number;
}

export interface IPhoneticASRService {
  evaluateSpeech(params: SpeechEvalParams): Promise<ASRResult>;
}

/**
 * Deterministic Mock Strategy for unit tests, CLI runners, and environments without microphone.
 */
export class DeterministicMockStrategy implements IPhoneticASRService {
  public setSimulationMode(mode: SimulatedASRBehavior): void {
    MockASRService.setSimulationMode(mode);
  }

  public async evaluateSpeech(params: SpeechEvalParams): Promise<ASRResult> {
    return MockASRService.evaluateSpeech(
      params.targetWord,
      params.expectedPhonemes,
      params.targetPhoneme,
      params.minIpfThreshold ?? 80.0
    );
  }
}

/**
 * Hybrid Backend Strategy:
 * Sends speech recording and optional Web Speech transcript hint to CRE (/api/v1/audio/evaluate),
 * receiving positional phonetic alignment (Gemini multimodal audio or server G2P aligner).
 * Gracefully degrades to local positional alignment when offline.
 */
export class HybridBackendStrategy implements IPhoneticASRService {
  public async evaluateSpeech(params: SpeechEvalParams): Promise<ASRResult> {
    const targetThreshold = params.minIpfThreshold ?? 80.0;
    const resolvedExpected =
      params.expectedPhonemes && params.expectedPhonemes.length > 0
        ? params.expectedPhonemes
        : spanishWordToPhonemes(params.targetWord);

    const liveTranscript =
      params.utteranceHint ?? NoiseVADService.consumeLastWebTranscript() ?? undefined;

    const hasRealAudioUri = Boolean(params.audioUri);

    if (hasRealAudioUri || liveTranscript) {
      try {
        const evalRes = await sessionService.evaluateAudio({
          audioUri: hasRealAudioUri ? params.audioUri : undefined,
          sessionId: params.sessionId,
          patientId: params.patientId,
          activityId: params.activityId,
          targetWord: params.targetWord,
          expectedPhonemes: resolvedExpected,
          targetPhoneme: params.targetPhoneme,
          minIpfThreshold: targetThreshold,
          utteranceHint: liveTranscript,
        });

        const ipfScore = Number(evalRes.ipf_score ?? 0);
        const isNullAttempt = Boolean(evalRes.is_null_attempt);
        const isSuccess =
          typeof evalRes.is_success === 'boolean'
            ? evalRes.is_success
            : !isNullAttempt && ipfScore >= targetThreshold;
        const rawUtterance =
          evalRes.raw_transcription_utterance || evalRes.raw_transcription || '';

        return {
          expected_phonemes: evalRes.expected_phonemes || resolvedExpected,
          detected_phonemes: evalRes.detected_phonemes || [],
          ipf_score: ipfScore,
          is_success: isSuccess,
          raw_transcription_utterance: rawUtterance,
        };
      } catch (backendErr) {
        console.warn('[ASRService] Backend audio evaluate fallback to local aligner:', backendErr);
      }
    }

    // Local offline fallback: if Web Speech API captured a transcript, score it locally with G2P
    if (liveTranscript && liveTranscript.trim().length > 0) {
      const detected = spanishWordToPhonemes(liveTranscript);
      const ipf = calculatePositionalPhonemeIpf(resolvedExpected, detected);
      return {
        expected_phonemes: resolvedExpected,
        detected_phonemes: detected,
        ipf_score: ipf,
        is_success: ipf >= targetThreshold,
        raw_transcription_utterance: liveTranscript.trim().toLowerCase(),
      };
    }

    return {
      expected_phonemes: resolvedExpected,
      detected_phonemes: [],
      ipf_score: 0.0,
      is_success: false,
      raw_transcription_utterance: '',
    };
  }
}

/**
 * Edge On-Device Phonetic Forced-Alignment Strategy:
 * Evaluates captured transcript / acoustic VAD envelope locally without network calls.
 */
export class OnDeviceOnnxStrategy implements IPhoneticASRService {
  public async evaluateSpeech(params: SpeechEvalParams): Promise<ASRResult> {
    const targetThreshold = params.minIpfThreshold ?? 80.0;
    const resolvedExpected =
      params.expectedPhonemes && params.expectedPhonemes.length > 0
        ? params.expectedPhonemes
        : spanishWordToPhonemes(params.targetWord);

    const liveTranscript =
      params.utteranceHint ?? NoiseVADService.consumeLastWebTranscript() ?? undefined;

    if (liveTranscript && liveTranscript.trim().length > 0) {
      const detected = spanishWordToPhonemes(liveTranscript);
      const ipf = calculatePositionalPhonemeIpf(resolvedExpected, detected);
      return {
        expected_phonemes: resolvedExpected,
        detected_phonemes: detected,
        ipf_score: ipf,
        is_success: ipf >= targetThreshold,
        raw_transcription_utterance: liveTranscript.trim().toLowerCase(),
      };
    }

    return {
      expected_phonemes: resolvedExpected,
      detected_phonemes: [],
      ipf_score: 0.0,
      is_success: false,
      raw_transcription_utterance: '',
    };
  }
}

export type ASRMode = 'DETERMINISTIC_MOCK' | 'HYBRID_BACKEND_ASR' | 'ON_DEVICE_ONNX';

export class ASRService {
  private static strategy: IPhoneticASRService = new HybridBackendStrategy();
  private static mockStrategy = new DeterministicMockStrategy();
  private static hybridStrategy = new HybridBackendStrategy();
  private static onnxStrategy = new OnDeviceOnnxStrategy();
  private static activeMode: ASRMode = 'HYBRID_BACKEND_ASR';

  static {
    const mode = (process.env.EXPO_PUBLIC_ASR_MODE as ASRMode) || 'HYBRID_BACKEND_ASR';
    this.setMode(mode);
  }

  public static setStrategy(strategy: IPhoneticASRService): void {
    this.strategy = strategy;
  }

  public static getMode(): ASRMode {
    return this.activeMode;
  }

  public static setMode(mode: ASRMode): void {
    this.activeMode = mode;
    switch (mode) {
      case 'HYBRID_BACKEND_ASR':
        this.strategy = this.hybridStrategy;
        break;
      case 'ON_DEVICE_ONNX':
        this.strategy = this.onnxStrategy;
        break;
      case 'DETERMINISTIC_MOCK':
      default:
        this.activeMode = 'DETERMINISTIC_MOCK';
        this.strategy = this.mockStrategy;
        break;
    }
  }

  public static setSimulationMode(mode: SimulatedASRBehavior): void {
    MockASRService.setSimulationMode(mode);
  }

  public static async evaluateSpeech(params: SpeechEvalParams): Promise<ASRResult> {
    return this.strategy.evaluateSpeech(params);
  }
}
