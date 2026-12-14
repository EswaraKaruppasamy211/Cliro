import type { ReactNode } from 'react';
import { activityMarkFor } from './activity';
import type { ActivityEvent } from './activity';
import type { SpeechPlaybackState } from './speech';

interface Props {
  agentState: 'idle' | 'listening' | 'thinking' | 'vision' | 'executing' | 'success' | 'error';
  speechPlaybackState: SpeechPlaybackState;
  voiceEnabled: boolean;
  cameraState: string;
  projectBusy: boolean;
  recentEvents: ActivityEvent[];
  stopControl?: ReactNode;
  onViewHistory: () => void;
}

export default function ActivityFeed({
  agentState,
  speechPlaybackState,
  voiceEnabled,
  cameraState,
  projectBusy,
  recentEvents,
  stopControl,
  onViewHistory
}: Props) {
  const currentActivity = (() => {
    if (speechPlaybackState === 'SPEAKING') return 'Speaking response';
    if (projectBusy) return 'Inspecting project / analyzing code';
    if (agentState === 'executing') return 'Processing user request';
    if (agentState === 'thinking') return 'Generating response';
    if (agentState === 'listening' || voiceEnabled) return 'Voice processing';
    if (agentState === 'vision' || cameraState === 'CONNECTED') return 'Vision tracking active';
    if (agentState === 'error') return 'Attention required';
    if (agentState === 'success') return 'Action verified & complete';
    return 'Standby — Ready for command';
  })();

  const isBusy =
    speechPlaybackState === 'SPEAKING' ||
    projectBusy ||
    agentState === 'executing' ||
    agentState === 'thinking' ||
    agentState === 'listening' ||
    voiceEnabled;

  return (
    <>
      <div className="nexus-panel-header">
        <span className="nexus-panel-title">CLIRO ACTIVITY</span>
        <button type="button" className="panel-text-link" onClick={onViewHistory}>
          History <span aria-hidden="true">→</span>
        </button>
      </div>

      <div className={`cliro-live-state-pill ${isBusy ? 'active' : ''}`}>
        <span className="live-state-pulse" aria-hidden="true" />
        <span>{currentActivity}</span>
      </div>

      {stopControl}

      <div className="activity-feed-list">
        {recentEvents.length === 0 ? (
          <p className="activity-empty">No recent pipeline events. Issue a command to stream live stages.</p>
        ) : (
          [...recentEvents].reverse().map((event, index) => (
            <div className="runtime-activity-row" key={`${event.stage}-${event.at}-${index}`}>
              <span className={`activity-mark ${event.status.toLowerCase()}`} aria-label={event.status}>
                {activityMarkFor(event.status)}
              </span>
              <div className="activity-row-copy">
                <strong>{event.stage.replaceAll('_', ' ')}</strong>
                <p>{event.message}</p>
              </div>
            </div>
          ))
        )}
      </div>
    </>
  );
}
