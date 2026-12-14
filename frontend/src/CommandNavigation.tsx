import { useState } from 'react';
import CommandIcon from './CommandIcon';
import type { CommandIconName } from './CommandIcon';
import WorldActivityPanel from './WorldActivityPanel';
import type { ActivityEvent } from './activity';
import type { ActiveView } from './types';

interface Props {
  activeView: ActiveView;
  backendOnline: boolean | null;
  ollamaConnected: boolean;
  chromeConnected: boolean;
  activityEvents: ActivityEvent[];
  collapsed: boolean;
  mobileOpen: boolean;
  onNavigate: (view: ActiveView) => void;
  onFocusControl: (control: 'vision' | 'voice') => void;
  onNewSession: () => void;
  onCloseMobile: () => void;
}

type NavEntry = {
  id: string;
  label: string;
  detail: string;
  icon: CommandIconName;
  view?: ActiveView;
  focus?: 'vision' | 'voice';
  unavailable?: boolean;
};

const entries: NavEntry[] = [
  { id: 'command-center', label: 'Command Center', detail: 'AI Bridge', icon: 'orbit', view: 'command-center' },
  { id: 'chat', label: 'AI Chat', detail: 'Conversation', icon: 'chat', view: 'agent' },
  { id: 'vision', label: 'Vision Suite', detail: 'Camera & gestures', icon: 'eye', view: 'agent', focus: 'vision' },
  { id: 'voice', label: 'Voice Assistant', detail: 'Speech controls', icon: 'mic', view: 'agent', focus: 'voice' },
  { id: 'agents', label: 'AI Agents', detail: 'Capabilities', icon: 'agent', view: 'agent' },
  { id: 'projects', label: 'Projects', detail: 'Build & manage', icon: 'folder', view: 'projects' },
  { id: 'code-analysis', label: 'Code Lab', detail: 'Static analysis', icon: 'code', view: 'code-analysis' },
  { id: 'system', label: 'System Monitor', detail: 'Live telemetry', icon: 'activity', view: 'system' },
  { id: 'personal-manager', label: 'Personal Manager', detail: 'Tasks & planning', icon: 'agent', view: 'personal-manager' },
  { id: 'smart-pc', label: 'Smart PC', detail: 'Desktop assistant', icon: 'activity', view: 'smart-pc' },
  { id: 'history', label: 'History', detail: 'Past sessions', icon: 'history', view: 'history' },
  { id: 'knowledge', label: 'Knowledge Hub', detail: 'Memory & guides', icon: 'book', view: 'knowledge' },
  { id: 'settings', label: 'Settings', detail: 'Preferences', icon: 'settings', view: 'settings' }
];

export default function CommandNavigation({
  activeView,
  backendOnline,
  ollamaConnected,
  chromeConnected,
  activityEvents,
  collapsed,
  mobileOpen,
  onNavigate,
  onFocusControl,
  onNewSession,
  onCloseMobile
}: Props) {
  const [agentSection, setAgentSection] = useState('agents');
  const routeItem: Record<ActiveView, string> = {
    'command-center': 'command-center',
    agent: 'agents',
    system: 'system',
    history: 'history',
    projects: 'projects',
    'code-analysis': 'code-analysis',
    knowledge: 'knowledge',
    'personal-manager': 'personal-manager',
    'smart-pc': 'smart-pc',
    settings: 'settings'
  };
  const selectedItem = activeView === 'agent' ? agentSection : routeItem[activeView];

  const navigate = (entry: NavEntry) => {
    if (entry.unavailable) return;
    if (entry.view === 'agent') setAgentSection(entry.id);
    if (entry.view) onNavigate(entry.view);
    if (entry.focus) onFocusControl(entry.focus);
    onCloseMobile();
  };

  return (
    <aside
      className={`glass-panel left-sidebar ${collapsed ? 'collapsed' : ''} ${mobileOpen ? 'mobile-open' : ''}`}
      aria-label="Primary navigation"
    >
      <nav className="nav-menu" aria-label="Workspace">
        {entries.map(entry => (
          <button
            type="button"
            key={entry.id}
            className={`nav-item ${selectedItem === entry.id ? 'active' : ''} ${entry.unavailable ? 'nav-item-unavailable' : ''}`}
            aria-current={selectedItem === entry.id ? 'page' : undefined}
            aria-disabled={entry.unavailable || undefined}
            title={entry.unavailable ? `${entry.label} is not configured in this build` : `${entry.label} — ${entry.detail}`}
            onClick={() => navigate(entry)}
            disabled={entry.unavailable}
          >
            <span className="nav-icon"><CommandIcon name={entry.icon} size={17} /></span>
            <span className="nav-item-copy">
              <strong>{entry.label}</strong>
            </span>
            {entry.unavailable && <span className="nav-unavailable-mark">OFF</span>}
          </button>
        ))}
      </nav>

      <button type="button" className="btn-new-chat" title="Start a new chat session" onClick={() => { onNewSession(); onCloseMobile(); }}>
        <CommandIcon name="new" size={16} />
        <span className="nav-item-copy"><strong>New Chat</strong></span>
      </button>

      <div className="sidebar-world-dock">
        <WorldActivityPanel
          backendOnline={backendOnline}
          ollamaConnected={ollamaConnected}
          chromeConnected={chromeConnected}
          activityEvents={activityEvents}
          collapsed={collapsed}
        />
      </div>
    </aside>
  );
}

