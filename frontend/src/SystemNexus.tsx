export interface TelemetrySample {
  cpu: number;
  ram: number;
  storage: number;
  at: string;
}

interface MetricRingProps {
  label: string;
  percentage: number | null;
  color: string;
  glow: string;
  detail?: string;
}

function MetricRing({ label, percentage, color, glow, detail }: MetricRingProps) {
  const clamped = percentage === null ? 0 : Math.min(100, Math.max(0, Math.round(percentage)));
  const radius = 24;
  const circumference = 2 * Math.PI * radius;
  const dashOffset = circumference - (clamped / 100) * circumference;

  return (
    <div className="nexus-ring-card" title={detail ? `${label}: ${clamped}% (${detail})` : `${label}: ${percentage === null ? 'Unavailable' : `${clamped}%`}`}>
      <div className="nexus-ring-wrap">
        <svg className="nexus-ring-svg" viewBox="0 0 60 60" aria-hidden="true">
          <circle className="nexus-ring-track" cx="30" cy="30" r={radius} />
          <circle
            className="nexus-ring-fill"
            cx="30"
            cy="30"
            r={radius}
            stroke={color}
            strokeDasharray={circumference}
            strokeDashoffset={percentage === null ? circumference : dashOffset}
            style={{ filter: `drop-shadow(0 0 5px ${glow})` }}
          />
        </svg>
        <span className="nexus-ring-value">{percentage === null ? '—' : `${clamped}%`}</span>
      </div>
      <span className="nexus-ring-label">{label}</span>
      {detail && <small className="nexus-ring-detail">{detail}</small>}
    </div>
  );
}

interface Props {
  cpuPercentage: number | null;
  ramPercentage: number | null;
  storagePercentage: number | null;
  batteryPercentage: number | null;
  batteryDetail?: string;
  osLabel?: string;
  backendOnline: boolean | null;
  telemetryHistory: TelemetrySample[];
}

export default function SystemNexus({
  cpuPercentage,
  ramPercentage,
  storagePercentage,
  batteryPercentage,
  batteryDetail,
  osLabel,
  backendOnline,
  telemetryHistory
}: Props) {
  const samples = telemetryHistory.length > 0
    ? telemetryHistory
    : cpuPercentage !== null || ramPercentage !== null
      ? [{ cpu: cpuPercentage ?? 0, ram: ramPercentage ?? 0, storage: storagePercentage ?? 0, at: '' }]
      : [];

  const buildPolyline = (values: number[], width: number, height: number): string => {
    if (values.length === 0) return '';
    if (values.length === 1) {
      const y = height - (Math.min(100, Math.max(0, values[0])) / 100) * (height - 8) - 4;
      return `0,${y.toFixed(1)} ${width},${y.toFixed(1)}`;
    }
    return values
      .map((val, idx) => {
        const x = (idx / (values.length - 1)) * width;
        const y = height - (Math.min(100, Math.max(0, val)) / 100) * (height - 8) - 4;
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(' ');
  };

  const w = 260;
  const h = 44;
  const cpuLine = buildPolyline(samples.map(s => s.cpu), w, h);
  const ramLine = buildPolyline(samples.map(s => s.ram), w, h);
  const cpuArea = cpuLine ? `0,${h} ${cpuLine} ${w},${h}` : '';

  return (
    <section className="nexus-panel" aria-label="System Nexus live hardware telemetry">
      <div className="nexus-panel-header">
        <div className="nexus-panel-title">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />
          </svg>
          <span>SYSTEM NEXUS</span>
        </div>
        <span className={`nexus-health-dot ${backendOnline === null ? 'checking' : backendOnline ? 'online' : 'offline'}`} title={osLabel || 'System telemetry'} />
      </div>

      <div className="nexus-rings-grid">
        <MetricRing label="CPU" percentage={cpuPercentage} color="#00e5ff" glow="rgba(0, 229, 255, 0.7)" />
        <MetricRing label="RAM" percentage={ramPercentage} color="#a855f7" glow="rgba(168, 85, 247, 0.7)" />
        <MetricRing label="STORAGE" percentage={storagePercentage} color="#00ffa3" glow="rgba(0, 255, 163, 0.65)" />
        <MetricRing
          label="BATTERY"
          percentage={batteryPercentage}
          color="#38bdf8"
          glow="rgba(56, 189, 248, 0.65)"
          detail={batteryDetail}
        />
      </div>

      <div className="nexus-sparkline-box" title="Live CPU (cyan) & RAM (violet) telemetry samples">
        <div className="nexus-sparkline-legend">
          <span><i style={{ background: '#00e5ff' }} />CPU</span>
          <span><i style={{ background: '#a855f7' }} />RAM</span>
          <small>{osLabel ? osLabel.split(' ')[0] : 'TELEMETRY'}</small>
        </div>
        <svg className="nexus-sparkline-svg" viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" aria-hidden="true">
          <defs>
            <linearGradient id="cpu-area-grad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#00e5ff" stopOpacity="0.32" />
              <stop offset="100%" stopColor="#00e5ff" stopOpacity="0.02" />
            </linearGradient>
          </defs>
          <line x1="0" y1={h * 0.5} x2={w} y2={h * 0.5} stroke="rgba(100, 170, 220, 0.12)" strokeDasharray="3 3" />
          {cpuArea && <polygon points={cpuArea} fill="url(#cpu-area-grad)" />}
          {ramLine && <polyline points={ramLine} fill="none" stroke="#a855f7" strokeWidth="1.4" strokeOpacity="0.85" />}
          {cpuLine && <polyline points={cpuLine} fill="none" stroke="#00e5ff" strokeWidth="1.7" />}
        </svg>
      </div>
    </section>
  );
}

