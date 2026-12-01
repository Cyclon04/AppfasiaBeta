import { Audio } from 'expo-av';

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

export interface NoiseCheckResult {
  avgDbfs: number;
  isAcceptable: boolean; // True if noise is below -25 dBFS (quieter environment)
}

export interface RecordingResult {
  uri: string | null;
  durationMs: number;
  voiceOnsetTimestampMs: number | null;
  transcriptHint?: string | null;
}

export type MeteringListener = (dbfs: number) => void;

export class NoiseVADService {
  public static readonly SNR_THRESHOLD_DBFS = -25.0;
  public static readonly VOICE_ONSET_THRESHOLD_DBFS = -18.0;

  private static currentRecording: Audio.Recording | null = null;
  private static meteringListeners: MeteringListener[] = [];
  private static voiceOnsetTimestampMs: number | null = null;
  private static recordingStartTimeMs = 0;

  // Real Browser Web Audio API & MediaRecorder handles
  private static webMediaStream: MediaStream | null = null;
  private static webAudioContext: AudioContext | null = null;
  private static webMeterInterval: ReturnType<typeof setInterval> | null = null;
  private static webMediaRecorder: MediaRecorder | null = null;
  private static webRecordedChunks: BlobPart[] = [];
  private static webSpeechRecognition: any = null;
  private static lastWebTranscript: string | null = null;
  private static lastCreatedBlobUrl: string | null = null;

  private static hasBrowserWebAudio(): boolean {
    return (
      isPlatformWeb &&
      typeof window !== 'undefined' &&
      typeof navigator !== 'undefined' &&
      Boolean(navigator.mediaDevices?.getUserMedia) &&
      (typeof AudioContext !== 'undefined' ||
        typeof (window as unknown as { webkitAudioContext?: unknown }).webkitAudioContext !==
          'undefined')
    );
  }

  public static consumeLastWebTranscript(): string | null {
    const val = this.lastWebTranscript;
    this.lastWebTranscript = null;
    return val;
  }

