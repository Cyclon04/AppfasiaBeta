import { ActivityItem, DiagnosticRules, SessionRecipe } from '../../types/recipe';
import { TerminationReason } from '../../types/telemetry';
import { OFFLINE_DIAGNOSTIC_BANK } from './offlineDiagnosticBank';

export interface DiagnosticStepResult {
  finished: boolean;
  terminationReason?: TerminationReason;
  nextActivity: ActivityItem | null;
  currentLevel: number;
  basalEstablished: boolean;
  basalLevel: number | null;
  basalConsecutiveSuccessCount: number;
  ceilingConsecutiveFailureCount: number;
  totalInteractionsCount: number;
}

/**
 * Local real-time adaptive diagnostic engine (Basal & Ceiling).
 * Operates strictly deterministically offline using pre-loaded diagnostic_bank
 * (Levels 1-5) + offlineDiagnosticBank fallback, with zero live CRE/LLM calls.
 */
export class AdaptiveDiagnosticEngine {
  private currentLevel: number;
  private basalRequired: number;
  private ceilingRequired: number;
  private maxInteractions: number;

  private levelHits = 0;
  private levelMisses = 0;
  private ceilingConsecutiveFailures = 0;
  private totalInteractions = 0;
  private basalEstablished = false;
  private basalLevel: number | null = null;

  private usedKeys = new Set<string>();
  private bankByLevel: Record<number, ActivityItem[]>;
  private fallbackActivities: ActivityItem[];

  constructor(recipe: SessionRecipe) {
    this.currentLevel = Math.min(5, Math.max(1, recipe.assigned_level || 1));
    const rules: DiagnosticRules | null | undefined = recipe.diagnostic_rules;
    this.basalRequired = rules?.basal_consecutive_success_required ?? 3;
    this.ceilingRequired = rules?.ceiling_consecutive_failures_required ?? 3;
    this.maxInteractions = rules?.max_interactions ?? 15;

    this.bankByLevel = { 1: [], 2: [], 3: [], 4: [], 5: [] };
    for (let lv = 1; lv <= 5; lv++) {
      const provided = recipe.diagnostic_bank?.[lv] ?? [];
      const fromActivities = (recipe.activities || []).filter(
        (a) => (a.suggested_level ?? this.currentLevel) === lv
      );
      const offline = OFFLINE_DIAGNOSTIC_BANK[lv] ?? [];
      this.bankByLevel[lv] = this.deduplicateActivities([
        ...provided,
        ...fromActivities,
        ...offline,
      ]);
    }
    this.fallbackActivities = [...(recipe.activities || [])];
  }

  private deduplicateActivities(items: ActivityItem[]): ActivityItem[] {
    const seen = new Set<string>();
    const out: ActivityItem[] = [];
    for (const item of items) {
      const key = item.atom_id || item.activity_id;
      if (key && seen.has(key)) continue;
      if (key) seen.add(key);
      out.push(item);
    }
    return out;
  }

  private markUsed(activity: ActivityItem | null): void {
    if (!activity) return;
    if (activity.atom_id) this.usedKeys.add(activity.atom_id);
    this.usedKeys.add(activity.activity_id);
  }

  private isUsed(activity: ActivityItem): boolean {
    if (activity.atom_id && this.usedKeys.has(activity.atom_id)) return true;
    return this.usedKeys.has(activity.activity_id);
  }

  public getInitialActivity(): ActivityItem | null {
    const first = this.pickNextForLevel(this.currentLevel) ?? this.fallbackActivities[0] ?? null;
    this.markUsed(first);
    return first;
  }

  private pickNextForLevel(level: number): ActivityItem | null {
    const candidates = this.bankByLevel[level] ?? [];
    for (const item of candidates) {
      if (!this.isUsed(item)) {
        return item;
      }
    }
    // Nearest level fallback if this level's pool is exhausted
    for (const delta of [1, -1, 2, -2, 3, -3, 4, -4]) {
      const nearLv = level + delta;
      if (nearLv >= 1 && nearLv <= 5) {
        const nearList = this.bankByLevel[nearLv] ?? [];
        for (const item of nearList) {
          if (!this.isUsed(item)) {
            return item;
          }
        }
      }
    }
    return null;
  }

  public recordResponse(isCorrect: boolean, traSec: number): DiagnosticStepResult {
    this.totalInteractions++;

    if (isCorrect) {
      this.ceilingConsecutiveFailures = 0;
      this.levelMisses = 0;
      // Fast-pass Basal criterion: TRA <= 4.0s. Slower correct answers do not count as ceiling errors.
      if (traSec <= 4.0) {
        this.levelHits++;
      } else {
        this.levelHits = 0;
      }

      if (this.levelHits >= this.basalRequired) {
        this.basalEstablished = true;
        this.basalLevel = Math.max(this.basalLevel ?? 1, this.currentLevel);
        if (this.currentLevel < 5) {
          this.currentLevel++;
          this.levelHits = 0;
        }
      }
    } else {
      this.levelHits = 0;
      this.levelMisses++;
      this.ceilingConsecutiveFailures++;

      // Dynamic DOWN: if child fails 2 items before establishing Basal at current level, step down
      if (!this.basalEstablished && this.levelMisses >= 2 && this.currentLevel > 1) {
        this.currentLevel--;
        this.levelMisses = 0;
        this.ceilingConsecutiveFailures = 0;
      } else if (this.ceilingConsecutiveFailures >= this.ceilingRequired) {
        return {
          finished: true,
          terminationReason: 'CEILING_REACHED',
          nextActivity: null,
          currentLevel: this.currentLevel,
          basalEstablished: this.basalEstablished,
          basalLevel: this.basalLevel,
          basalConsecutiveSuccessCount: this.levelHits,
          ceilingConsecutiveFailureCount: this.ceilingConsecutiveFailures,
          totalInteractionsCount: this.totalInteractions,
        };
      }
    }

    if (this.totalInteractions >= this.maxInteractions) {
      return {
        finished: true,
        terminationReason: this.basalEstablished ? 'BASAL_CONFIRMED' : 'COMPLETED_NORMALLY',
        nextActivity: null,
        currentLevel: this.currentLevel,
        basalEstablished: this.basalEstablished,
        basalLevel: this.basalLevel,
        basalConsecutiveSuccessCount: this.levelHits,
        ceilingConsecutiveFailureCount: this.ceilingConsecutiveFailures,
        totalInteractionsCount: this.totalInteractions,
      };
    }

    const nextActivity = this.pickNextForLevel(this.currentLevel);
    if (!nextActivity) {
      return {
        finished: true,
        terminationReason: this.basalEstablished ? 'BASAL_CONFIRMED' : 'COMPLETED_NORMALLY',
        nextActivity: null,
        currentLevel: this.currentLevel,
        basalEstablished: this.basalEstablished,
        basalLevel: this.basalLevel,
        basalConsecutiveSuccessCount: this.levelHits,
        ceilingConsecutiveFailureCount: this.ceilingConsecutiveFailures,
        totalInteractionsCount: this.totalInteractions,
      };
    }

    this.markUsed(nextActivity);
    return {
      finished: false,
      nextActivity,
      currentLevel: this.currentLevel,
      basalEstablished: this.basalEstablished,
      basalLevel: this.basalLevel,
      basalConsecutiveSuccessCount: this.levelHits,
      ceilingConsecutiveFailureCount: this.ceilingConsecutiveFailures,
      totalInteractionsCount: this.totalInteractions,
    };
  }
}
