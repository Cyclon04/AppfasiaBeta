import * as Speech from 'expo-speech';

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

export interface SpeakOptions {
  language?: string;
  pitch?: number;
  rate?: number;
  onDone?: () => void;
  onError?: (error: Error) => void;
}

export class SpeechTTSService {
  private static isCurrentlySpeaking = false;

  public static async speak(text: string, options?: SpeakOptions): Promise<void> {
    if (!text || text.trim().length === 0) {
      options?.onDone?.();
      return;
    }

    return new Promise<void>((resolve) => {
      this.isCurrentlySpeaking = true;
      const lang = options?.language || 'es-ES';
      const rate = options?.rate || 0.95;
      const pitch = options?.pitch || 1.05; // Slightly warmer/friendly pitch for children

      const handleDone = () => {
        this.isCurrentlySpeaking = false;
        options?.onDone?.();
        resolve();
      };

      const handleError = (err: Error) => {
        this.isCurrentlySpeaking = false;
        options?.onError?.(err);
        resolve();
      };

      // 1. Web speech synthesis fallback if in web browser
      if (isPlatformWeb && typeof window !== 'undefined' && 'speechSynthesis' in window) {
        try {
          window.speechSynthesis.cancel();
          const utterance = new SpeechSynthesisUtterance(text);
          utterance.lang = lang;
          utterance.rate = rate;
          utterance.pitch = pitch;

          let settled = false;
          const safetyTimer = setTimeout(() => {
            if (!settled) {
              settled = true;
              handleDone();
            }
          }, Math.max(4500, text.length * 130));

          utterance.onend = () => {
            if (!settled) {
              settled = true;
              clearTimeout(safetyTimer);
              handleDone();
            }
          };

          utterance.onerror = (ev) => {
            if (!settled) {
              settled = true;
              clearTimeout(safetyTimer);
              handleError(new Error(`Speech error: ${ev.error}`));
            }
          };

          window.speechSynthesis.speak(utterance);
          return;
        } catch (webErr) {
          console.warn('Web speech synthesis failed, falling back to expo-speech:', webErr);
        }
      }

      // 2. Native expo-speech
      try {
        Speech.stop();
        Speech.speak(text, {
          language: lang,
          pitch,
          rate,
          onDone: () => {
            handleDone();
          },
          onError: (err) => {
            handleError(new Error(String(err)));
          },
        });
      } catch (nativeErr) {
        console.warn('Native speech synthesis error:', nativeErr);
        handleDone(); // Non-blocking: proceed even if TTS engine is absent
      }
    });
  }

  public static async stop(): Promise<void> {
    this.isCurrentlySpeaking = false;
    if (isPlatformWeb && typeof window !== 'undefined' && 'speechSynthesis' in window) {
      try {
        window.speechSynthesis.cancel();
      } catch {
        // Ignored
      }
    }
    try {
      Speech.stop();
    } catch {
      // Ignored
    }
  }

  public static async isSpeaking(): Promise<boolean> {
    if (isPlatformWeb && typeof window !== 'undefined' && 'speechSynthesis' in window) {
      return window.speechSynthesis.speaking;
    }
    try {
      return await Speech.isSpeakingAsync();
    } catch {
      return this.isCurrentlySpeaking;
    }
  }
}
