import EnergyCore from './EnergyCore';
import type { HeadRotation } from './VisionVoiceControls';

interface Props {
  headRotation: HeadRotation | null;
}

export default function HolographicGlobe({ headRotation }: Props) {
  const yaw = headRotation?.yaw ?? 0;
  const pitch = headRotation?.pitch ?? 0;
  const roll = headRotation?.roll ?? 0;

  return (
    <div className="holographic-globe" aria-hidden="true">
      <div className="globe-atmosphere" />
      <svg className="globe-artwork" viewBox="0 0 600 600" focusable="false">
        <circle className="globe-halo" cx="300" cy="300" r="220" />
        <g
          className="globe-core-tracker"
          style={{ transform: `translate(${yaw * 0.25}px, ${pitch * 0.25}px) rotate(${roll}deg)` }}
        >
          <EnergyCore className="globe-core-artwork" x={140} y={140} />
        </g>
        <circle className="globe-outline" cx="300" cy="300" r="220" />
        <ellipse className="globe-orbit orbit-a" cx="300" cy="300" rx="270" ry="92" />
        <ellipse className="globe-orbit orbit-b" cx="300" cy="300" rx="92" ry="270" />
        <ellipse className="globe-orbit orbit-c" cx="300" cy="300" rx="258" ry="160" />
        <ellipse className="globe-orbit orbit-d" cx="300" cy="300" rx="245" ry="126" />
        <ellipse className="globe-orbit orbit-e" cx="300" cy="300" rx="278" ry="230" />
        <circle className="globe-hud-ring" cx="300" cy="300" r="280" />
        <g className="orbit-particle-track orbit-track-a"><circle cx="300" cy="208" r="3" /></g>
        <g className="orbit-particle-track orbit-track-b"><circle cx="392" cy="300" r="2.5" /></g>
        <g className="orbit-particle-track orbit-track-c"><circle cx="300" cy="132" r="2" /></g>
        <g className="orbit-particle-track orbit-track-d"><circle cx="300" cy="174" r="2.5" /></g>
        <g className="globe-hud-ticks">
          <path d="M300 10v17m0 546v17M10 300h17m546 0h17M95 95l12 12m386 386 12 12M505 95l-12 12M107 493l-12 12" />
          <circle cx="300" cy="18" r="3" />
          <circle cx="582" cy="300" r="3" />
          <circle cx="300" cy="582" r="3" />
          <circle cx="18" cy="300" r="3" />
        </g>
        <g className="globe-particles">
          <circle cx="82" cy="247" r="2" />
          <circle cx="493" cy="152" r="2" />
          <circle cx="464" cy="455" r="2" />
          <circle cx="154" cy="478" r="2" />
          <circle cx="540" cy="356" r="1.5" />
          <circle cx="114" cy="382" r="1.5" />
        </g>
        <path className="globe-scan-line" d="M62 286h476" />
      </svg>
    </div>
  );
}
