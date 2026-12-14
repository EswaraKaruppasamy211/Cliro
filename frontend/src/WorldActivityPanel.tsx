import type { ActivityEvent } from './activity';

interface Props {
  backendOnline: boolean | null;
  ollamaConnected: boolean;
  chromeConnected: boolean;
  activityEvents: ActivityEvent[];
  collapsed?: boolean;
}

export default function WorldActivityPanel({
  backendOnline,
  ollamaConnected,
  chromeConnected,
  activityEvents,
  collapsed = false
}: Props) {
  const latestEvent = activityEvents[activityEvents.length - 1];
  const connectionLabel =
    backendOnline === null
      ? 'Connecting'
      : backendOnline
        ? 'Connected'
        : 'Offline';
  const subLabel =
    latestEvent
      ? latestEvent.stage.replaceAll('_', ' ')
      : backendOnline
        ? ollamaConnected
          ? 'To Your World'
          : 'Local Link Active'
        : 'Awaiting Backend';

  if (collapsed) {
    return (
      <div className="world-activity-mini" title={`${connectionLabel} · ${subLabel}`}>
        <span className={`world-status-dot ${backendOnline === null ? 'checking' : backendOnline ? 'online' : 'offline'}`} />
      </div>
    );
  }

  return (
    <section className="world-activity-panel" aria-label="Live World Activity and Connection Status">
      <div className="world-globe-stage" aria-hidden="true">
        <div className="world-globe-glow" />
        <svg className="world-globe-svg" viewBox="0 0 220 150" focusable="false">
          <defs>
            <radialGradient id="world-sphere-grad" cx="40%" cy="35%" r="65%">
              <stop offset="0%" stopColor="#35e8ff" stopOpacity="0.45" />
              <stop offset="48%" stopColor="#0f559e" stopOpacity="0.55" />
              <stop offset="100%" stopColor="#041126" stopOpacity="0.95" />
            </radialGradient>
            <linearGradient id="world-arc-grad" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#00e5ff" stopOpacity="0.1" />
              <stop offset="50%" stopColor="#56f0ff" stopOpacity="0.95" />
              <stop offset="100%" stopColor="#9b4dff" stopOpacity="0.2" />
            </linearGradient>
            <clipPath id="world-globe-clip">
              <circle cx="110" cy="84" r="56" />
            </clipPath>
          </defs>

          {/* Orbital telemetry rings */}
          <ellipse className="world-orbit-ring world-orbit-a" cx="110" cy="84" rx="84" ry="24" />
          <ellipse className="world-orbit-ring world-orbit-b" cx="110" cy="84" rx="74" ry="18" />

          {/* Wireframe planet */}
          <circle cx="110" cy="84" r="56" fill="url(#world-sphere-grad)" stroke="rgba(85, 228, 255, 0.55)" strokeWidth="1.2" />
          <g clipPath="url(#world-globe-clip)" className="world-grid-layer">
            <ellipse cx="110" cy="84" rx="56" ry="18" fill="none" stroke="rgba(105, 234, 255, 0.25)" strokeWidth="0.8" />
            <ellipse cx="110" cy="84" rx="56" ry="38" fill="none" stroke="rgba(105, 234, 255, 0.2)" strokeWidth="0.8" />
            <ellipse cx="110" cy="84" rx="22" ry="56" fill="none" stroke="rgba(105, 234, 255, 0.26)" strokeWidth="0.8" />
            <ellipse cx="110" cy="84" rx="42" ry="56" fill="none" stroke="rgba(105, 234, 255, 0.18)" strokeWidth="0.8" />
            <line x1="54" y1="84" x2="166" y2="84" stroke="rgba(105, 234, 255, 0.22)" strokeWidth="0.8" />
            {/* Stylized continent outlines */}
            <path
              className="world-continents"
              d="M72 64c8-5 19-3 24 4 4 6-2 12 4 17 5 4 4 13-3 16-7 3-13-4-18-9-6-6-12-19-7-28zm48-8c11-4 24 1 30 10 5 8 2 19-6 24-6 4-9 12-16 12-7 0-10-8-8-15 2-7-8-10-7-18 1-6 2-11 7-13z"
            />
          </g>

          {/* Animated network transmission arcs */}
          <path className="world-tx-arc" d="M68 68 Q110 28 152 68" fill="none" stroke="url(#world-arc-grad)" strokeWidth="1.4" />
          <path className="world-tx-arc world-tx-arc-2" d="M74 98 Q110 56 146 92" fill="none" stroke="url(#world-arc-grad)" strokeWidth="1.1" />

          {/* Transmission nodes */}
          <circle className="world-node world-node-1" cx="68" cy="68" r="2.8" />
          <circle className="world-node world-node-2" cx="152" cy="68" r="2.8" />
          <circle className="world-node world-node-3" cx="110" cy="52" r="2.4" />
          <circle className="world-node world-node-4" cx="146" cy="92" r="2.2" />
        </svg>
      </div>

      <div className="world-status-card">
        <div className="world-status-primary">
          <span className={`world-status-dot ${backendOnline === null ? 'checking' : backendOnline ? 'online' : 'offline'}`} />
          <strong>{connectionLabel}</strong>
        </div>
        <span className="world-status-sub" title={latestEvent?.message || subLabel}>
          {subLabel}
        </span>
        <div className="world-telemetry-pills">
          <span className={ollamaConnected ? 'active' : ''}>AI {ollamaConnected ? 'LINKED' : 'IDLE'}</span>
          <span className={chromeConnected ? 'active' : ''}>WEB {chromeConnected ? 'BRIDGE' : 'LOCAL'}</span>
        </div>
      </div>
    </section>
  );
}

