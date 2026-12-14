import CommandIcon from './CommandIcon';
import type { CommandIconName } from './CommandIcon';
import CinematicAvatar from './CinematicAvatar';
import type { AvatarState } from './CinematicAvatar';

type Capability = 'code' | 'learn' | 'analyze' | 'create' | 'automate';

interface Props {
  displayName: string;
  imageGenerationConfigured: boolean;
  avatarState: AvatarState;
  onSelect: (capability: Capability) => void;
}

const capabilities: Array<{ id: Capability; label: string; icon: CommandIconName }> = [
  { id: 'code', label: 'Code & Build', icon: 'code' },
  { id: 'learn', label: 'Learn & Explain', icon: 'chat' },
  { id: 'analyze', label: 'Analyze', icon: 'eye' },
  { id: 'create', label: 'Create', icon: 'agent' },
  { id: 'automate', label: 'Automate', icon: 'orbit' }
];

export default function CommandCenterHero({
  displayName,
  imageGenerationConfigured,
  avatarState,
  onSelect
}: Props) {
  return (
    <section className="command-hero-panels" aria-label="CLIRO assistant command environment">
      <div className="command-hero-copy">
        <span className="eyebrow">PERSONAL AI SYSTEM · 2060</span>
        <h2>HELLO, <span>{displayName.toUpperCase()}.</span></h2>
        <p className="command-hero-identity">I'M CLIRO <strong>2060</strong></p>
        <p className="command-hero-description">
          Your personal intelligence system for coding, research, creativity and daily productivity.
        </p>
        <span className="command-hero-status"><i /> LOCAL INTELLIGENCE · PRIVATE BY DESIGN</span>
      </div>

      <CinematicAvatar state={avatarState} />

      <nav className="hero-capability-rail" aria-label="AI capabilities">
        {capabilities.map(capability => {
          const unavailable = capability.id === 'create' && !imageGenerationConfigured;
          return (
            <button
              type="button"
              key={capability.id}
              disabled={unavailable}
              title={unavailable ? 'Image generation is not configured in the backend.' : capability.label}
              onClick={() => onSelect(capability.id)}
            >
              <CommandIcon name={capability.icon} size={16} />
              <span>{capability.label}</span>
              {unavailable && <small>UNAVAILABLE</small>}
            </button>
          );
        })}
      </nav>
    </section>
  );
}
