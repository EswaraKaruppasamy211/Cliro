export type AssistantStyle = 'professional' | 'friendly' | 'concise' | 'detailed';
export type InteractionLanguage = 'auto' | 'en-IN' | 'ta-IN' | 'tanglish';
export type ExperienceTheme = 'holographic' | 'midnight' | 'high-contrast';
export type UiDensity = 'comfortable' | 'compact';
export type MotionPreference = 'system' | 'reduced';

export interface ExperiencePreferences {
  assistantStyle: AssistantStyle;
  preferredLanguage: InteractionLanguage;
  theme: ExperienceTheme;
  density: UiDensity;
  motion: MotionPreference;
  animationsEnabled: boolean;
}

export const EXPERIENCE_PREFERENCES_KEY = 'cliro.experience.preferences.v1';

export const DEFAULT_EXPERIENCE_PREFERENCES: ExperiencePreferences = {
  assistantStyle: 'friendly',
  preferredLanguage: 'auto',
  theme: 'holographic',
  density: 'comfortable',
  motion: 'system',
  animationsEnabled: true
};

const assistantStyles: AssistantStyle[] = ['professional', 'friendly', 'concise', 'detailed'];
const interactionLanguages: InteractionLanguage[] = ['auto', 'en-IN', 'ta-IN', 'tanglish'];
const themes: ExperienceTheme[] = ['holographic', 'midnight', 'high-contrast'];
const densities: UiDensity[] = ['comfortable', 'compact'];
const motionPreferences: MotionPreference[] = ['system', 'reduced'];

export function normalizeExperiencePreferences(value: unknown): ExperiencePreferences {
  const input = value && typeof value === 'object' ? value as Partial<ExperiencePreferences> : {};
  return {
    assistantStyle: assistantStyles.includes(input.assistantStyle as AssistantStyle)
      ? input.assistantStyle as AssistantStyle
      : DEFAULT_EXPERIENCE_PREFERENCES.assistantStyle,
    preferredLanguage: interactionLanguages.includes(input.preferredLanguage as InteractionLanguage)
      ? input.preferredLanguage as InteractionLanguage
      : DEFAULT_EXPERIENCE_PREFERENCES.preferredLanguage,
    theme: themes.includes(input.theme as ExperienceTheme)
      ? input.theme as ExperienceTheme
      : DEFAULT_EXPERIENCE_PREFERENCES.theme,
    density: densities.includes(input.density as UiDensity)
      ? input.density as UiDensity
      : DEFAULT_EXPERIENCE_PREFERENCES.density,
    motion: motionPreferences.includes(input.motion as MotionPreference)
      ? input.motion as MotionPreference
      : DEFAULT_EXPERIENCE_PREFERENCES.motion,
    animationsEnabled: typeof input.animationsEnabled === 'boolean'
      ? input.animationsEnabled
      : DEFAULT_EXPERIENCE_PREFERENCES.animationsEnabled
  };
}

export function loadExperiencePreferences(storage?: Pick<Storage, 'getItem'>): ExperiencePreferences {
  try {
    const stored = (storage ?? window.localStorage).getItem(EXPERIENCE_PREFERENCES_KEY);
    return stored ? normalizeExperiencePreferences(JSON.parse(stored)) : DEFAULT_EXPERIENCE_PREFERENCES;
  } catch {
    return DEFAULT_EXPERIENCE_PREFERENCES;
  }
}

export function saveExperiencePreferences(
  preferences: ExperiencePreferences,
  storage?: Pick<Storage, 'setItem'>
): void {
  (storage ?? window.localStorage).setItem(
    EXPERIENCE_PREFERENCES_KEY,
    JSON.stringify(normalizeExperiencePreferences(preferences))
  );
}
