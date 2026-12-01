import { Audio } from 'expo-av';
import { getApiBaseUrl } from '../api/client';

export class AudioPlayerService {
  private static soundInstance: Audio.Sound | null = null;
  private static webAudioElement: HTMLAudioElement | null = null;
  private static isAudioInitialized = false;

  public static async init(): Promise<void> {
    if (this.isAudioInitialized) return;
    try {
      await Audio.setAudioModeAsync({
        playsInSilentModeIOS: true,
        staysActiveInBackground: false,
        shouldDuckAndroid: true,
      });
      this.isAudioInitialized = true;
    } catch {
      // Audio mode error fallback
    }
  }

  public static async resolveAudioUrl(relativeOrAbsoluteUrl: string): Promise<string> {
    if (
      relativeOrAbsoluteUrl.startsWith('http://') ||
      relativeOrAbsoluteUrl.startsWith('https://') ||
      relativeOrAbsoluteUrl.startsWith('file://')
    ) {
      return relativeOrAbsoluteUrl;
    }
    const baseUrl = await getApiBaseUrl();
    const cleanPath = relativeOrAbsoluteUrl.startsWith('/')
      ? relativeOrAbsoluteUrl.substring(1)
      : relativeOrAbsoluteUrl;
    return `${baseUrl}/${cleanPath}`;
  }

  public static async playUrl(
    url: string,
    onFinished?: () => void
  ): Promise<Audio.Sound | null> {
    await this.init();
    await this.stop();

    try {
      const fullUrl = await this.resolveAudioUrl(url);

      // On web browser, HTML5 Audio is much more reliable and handles CORS/decoding natively
      if (typeof window !== 'undefined' && typeof window.Audio !== 'undefined') {
        return new Promise<Audio.Sound | null>((resolve) => {
          try {
            const htmlAudio = new window.Audio(fullUrl);
            htmlAudio.crossOrigin = 'anonymous';
            this.webAudioElement = htmlAudio;

            let finishedCalled = false;
            const finishOnce = () => {
              if (!finishedCalled) {
                finishedCalled = true;
                onFinished?.();
              }
            };

            htmlAudio.onended = () => {
              this.webAudioElement = null;
              finishOnce();
            };

            htmlAudio.onerror = (e) => {
              console.warn('[AudioPlayerService] HTML5 Audio error for:', fullUrl, e);
              this.webAudioElement = null;
              finishOnce();
              resolve(null);
            };

            const playPromise = htmlAudio.play();
            if (playPromise !== undefined) {
              playPromise
                .then(() => {
                  // Return a dummy object so callers know playback began successfully
                  resolve({} as unknown as Audio.Sound);
                })
                .catch((err) => {
                  console.warn('[AudioPlayerService] Autoplay prevented or failed:', err);
                  this.webAudioElement = null;
                  finishOnce();
                  resolve(null);
                });
            } else {
              resolve({} as unknown as Audio.Sound);
            }
          } catch (e) {
            console.warn('[AudioPlayerService] Web Audio init error:', e);
            this.webAudioElement = null;
            onFinished?.();
            resolve(null);
          }
        });
      }

      const { sound } = await Audio.Sound.createAsync(
        { uri: fullUrl },
        { shouldPlay: true },
        (status) => {
          if (status.isLoaded && status.didJustFinish) {
            onFinished?.();
          }
        }
      );
      this.soundInstance = sound;
      return sound;
    } catch (err) {
      console.warn('[AudioPlayerService] playUrl error:', err);
      // On audio load/network error, still notify callback so session flow is not blocked
      onFinished?.();
      return null;
    }
  }

  public static async stop(): Promise<void> {
    if (this.webAudioElement) {
      try {
        this.webAudioElement.pause();
        this.webAudioElement.currentTime = 0;
      } catch {
        // Ignored
      } finally {
        this.webAudioElement = null;
      }
    }

    if (this.soundInstance) {
      try {
        await this.soundInstance.stopAsync();
        await this.soundInstance.unloadAsync();
      } catch {
        // Ignored
      } finally {
        this.soundInstance = null;
      }
    }
  }
}
