import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import ts from 'typescript';

const source = await readFile(new URL('../src/experiencePreferences.ts', import.meta.url), 'utf8');
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 }
}).outputText;
const moduleUrl = `data:text/javascript;base64,${Buffer.from(compiled).toString('base64')}`;
const {
  DEFAULT_EXPERIENCE_PREFERENCES,
  EXPERIENCE_PREFERENCES_KEY,
  loadExperiencePreferences,
  normalizeExperiencePreferences,
  saveExperiencePreferences
} = await import(moduleUrl);

test('experience preferences normalize unknown values and preserve supported choices', () => {
  assert.deepEqual(normalizeExperiencePreferences({
    assistantStyle: 'concise',
    preferredLanguage: 'tanglish',
    theme: 'midnight',
    density: 'compact',
    motion: 'reduced',
    animationsEnabled: false,
    ignored: 'value'
  }), {
    assistantStyle: 'concise',
    preferredLanguage: 'tanglish',
    theme: 'midnight',
    density: 'compact',
    motion: 'reduced',
    animationsEnabled: false
  });
  assert.deepEqual(normalizeExperiencePreferences({ assistantStyle: 'arbitrary' }), DEFAULT_EXPERIENCE_PREFERENCES);
});

test('experience preferences persist and recover from invalid browser storage', () => {
  const data = new Map();
  const storage = {
    getItem(key) { return data.get(key) ?? null; },
    setItem(key, value) { data.set(key, value); }
  };
  const preferences = { ...DEFAULT_EXPERIENCE_PREFERENCES, preferredLanguage: 'ta-IN' };
  saveExperiencePreferences(preferences, storage);
  assert.equal(data.has(EXPERIENCE_PREFERENCES_KEY), true);
  assert.deepEqual(loadExperiencePreferences(storage), preferences);
  data.set(EXPERIENCE_PREFERENCES_KEY, '{bad json');
  assert.deepEqual(loadExperiencePreferences(storage), DEFAULT_EXPERIENCE_PREFERENCES);
});
