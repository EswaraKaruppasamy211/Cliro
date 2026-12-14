import EnergyCore from './EnergyCore';

export type AvatarState = 'idle' | 'thinking' | 'listening' | 'speaking' | 'error';

interface Props {
  state: AvatarState;
}

export default function CinematicAvatar({ state }: Props) {
  return (
    <figure className="cinematic-avatar" data-state={state} aria-label={`CLIRO holographic energy core, ${state}`}>
      <div className="avatar-hologram-backlight" aria-hidden="true" />
      <div className="avatar-energy-ring avatar-energy-ring-outer" aria-hidden="true" />
      <div className="avatar-energy-ring avatar-energy-ring-inner" aria-hidden="true" />
      <div className="avatar-orbit avatar-orbit-horizontal" aria-hidden="true" />
      <div className="avatar-orbit avatar-orbit-diagonal" aria-hidden="true" />
      <div className="avatar-core-shell" aria-hidden="true">
        <EnergyCore className="avatar-core-artwork" />
      </div>
      <div className="avatar-orbit-logo" aria-hidden="true">C</div>
      <span className="avatar-energy-particle avatar-energy-particle-one" aria-hidden="true" />
      <span className="avatar-energy-particle avatar-energy-particle-two" aria-hidden="true" />
      <span className="avatar-energy-particle avatar-energy-particle-three" aria-hidden="true" />
      <span className="avatar-energy-particle avatar-energy-particle-four" aria-hidden="true" />
      <figcaption className="avatar-caption">
        <span>CLIRO NEURAL CORE</span>
        <strong>{state === 'idle' ? 'READY' : state.toUpperCase()}</strong>
      </figcaption>
    </figure>
  );
}
