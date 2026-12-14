import { useState } from 'react';
import CommandIcon from './CommandIcon';
import type { CommandIconName } from './CommandIcon';
import type { ActiveView } from './types';

interface Props {
  activeView: ActiveView;
  backendOnline: boolean | null;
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
  { id: 'command-center', label: 'Command Center', detail: 'Mission overview', icon: 'orbit', view: 'command-center' },
  { id: 'chat', label: 'AI Chat', detail: 'Local conversation', icon: 'chat', view: 'agent' },
  { id: 'vision', label: 'Vision Suite', detail: 'Camera & gestures', icon: 'eye', view: 'agent', focus: 'vision' },
  { id: 'voice', label: 'Voice Assistant', detail: 'Speech controls', icon: 'mic', view: 'agent', focus: 'voice' },
  { id: 'agents', label: 'AI Agents', detail: 'Supported actions', icon: 'agent', view: 'agent' },
  { id: 'projects', label: 'Projects', detail: 'Build & manage', icon: 'folder', view: 'projects' },
  { id: 'code-analysis', label: 'Code Analysis', detail: 'Static analysis', icon: 'code', view: 'code-analysis' },
  { id: 'system', label: 'System Monitor', detail: 'Live telemetry', icon: 'activity', view: 'system' },
  { id: 'personal-manager', label: 'Personal Manager', detail: 'Tasks & planning', icon: 'agent', view: 'personal-manager' },
  { id: 'smart-pc', label: 'Smart PC', detail: 'Desktop assistant', icon: 'activity', view: 'smart-pc' },
  { id: 'history', label: 'History', detail: 'Past conversations', icon: 'history', view: 'history' },
  { id: 'knowledge', label: 'Knowledge Hub', detail: 'Not configured', icon: 'book', unavailable: true },
  { id: 'settings', label: 'Settings', detail: 'Personalize CLIRO', icon: 'settings', view: 'settings' }
];

export default function CommandSidebar({
  activeView,
  backendOnline,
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
      <div className="sidebar-section-heading">
        <span>CLIRO SYSTEMS</span>
        <small>LOCAL · PRIVATE · READY</small>
      </div>
      <button type="button" className="btn-new-chat" title="Start a new chat" onClick={onNewSession}>
        <CommandIcon name="new" />
        <span className="nav-item-copy"><strong>New session</strong><small>Clear the current conversation</small></span>
      </button>
      <nav className="nav-menu" aria-label="Workspace">
        <p className="nav-caption">WORKSPACE</p>
        {entries.map(entry => (
          <button
            type="button"
            key={entry.id}
            className={`nav-item ${selectedItem === entry.id ? 'active' : ''} ${entry.unavailable ? 'nav-item-unavailable' : ''}`}
            aria-current={selectedItem === entry.id ? 'page' : undefined}
            aria-disabled={entry.unavailable || undefined}
            title={entry.unavailable ? `${entry.label} is not configured in this build` : entry.label}
            onClick={() => navigate(entry)}
            disabled={entry.unavailable}
          >
            <span className="nav-icon"><CommandIcon name={entry.icon} /></span>
            <span className="nav-item-copy"><strong>{entry.label}</strong><small>{entry.detail}</small></span>
            {entry.unavailable && <span className="nav-unavailable-mark">SOON</span>}
          </button>
        ))}
      </nav>
      <div className="sidebar-bottom">
        <div className="voice-agent-status">
          <div className={`voice-icon ${backendOnline ? 'connected' : ''}`}>
            <div className="voice-icon-inner"><span></span><span></span><span></span><span></span><span></span></div>
          </div>
          <div>
            <h4>{backendOnline === null ? 'Connecting' : backendOnline ? 'Backend online' : 'Backend offline'}</h4>
            <p>{backendOnline ? 'Local intelligence active' : 'No live connection'}</p>
          </div>
          <span className={`status-dot ${backendOnline ? 'online' : backendOnline === null ? 'checking' : 'offline'}`} />
        </div>
        <div className="tagline">LOCAL INTELLIGENCE<br />PRIVATE BY DESIGN</div>
      </div>
    </aside>
  );
}
