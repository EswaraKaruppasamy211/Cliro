import cliroAssistantImg from './assets/cliro-assistant.jpg';
import EnergyCore from './EnergyCore';
import type { HeadRotation } from './VisionVoiceControls';

export type AssistantVisualState = 'idle' | 'listening' | 'thinking' | 'executing' | 'speaking' | 'success' | 'error';

interface Props {
  state: AssistantVisualState;
  mouthOpen?: number;
  headRotation?: HeadRotation | null;
}

export default function HolographicAssistant({ state, mouthOpen = 0, headRotation }: Props) {
  const yaw = headRotation ? Math.max(-10, Math.min(10, headRotation.yaw * 0.25)) : 0;
  const pitch = headRotation ? Math.max(-6, Math.min(6, headRotation.pitch * 0.2)) : 0;
  const clampedMouth = state === 'speaking' ? Math.min(1, Math.max(0, mouthOpen)) : 0;

  return (
    <figure
      className="holographic-assistant"
      data-state={state}
      aria-label={`CLIRO 2060 holographic AI assistant, status ${state}`}
    >
      {/* Space-station bridge atmosphere & volumetric backlight */}
      <div className="assistant-bridge-glow" aria-hidden="true" />
      <div className="assistant-floor-projector" aria-hidden="true" />

      {/* Animated holographic scanning rings behind/around the assistant */}
      <div className="assistant-hud-ring assistant-hud-ring-outer" aria-hidden="true" />
      <div className="assistant-hud-ring assistant-hud-ring-mid" aria-hidden="true" />
      <div className="assistant-hud-ring assistant-hud-ring-orbit" aria-hidden="true" />

      {/* Speaking sonic ripple rings */}
      {state === 'speaking' && (
        <div className="assistant-voice-waves" aria-hidden="true">
          <span className="voice-ripple r1" />
          <span className="voice-ripple r2" />
        </div>
      )}

      {/* 3D Human-like AI Assistant Portrait with exact 16:9 stage for lip-sync alignment */}
      <div
        className="assistant-portrait-frame"
        style={
          headRotation
            ? { transform: `translate3d(${yaw}px, ${pitch}px, 0)` }
            : undefined
        }
      >
        <div className="assistant-portrait-stage">
          <img
            src={cliroAssistantImg}
            alt="CLIRO 2060 AI Companion"
            className="assistant-portrait-img"
            draggable={false}
          />
          {/* Synchronized Lip Movement Rig aligned to exact mouth coordinates (50.32%, 45.12%) */}
          <div
            className={`assistant-lip-rig ${state === 'speaking' ? 'speaking' : ''}`}
            aria-hidden="true"
          >
            <div
              className="assistant-mouth-cavity"
              style={{
                transform: `translate(-50%, -50%) scaleY(${0.08 + clampedMouth * 0.92}) scaleX(${0.86 + clampedMouth * 0.14})`,
                opacity: 0.15 + clampedMouth * 0.85
              }}
            >
              <span
                className="assistant-upper-teeth"
                style={{ opacity: clampedMouth > 0.25 ? (clampedMouth - 0.25) * 0.9 : 0 }}
              />
            </div>
            <div
              className="assistant-lower-lip"
              style={{
                transform: `translate(-50%, ${clampedMouth * 3.2}px) scaleY(${1 + clampedMouth * 0.18})`,
                opacity: clampedMouth > 0.05 ? 0.88 : 0
              }}
            />
          </div>
          <div className="assistant-holo-scanline" aria-hidden="true" />
        </div>
      </div>

      {/* Floating glowing CLIRO 'C' Hologram hovering above her outstretched hand */}
      <div className="assistant-c-hologram" aria-hidden="true">
        <div className="c-holo-ring c-holo-ring-1" />
        <div className="c-holo-ring c-holo-ring-2" />
        <div className="c-holo-core">
          <EnergyCore className="assistant-energy-core" width={34} height={34} />
          <span>C</span>
        </div>
      </div>

      {/* Ambient holographic particles */}
      <div className="assistant-particles" aria-hidden="true">
        <span className="holo-particle p1" />
        <span className="holo-particle p2" />
        <span className="holo-particle p3" />
        <span className="holo-particle p4" />
        <span className="holo-particle p5" />
        <span className="holo-particle p6" />
      </div>

      <figcaption className="assistant-state-badge">
        <span className="assistant-state-dot" aria-hidden="true" />
        <span>CLIRO CORE</span>
        <strong>{state === 'idle' ? 'ONLINE' : state.toUpperCase()}</strong>
      </figcaption>
    </figure>
  );
}
