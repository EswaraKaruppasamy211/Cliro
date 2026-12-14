import { useEffect, useState } from 'react';
import CommandIcon from './CommandIcon';
import type { ActivityEvent } from './activity';

interface Props {
  backendOnline: boolean | null;
  ollamaOnline: boolean;
  ollamaKnown: boolean;
  modelStatus: string;
  displayName: string;
  navigationExpanded: boolean;
  notificationCount: number;
  recentEvents: ActivityEvent[];
  hasPendingApproval: boolean;
  voiceOutputEnabled: boolean;
  isSpeaking: boolean;
  onToggleVoiceOutput: () => void;
  onStopSpeech: () => void;
  onToggleNavigation: () => void;
  onOpenActivity: () => void;
  onOpenSettings: () => void;
}

export default function CommandTopNavigation({
  backendOnline,
  ollamaOnline,
  ollamaKnown,
  modelStatus,
  displayName,
  navigationExpanded,
  notificationCount,
  recentEvents,
  hasPendingApproval,
  voiceOutputEnabled,
  isSpeaking,
  onToggleVoiceOutput,
  onStopSpeech,
  onToggleNavigation,
  onOpenActivity,
  onOpenSettings
}: Props) {
  const [now, setNow] = useState(() => new Date());
  const [notificationsOpen, setNotificationsOpen] = useState(false);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 15_000);
    return () => window.clearInterval(timer);
  }, []);

  const ollamaLabel = !ollamaKnown
    ? 'Ollama Checking'
    : ollamaOnline
      ? 'Ollama Online'
      : 'Ollama Offline';

  const ollamaTone = !ollamaKnown ? 'checking' : ollamaOnline ? 'online' : 'offline';
  const backendTone = backendOnline === null ? 'checking' : backendOnline ? 'online' : 'offline';

  return (
    <header className="command-top-navigation">
      <div className="command-brand">
        <button
          type="button"
          className="navigation-toggle"
          aria-label={navigationExpanded ? 'Collapse navigation' : 'Open navigation'}
          aria-expanded={navigationExpanded}
          onClick={onToggleNavigation}
        >
          <CommandIcon name="menu" />
        </button>
        <div className="command-brand-mark" aria-hidden="true">
          <span>C</span>
        </div>
        <div className="command-brand-copy">
          <strong>
            CLIRO <span>2060</span>
          </strong>
          <small>Your Personal AI Operating System</small>
        </div>
      </div>

      <div className="command-top-title" aria-label="AI Command Center">
        <span className="hud-chevron hud-chevron-left" aria-hidden="true">///</span>
        <div className="command-title-plate">
          <h1>AI COMMAND CENTER</h1>
        </div>
        <span className="hud-chevron hud-chevron-right" aria-hidden="true">\\\</span>
      </div>

      <div className="command-top-actions">
        <div className="command-clock" aria-label={`Local date and time ${now.toLocaleString()}`}>
          <span>{now.toLocaleDateString([], { weekday: 'short', month: 'short', day: '2-digit', year: 'numeric' })}</span>
          <strong>
            {now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
            <i className="clock-pulse" aria-hidden="true" />
          </strong>
        </div>

        <div className={`ollama-status-pill ${ollamaTone}`} title={`Active model: ${modelStatus}`}>
          <i aria-hidden="true" />
          <span>{ollamaLabel}</span>
        </div>

        <button
          type="button"
          className={`voice-output-pill ${isSpeaking ? 'speaking' : voiceOutputEnabled ? 'enabled' : 'muted'}`}
          aria-pressed={voiceOutputEnabled}
          title={
            isSpeaking
              ? 'CLIRO is speaking — click to stop'
              : voiceOutputEnabled
                ? 'Voice replies enabled — click to mute'
                : 'Voice replies muted — click to enable'
          }
          onClick={isSpeaking ? onStopSpeech : onToggleVoiceOutput}
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
            {voiceOutputEnabled || isSpeaking ? (
              <>
                <path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
                <path d="M19.07 4.93a10 10 0 0 1 0 14.14" />
              </>
            ) : (
              <line x1="23" y1="9" x2="17" y2="15" />
            )}
          </svg>
          <span>{isSpeaking ? 'Speaking' : voiceOutputEnabled ? 'Voice On' : 'Muted'}</span>
        </button>

        <div
          className={`backend-wifi-pill ${backendTone}`}
          title={backendOnline === null ? 'Checking backend connection' : backendOnline ? 'Backend connected' : 'Backend offline'}
          aria-label={backendOnline === null ? 'Backend checking' : backendOnline ? 'Backend online' : 'Backend offline'}
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M5 12.55a11 11 0 0 1 14.08 0" />
            <path d="M1.42 9a16 16 0 0 1 21.16 0" />
            <path d="M8.53 16.11a6 6 0 0 1 6.95 0" />
            <line x1="12" y1="20" x2="12.01" y2="20" />
          </svg>
        </div>

        <div className="notification-wrapper">
          <button
            type="button"
            className="top-icon-button notification-button"
            aria-label="Notifications and recent activity"
            aria-expanded={notificationsOpen}
            title="Notifications"
            onClick={() => setNotificationsOpen(open => !open)}
          >
            <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9" />
              <path d="M13.73 21a2 2 0 0 1-3.46 0" />
            </svg>
            {notificationCount > 0 && <span className="notification-badge">{notificationCount > 9 ? '9+' : notificationCount}</span>}
          </button>

          {notificationsOpen && (
            <div className="notification-popover" role="region" aria-label="Recent notifications">
              <div className="notification-popover-head">
                <strong>SYSTEM EVENTS</strong>
                <button
                  type="button"
                  onClick={() => {
                    setNotificationsOpen(false);
                    onOpenActivity();
                  }}
                >
                  Open History
                </button>
              </div>
              {hasPendingApproval && (
                <div className="notification-item alert">Action approval waiting in workspace</div>
              )}
              {recentEvents.length === 0 && !hasPendingApproval ? (
                <p className="notification-empty">No recent events in this session.</p>
              ) : (
                recentEvents.slice(-5).reverse().map((event, idx) => (
                  <div className="notification-item" key={`${event.stage}-${idx}`}>
                    <span>{event.stage.replaceAll('_', ' ')}</span>
                    <small>{event.message}</small>
                  </div>
                ))
              )}
            </div>
          )}
        </div>

        <button type="button" className="top-icon-button" aria-label="Open settings" title="Settings" onClick={onOpenSettings}>
          <CommandIcon name="settings" size={17} />
        </button>

        <button
          type="button"
          className="top-profile-button"
          aria-label={`Profile settings for ${displayName}`}
          title={`Profile: ${displayName}`}
          onClick={onOpenSettings}
        >
          <span className="profile-avatar-ring" aria-hidden="true">
            {displayName.trim().slice(0, 1).toUpperCase() || 'U'}
          </span>
          <span>{displayName}</span>
        </button>
      </div>
    </header>
  );
}