  public static async requestPermissions(): Promise<boolean> {
    if (this.hasBrowserWebAudio()) {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        stream.getTracks().forEach((t) => t.stop());
        return true;
      } catch {
        return false;
      }
    }
    try {
      const response = await Audio.requestPermissionsAsync();
      return response.granted;
    } catch {
      return false;
    }
  }

  public static subscribeMetering(listener: MeteringListener): () => void {
    this.meteringListeners.push(listener);
    return () => {
      this.meteringListeners = this.meteringListeners.filter((l) => l !== listener);
    };
  }

  private static notifyMetering(dbfs: number): void {
    this.meteringListeners.forEach((l) => {
      try {
        l(dbfs);
      } catch (err) {
        console.warn('Error in metering listener:', err);
      }
    });
  }

  private static computeAnalyserDbfs(analyser: AnalyserNode, buffer: Float32Array): number {
    analyser.getFloatTimeDomainData(buffer as Float32Array<ArrayBuffer>);
    let sumSquares = 0;
    for (let i = 0; i < buffer.length; i++) {
      sumSquares += buffer[i] * buffer[i];
    }
    const rms = Math.sqrt(sumSquares / Math.max(1, buffer.length));
    if (rms <= 1e-6) return -60.0;
    const dbfs = 20 * Math.log10(rms);
    return Math.max(-60.0, Math.min(0.0, Math.round(dbfs * 10) / 10));
  }

  /**
   * Pre-activity SNR calibration check:
   * Averages ambient room sound over durationMs.
   * If noise floor > -25 dBFS, environment is too noisy for accurate speech therapy.
   */
  public static async measureAmbientNoise(durationMs = 500): Promise<NoiseCheckResult> {
    if (this.hasBrowserWebAudio()) {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: { echoCancellation: true, noiseSuppression: false },
        });
        const AudioCtx =
          window.AudioContext ||
          (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
        const ctx = new AudioCtx();
        const source = ctx.createMediaStreamSource(stream);
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 512;
        source.connect(analyser);
        const buffer = new Float32Array(analyser.fftSize);
        const samples: number[] = [];

        const interval = setInterval(() => {
          const dbfs = this.computeAnalyserDbfs(analyser, buffer);
          samples.push(dbfs);
          this.notifyMetering(dbfs);
        }, 50);

        await new Promise((resolve) => setTimeout(resolve, durationMs));
        clearInterval(interval);
        stream.getTracks().forEach((t) => t.stop());
        await ctx.close().catch(() => undefined);

        const avgDbfs =
          samples.length > 0
            ? Math.round((samples.reduce((a, b) => a + b, 0) / samples.length) * 10) / 10
            : -34.0;
        return {
          avgDbfs,
          isAcceptable: avgDbfs <= this.SNR_THRESHOLD_DBFS,
        };
      } catch {
        return {
          avgDbfs: -34.0,
          isAcceptable: true,
        };
      }
    }

    const hasPermission = await this.requestPermissions();
    if (!hasPermission || isPlatformWeb) {
      return {
        avgDbfs: -34.0,
        isAcceptable: true,
      };
    }

    try {
      await Audio.setAudioModeAsync({
        allowsRecordingIOS: true,
        playsInSilentModeIOS: true,
      });

      const recording = new Audio.Recording();
      await recording.prepareToRecordAsync({
        ...Audio.RecordingOptionsPresets.LOW_QUALITY,
        isMeteringEnabled: true,
      });
      recording.setProgressUpdateInterval(80);

      const dbfsSamples: number[] = [];

      recording.setOnRecordingStatusUpdate((status) => {
        if (status.metering !== undefined) {
          dbfsSamples.push(status.metering);
          this.notifyMetering(status.metering);
        }
      });

      await recording.startAsync();
      await new Promise((resolve) => setTimeout(resolve, durationMs));
      await recording.stopAndUnloadAsync();

      await Audio.setAudioModeAsync({
        allowsRecordingIOS: false,
        playsInSilentModeIOS: true,
      }).catch(() => undefined);

      const avgDbfs =
        dbfsSamples.length > 0
          ? dbfsSamples.reduce((sum, val) => sum + val, 0) / dbfsSamples.length
          : -32.0;

      return {
        avgDbfs: Math.round(avgDbfs * 10) / 10,
        isAcceptable: avgDbfs <= this.SNR_THRESHOLD_DBFS,
      };
    } catch {
      return {
        avgDbfs: -32.0,
        isAcceptable: true,
      };
    }
  }

  /**
   * Starts live audio recording with real-time metering and Voice Activity Detection (VAD).
   * Dispatches voice onset timestamp (T_respuesta) as soon as voice energy exceeds -18 dBFS.
   */
  public static async startRecording(
    onVoiceOnset?: (timestampMs: number) => void
  ): Promise<Audio.Recording | null> {
    this.voiceOnsetTimestampMs = null;
    this.recordingStartTimeMs = Date.now();
    this.lastWebTranscript = null;

    if (this.hasBrowserWebAudio()) {
      try {
        await this.cleanupWebAudio();
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: { echoCancellation: true, noiseSuppression: true },
        });
        this.webMediaStream = stream;

        const AudioCtx =
          window.AudioContext ||
          (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
        const ctx = new AudioCtx();
        this.webAudioContext = ctx;
        const source = ctx.createMediaStreamSource(stream);
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 512;
        source.connect(analyser);
        const buffer = new Float32Array(analyser.fftSize);

        let consecutiveVoiceFrames = 0;
        this.webMeterInterval = setInterval(() => {
          const dbfs = this.computeAnalyserDbfs(analyser, buffer);
          this.notifyMetering(dbfs);
          if (dbfs >= this.VOICE_ONSET_THRESHOLD_DBFS) {
            consecutiveVoiceFrames++;
            if (consecutiveVoiceFrames >= 2 && !this.voiceOnsetTimestampMs) {
              this.voiceOnsetTimestampMs = Date.now();
              onVoiceOnset?.(this.voiceOnsetTimestampMs);
            }
          } else {
            consecutiveVoiceFrames = Math.max(0, consecutiveVoiceFrames - 1);
          }
        }, 60);

        if (typeof MediaRecorder !== 'undefined') {
          this.webRecordedChunks = [];
          const recorder = new MediaRecorder(stream);
          recorder.ondataavailable = (ev) => {
            if (ev.data && ev.data.size > 0) {
              this.webRecordedChunks.push(ev.data);
            }
          };
          recorder.start(100);
          this.webMediaRecorder = recorder;
        }

        // Start optional Web Speech Recognition in parallel for local Spanish transcript fallback
        const SpeechRec =
          (window as unknown as { SpeechRecognition?: any; webkitSpeechRecognition?: any })
            .SpeechRecognition ||
          (window as unknown as { webkitSpeechRecognition?: any }).webkitSpeechRecognition;
        if (SpeechRec) {
          try {
            const recognition = new SpeechRec();
            recognition.lang = 'es-ES';
            recognition.interimResults = true;
            recognition.maxAlternatives = 1;
            recognition.onresult = (event: any) => {
              const latest = event?.results?.[event.results.length - 1]?.[0]?.transcript;
              if (typeof latest === 'string' && latest.trim()) {
                this.lastWebTranscript = latest.trim();
              }
            };
            recognition.start();
            this.webSpeechRecognition = recognition;
          } catch {
            // Optional browser API
          }
        }

        return null;
      } catch (err) {
        console.warn('Browser WebAudio initialization failed:', err);
        return null;
      }
    }

    const hasPermission = await this.requestPermissions();
    if (!hasPermission) {
      console.warn('Microphone permission not granted');
      return null;
    }

    try {
      await Audio.setAudioModeAsync({
        allowsRecordingIOS: true,
        playsInSilentModeIOS: true,
      });

      const recording = new Audio.Recording();
      await recording.prepareToRecordAsync({
        ...Audio.RecordingOptionsPresets.HIGH_QUALITY,
        isMeteringEnabled: true,
      });
      if (typeof recording.setProgressUpdateInterval === 'function') {
        recording.setProgressUpdateInterval(100);
      }

      let consecutiveVoiceFrames = 0;

      recording.setOnRecordingStatusUpdate((status) => {
        if (status.metering !== undefined) {
          const dbfs = status.metering;
          this.notifyMetering(dbfs);

          if (dbfs >= this.VOICE_ONSET_THRESHOLD_DBFS) {
            consecutiveVoiceFrames++;
            if (consecutiveVoiceFrames >= 2 && !this.voiceOnsetTimestampMs) {
              this.voiceOnsetTimestampMs = Date.now();
              onVoiceOnset?.(this.voiceOnsetTimestampMs);
            }
          } else {
            consecutiveVoiceFrames = Math.max(0, consecutiveVoiceFrames - 1);
          }
        }
      });

      await recording.startAsync();
      this.currentRecording = recording;
      return recording;
    } catch (err) {
      console.warn('Failed to start recording:', err);
      return null;
    }
  }

  /**
   * Stops live recording, resets iOS speaker audio mode, and returns audio URI + VAD latency timestamp.
   */
  public static async stopRecording(): Promise<RecordingResult> {
    if (this.webMediaStream || this.webMediaRecorder) {
      const elapsed = Date.now() - this.recordingStartTimeMs;
      let blobUrl: string | null = null;

      if (this.webMediaRecorder && this.webMediaRecorder.state !== 'inactive') {
        await new Promise<void>((resolve) => {
          if (!this.webMediaRecorder) {
            resolve();
            return;
          }
          this.webMediaRecorder.onstop = () => resolve();
          try {
            this.webMediaRecorder.stop();
          } catch {
            resolve();
          }
        });
      }

      if (this.webRecordedChunks.length > 0 && typeof Blob !== 'undefined' && typeof URL !== 'undefined') {
        const mimeType = this.webMediaRecorder?.mimeType || 'audio/webm';
        const blob = new Blob(this.webRecordedChunks, { type: mimeType });
        if (blob.size > 0 && typeof URL.createObjectURL === 'function') {
          if (this.lastCreatedBlobUrl && typeof URL.revokeObjectURL === 'function') {
            try {
              URL.revokeObjectURL(this.lastCreatedBlobUrl);
            } catch {
              // Ignore revoke errors
            }
          }
          blobUrl = URL.createObjectURL(blob);
          this.lastCreatedBlobUrl = blobUrl;
        }
      }

      await this.cleanupWebAudio();

      return {
        uri: blobUrl,
        durationMs: elapsed,
        voiceOnsetTimestampMs: this.voiceOnsetTimestampMs,
        transcriptHint: this.lastWebTranscript,
      };
    }

    if (!this.currentRecording) {
      const elapsed = Date.now() - this.recordingStartTimeMs;
      return {
        uri: null,
        durationMs: elapsed,
        voiceOnsetTimestampMs: this.voiceOnsetTimestampMs,
      };
    }

    try {
      const status = await this.currentRecording.getStatusAsync();
      const durationMs = status.durationMillis || Date.now() - this.recordingStartTimeMs;
      await this.currentRecording.stopAndUnloadAsync();
      const uri = this.currentRecording.getURI();
      const onset = this.voiceOnsetTimestampMs;
      this.currentRecording = null;

      await Audio.setAudioModeAsync({
        allowsRecordingIOS: false,
        playsInSilentModeIOS: true,
      }).catch(() => undefined);

      return { uri, durationMs, voiceOnsetTimestampMs: onset };
    } catch {
      this.currentRecording = null;
      await Audio.setAudioModeAsync({
        allowsRecordingIOS: false,
        playsInSilentModeIOS: true,
      }).catch(() => undefined);
      return {
        uri: null,
        durationMs: 0,
        voiceOnsetTimestampMs: this.voiceOnsetTimestampMs,
      };
    }
  }

  private static async cleanupWebAudio(): Promise<void> {
    if (this.webMeterInterval) {
      clearInterval(this.webMeterInterval);
      this.webMeterInterval = null;
    }
    if (this.webSpeechRecognition) {
      try {
        this.webSpeechRecognition.stop();
      } catch {
        // Ignore
      }
      this.webSpeechRecognition = null;
    }
    if (this.webMediaStream) {
      this.webMediaStream.getTracks().forEach((t) => t.stop());
      this.webMediaStream = null;
    }
    if (this.webAudioContext) {
      await this.webAudioContext.close().catch(() => undefined);
      this.webAudioContext = null;
    }
    this.webMediaRecorder = null;
    this.webRecordedChunks = [];
  }

  public static getVoiceOnsetTimestampMs(): number | null {
    return this.voiceOnsetTimestampMs;
  }
}
