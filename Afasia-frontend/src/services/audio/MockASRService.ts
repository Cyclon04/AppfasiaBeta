export interface ASRResult {
  expected_phonemes: string[];
  detected_phonemes: string[];
  ipf_score: number;
  is_success: boolean;
  raw_transcription_utterance: string;
}

export type SimulatedASRBehavior = 'PERFECT' | 'OMISSION_TARGET' | 'PARTIAL' | 'GARBLED';

/**
 * Deterministic Spanish grapheme-to-phoneme (G2P) converter for pediatric lexical stimuli.
 */
export function spanishWordToPhonemes(word: string): string[] {
  if (!word) return [];
  const w = word
    .trim()
    .toLowerCase()
    .replace(/á/g, 'a')
    .replace(/é/g, 'e')
    .replace(/í/g, 'i')
    .replace(/ó/g, 'o')
    .replace(/ú/g, 'u')
    .replace(/ü/g, 'u')
    .replace(/[^a-zñ]/g, '');

  const phonemes: string[] = [];
  let i = 0;
  const n = w.length;

  while (i < n) {
    const pair = i + 1 < n ? w.substring(i, i + 2) : '';
    if (pair === 'ch') {
      phonemes.push('ch');
      i += 2;
      continue;
    }
    if (pair === 'll') {
      phonemes.push('ll');
      i += 2;
      continue;
    }
    if (pair === 'rr') {
      phonemes.push('rr');
      i += 2;
      continue;
    }
    if (pair === 'qu' && i + 2 < n && (w[i + 2] === 'e' || w[i + 2] === 'i')) {
      phonemes.push('k');
      i += 2;
      continue;
    }
    if (pair === 'gu' && i + 2 < n && (w[i + 2] === 'e' || w[i + 2] === 'i')) {
      phonemes.push('g');
      i += 2;
      continue;
    }

    const ch = w[i];
    if (ch === 'h') {
      i += 1;
      continue;
    }
    if (ch === 'c') {
      if (i + 1 < n && (w[i + 1] === 'e' || w[i + 1] === 'i')) {
        phonemes.push('s');
      } else {
        phonemes.push('k');
      }
    } else if (ch === 'g') {
      if (i + 1 < n && (w[i + 1] === 'e' || w[i + 1] === 'i')) {
        phonemes.push('x');
      } else {
        phonemes.push('g');
      }
    } else if (ch === 'ñ') {
      phonemes.push('ny');
    } else if (ch === 'v') {
      phonemes.push('b');
    } else if (ch === 'z') {
      phonemes.push('s');
    } else if (ch === 'q') {
      phonemes.push('k');
    } else if (ch === 'y') {
      phonemes.push(i === n - 1 ? 'i' : 'y');
    } else {
      phonemes.push(ch);
    }
    i += 1;
  }

  return phonemes;
}

/**
 * Positional Levenshtein phoneme alignment score (IPF in [0.0, 100.0]).
 * Correctly penalizes missing repeated syllables (e.g. ['m','a'] vs ['m','a','m','a'] = 50.0%).
 */
export function calculatePositionalPhonemeIpf(
  expectedPhonemes: string[],
  detectedPhonemes: string[]
): number {
  const exp = expectedPhonemes.map((p) => p.trim().toLowerCase()).filter(Boolean);
  const det = detectedPhonemes.map((p) => p.trim().toLowerCase()).filter(Boolean);

  if (exp.length === 0) {
    return det.length > 0 ? 100.0 : 0.0;
  }
  if (det.length === 0) {
    return 0.0;
  }

  const rows = exp.length + 1;
  const cols = det.length + 1;
  const dp: number[][] = Array.from({ length: rows }, () => Array(cols).fill(0));

  for (let r = 0; r < rows; r++) dp[r][0] = r;
  for (let c = 0; c < cols; c++) dp[0][c] = c;

  for (let r = 1; r < rows; r++) {
    for (let c = 1; c < cols; c++) {
      const cost = exp[r - 1] === det[c - 1] ? 0 : 1;
      dp[r][c] = Math.min(
        dp[r - 1][c] + 1,
        dp[r][c - 1] + 1,
        dp[r - 1][c - 1] + cost
      );
    }
  }

  const dist = dp[exp.length][det.length];
  const rawScore = Math.max(0.0, 1.0 - dist / exp.length) * 100.0;
  return Math.min(100.0, Math.round(rawScore * 10) / 10);
}

export class MockASRService {
  private static simulatedBehavior: SimulatedASRBehavior = 'PERFECT';

  public static setSimulationMode(mode: SimulatedASRBehavior): void {
    this.simulatedBehavior = mode;
  }

  public static getSimulationMode(): SimulatedASRBehavior {
    return this.simulatedBehavior;
  }

  public static async evaluateSpeech(
    targetWord: string,
    expectedPhonemes: string[],
    targetPhoneme?: string,
    minIpfThreshold = 80.0
  ): Promise<ASRResult> {
    await new Promise((resolve) => setTimeout(resolve, 250));

    const resolvedExpected =
      expectedPhonemes && expectedPhonemes.length > 0
        ? expectedPhonemes
        : spanishWordToPhonemes(targetWord);

    let detected: string[] = [];
    let utterance = targetWord.toLowerCase();

    switch (this.simulatedBehavior) {
      case 'PERFECT':
        detected = [...resolvedExpected];
        utterance = targetWord.toLowerCase();
        break;

      case 'OMISSION_TARGET':
        detected = resolvedExpected.filter((p) => p !== targetPhoneme);
        utterance = targetWord.toLowerCase().replace(targetPhoneme?.toLowerCase() || '', '');
        break;

      case 'PARTIAL':
        detected = resolvedExpected.slice(0, Math.max(1, Math.floor(resolvedExpected.length / 2)));
        utterance = detected.join('');
        break;

      case 'GARBLED':
        detected = ['m', 'm'];
        utterance = 'mmm';
        break;
    }

    const ipfScore = calculatePositionalPhonemeIpf(resolvedExpected, detected);
    const isSuccess = ipfScore >= minIpfThreshold;

    return {
      expected_phonemes: resolvedExpected,
      detected_phonemes: detected,
      ipf_score: ipfScore,
      is_success: isSuccess,
      raw_transcription_utterance: utterance,
    };
  }
}
