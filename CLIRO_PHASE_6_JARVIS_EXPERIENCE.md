# CLIRO Phase 6 — Advanced JARVIS Experience

## UI architecture

Phase 6 preserves the existing React command center, chat console, navigation, provider dashboard, system telemetry, Personal Memory, Personal Manager, Knowledge Hub, Smart PC view, browser bridge, and gesture controls. The command center now has direct shortcuts to the existing system and assistant modules; it does not replace their pages or duplicate their backend logic.

Experience preferences are stored locally in the browser under `cliro.experience.preferences.v1`. Speech preferences continue using the existing speech preference key. No new dependencies or API endpoints were added.

## Voice architecture and interaction

- Voice recognition remains browser-native `SpeechRecognition` / `webkitSpeechRecognition` and only starts after the user activates **Enable Voice** or the visible voice control.
- Continuous listening restarts only while the explicit voice-enabled state remains active. **Disable Voice** and **Emergency Stop** stop recognition; cleanup aborts recognition on unmount.
- The voice controls show assistant state, recognition language, last recognized input, and an active-microphone privacy notice. The inactive dock says voice is off; CLIRO does not claim to run a background wake-word listener.
- English, Tamil, Tanglish, and automatic recognition preferences are supported. Tanglish uses English (India) recognition because the browser API accepts a recognition locale rather than a Tanglish mode.
- “Start voice mode” and “stop listening” are handled as bounded local controls. Speech synthesis keeps the existing stop, interrupt, and repeat behavior.
- Speech output remains browser-local. The available voice is selected by the user or chosen from available browser voices, with Tamil and English locale preferences considered. Voice, rate, pitch, volume, and typed-response speech controls remain in Settings.

Browser and operating-system speech support varies. Starting the microphone may invoke the browser's permission prompt; no microphone or camera is started silently.

## Assistant state system and animations

The existing holographic assistant now distinguishes idle, listening, thinking, executing, speaking, success, and error states. The command-center state mapping gives execution and request processing priority over an enabled listener, so the interface does not misleadingly show “Listening” while CLIRO is thinking or executing.

The existing SVG `EnergyCore` is reused in the assistant's holographic mark. State changes affect the existing rings and core glow using lightweight CSS/SVG; no 3D engine or recurring background work was added. Reduced motion follows the operating-system preference by default and can be set to **Reduce motion**. Assistant animations can also be disabled separately.

## Personality and experience settings

Settings include Professional, Friendly, Concise, and Detailed communication styles; Automatic, English, Tamil, and Tanglish response language; Holographic cyan, Midnight blue, and High contrast themes; Comfortable and Compact density; system/reduced motion; and an assistant animation toggle.

The frontend sends only the selected style/language enums with a chat request. The Python backend validates those values and translates them into fixed instructions; it does not accept arbitrary prompt text for these preference fields. User preferences do not change provider selection, cloud consent, document/memory/project sharing, or PC-action approvals. Existing speech controls provide speech-output volume and enable/disable behavior; CLIRO does not play notification sounds automatically.

## Accessibility and responsive layout

Controls are labeled, keyboard accessible, and expose assistant/voice status to assistive technology. Existing system reduced-motion CSS remains in place; the explicit preference applies the same low-motion treatment across the app. Compact density and high-contrast accent/surface overrides are scoped to the app shell.

The Settings panel was checked at 1280 × 900 desktop, 768 × 1024 tablet, and 390 × 844 mobile viewport sizes in the local browser preview. The settings region remained visible and the app shell had no horizontal overflow at any tested width. Physical-device behavior was not independently verified.

## API integrations and privacy

No routes were introduced or removed. `/api/ai/chat` accepts two optional fields:

- `communicationStyle`: `professional`, `friendly`, `concise`, or `detailed`
- `responseLanguage`: `auto`, `en-IN`, `ta-IN`, or `tanglish`

Unsupported values return HTTP 400. Existing AI provider routing, local-first default, explicit cloud fallback, context-sharing consents, permissions, and structured action approvals are unchanged. The preference fields contain no API credentials or personal context.

## Performance decisions

- Reused browser APIs and existing SVG/CSS; added no package dependencies.
- Preserved the existing listener lifecycle and stop/cleanup logic.
- Avoided additional polling, continuous visualizers, model calls, and background audio.
- The app honors reduced-motion settings and can disable assistant animation entirely.

## Verification

- `npm run build` — passed, including TypeScript project checks and Vite production build.
- `npm run lint` — passed; existing React warnings remain in the project.
- Frontend Node tests — 40 passed; one existing `activity.test.mjs` assertion still expects the hardcoded `D:\CLIROProjects` text in `App.tsx`. It was not weakened or changed.
- `python -m unittest discover -s . -p 'test_*.py'` — 182 tests passed.
- `python -m py_compile cliro_backend.py` — passed.
- Browser preview — desktop Settings navigation and Settings rendering verified; 390 × 844 mobile viewport had no horizontal overflow.
- Live Ollama verification — `GET /api/tags` succeeded; a bounded `qwen3:1.7b` response completed both directly against Ollama and through CLIRO `/api/ai/chat`, which reported provider `OLLAMA`.
- OpenAI is not configured in this environment; no live OpenAI claim is made.
- Physical microphone, Tamil voice quality, browser permission prompts, and tablet/mobile devices require manual verification.

## Instructions and limitations

Open **Settings → Assistant and accessibility** to set personality, response language, theme, density, and motion. Use **Settings → Response voice** to choose a browser voice and adjust speech settings. Click **Enable Voice** to begin listening; use **Disable Voice** or **Emergency Stop** to stop it. “Start voice mode” can also be entered in chat; it requests browser voice activation but does not bypass permission prompts.

Voice recognition and synthesis depend on the browser and installed OS voices. Tanglish recognition is approximated with English (India), and a browser without a Tamil speech voice may not speak Tamil correctly. No microphone was activated during verification.
