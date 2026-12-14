import type { ReactNode } from 'react';
import HolographicAssistant from './HolographicAssistant';
import type { AssistantVisualState } from './HolographicAssistant';
import type { HeadRotation } from './VisionVoiceControls';

interface Props {
  displayName: string;
  avatarState: AssistantVisualState;
  mouthOpen: number;
  headRotation: HeadRotation | null;
  chatConsole: ReactNode;
}

export default function CommandCenter({
  displayName,
  avatarState,
  mouthOpen,
  headRotation,
  chatConsole
}: Props) {
  return (
    <div className="command-center-stage">
      {/* Upper Centerpiece: Space-Station Bridge + Floating Welcome Card + 3D AI Assistant */}
      <section className="command-hero-panels" aria-label="CLIRO 2060 Holographic Assistant Stage">
        <div className="bridge-window-frame" aria-hidden="true">
          <div className="bridge-skyline" />
          <div className="bridge-planet" />
        </div>

        <div className="command-hero-copy">
          <div className="hero-greeting-card">
            <h2>
              Hello, <span>{displayName}!</span> <span className="hero-wave" aria-hidden="true">👋</span>
            </h2>
            <p className="command-hero-identity">
              I&apos;m <strong>CLIRO <span>2060</span></strong>
            </p>
            <p className="command-hero-subtitle">Your Next-Gen AI Companion</p>
            <p className="command-hero-pillars">
              Code <i>•</i> Research <i>•</i> Create <i>•</i> Innovate
            </p>
          </div>

          <blockquote className="hero-quote-card">
            <p>&ldquo;Dream Bigger...<br />Build Smarter...&rdquo;</p>
            <footer>— CLIRO</footer>
          </blockquote>
        </div>

        <HolographicAssistant state={avatarState} mouthOpen={mouthOpen} headRotation={headRotation} />
      </section>

      {/* Lower Centerpiece: Full Scrollable AI Chat Console */}
      <div className="command-chat-dock">
        {chatConsole}
      </div>
    </div>
  );
}

