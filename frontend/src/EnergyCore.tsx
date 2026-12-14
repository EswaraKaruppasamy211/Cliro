interface Props {
  className?: string;
  x?: number;
  y?: number;
  width?: number;
  height?: number;
}

export default function EnergyCore({ className, x, y, width = 320, height = width }: Props) {
  return (
    <svg
      className={className}
      x={x}
      y={y}
      width={width}
      height={height}
      viewBox="0 0 320 320"
      focusable="false"
      aria-hidden="true"
    >
      <defs>
        <radialGradient id="orb-surface" cx="34%" cy="28%" r="74%">
          <stop offset="0" stopColor="#e6ffff" />
          <stop offset=".12" stopColor="#80f2ff" />
          <stop offset=".38" stopColor="#20a9d0" />
          <stop offset=".72" stopColor="#075078" />
          <stop offset="1" stopColor="#03111f" />
        </radialGradient>
        <radialGradient id="orb-heart" cx="38%" cy="34%" r="70%">
          <stop offset="0" stopColor="#f4ffff" />
          <stop offset=".26" stopColor="#9bffff" />
          <stop offset=".7" stopColor="#11bff0" />
          <stop offset="1" stopColor="#006194" stopOpacity=".1" />
        </radialGradient>
        <linearGradient id="orb-current" x1="0" x2="1" y1="0" y2="1">
          <stop offset="0" stopColor="#bdfcff" stopOpacity=".1" />
          <stop offset=".48" stopColor="#a1f7ff" />
          <stop offset="1" stopColor="#27bfff" stopOpacity=".08" />
        </linearGradient>
        <clipPath id="orb-clip">
          <circle cx="160" cy="160" r="76" />
        </clipPath>
      </defs>
      <ellipse cx="160" cy="273" rx="91" ry="15" fill="#00d9ff" opacity=".12" />
      <g transform="translate(160 160) scale(1.48) translate(-160 -160)">
        <circle className="orb-surface" cx="160" cy="160" r="78" fill="url(#orb-surface)" />
        <circle cx="160" cy="160" r="77" fill="none" stroke="#bafcff" strokeOpacity=".7" strokeWidth="1.2" />
        <g clipPath="url(#orb-clip)">
          <path className="orb-energy-stream orb-energy-stream-one" d="M56 133c38 17 58-54 101-26s47 63 107 37" fill="none" stroke="url(#orb-current)" strokeWidth="2" />
          <path className="orb-energy-stream orb-energy-stream-two" d="M70 195c35-45 63-14 90-36 35-29 48-40 91-25" fill="none" stroke="#80eeff" strokeOpacity=".72" strokeWidth="1.2" />
          <path className="orb-energy-stream orb-energy-stream-three" d="M82 103c27 38 21 87 70 107s69-4 93 19" fill="none" stroke="#31d8ff" strokeOpacity=".58" strokeWidth="1" />
          <ellipse className="orb-latitude orb-latitude-one" cx="160" cy="160" rx="80" ry="25" fill="none" stroke="#b8fbff" strokeOpacity=".56" strokeWidth="1" />
          <ellipse className="orb-latitude orb-latitude-two" cx="160" cy="160" rx="35" ry="78" fill="none" stroke="#6deaff" strokeOpacity=".3" strokeWidth="1" />
          <path d="M82 160h156M97 122h126M97 198h126" fill="none" stroke="#b6faff" strokeOpacity=".15" strokeWidth=".8" />
        </g>
        <circle className="orb-heart-halo" cx="160" cy="160" r="38" fill="url(#orb-heart)" opacity=".72" />
        <circle className="orb-heart-core" cx="160" cy="160" r="16" fill="url(#orb-heart)" />
        <circle cx="155" cy="154" r="4" fill="#fff" opacity=".94" />
        <path d="M89 110a92 92 0 0 1 121-28" fill="none" stroke="#e1ffff" strokeOpacity=".58" strokeWidth="2" />
      </g>
    </svg>
  );
}
