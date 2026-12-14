import { useState } from 'react';
import type { ActiveView } from './types';

interface KnowledgeProject {
  id: string;
  name: string;
  path: string;
  language?: string;
}

interface KnowledgeMessage {
  role: 'user' | 'cliro';
  content: string;
  createdAt: string;
}

interface Props {
  messages: KnowledgeMessage[];
  projects: KnowledgeProject[];
  selectedProjectName?: string;
  backendOnline: boolean | null;
  ollamaConnected: boolean;
  activeModel: string;
  onRunPrompt: (prompt: string) => void;
  onNavigate: (view: ActiveView) => void;
}

const CAPABILITY_GUIDES = [
  {
    category: 'System Telemetry',
    title: 'Live Hardware & Battery Check',
    description: 'Reads real CPU load, RAM usage, disk space, OS version, and battery status directly from Python.',
    prompt: 'Show my system status and battery level'
  },
  {
    category: 'Python Diagnostics',
    title: 'Running Processes & Uptime',
    description: 'Inspects top active processes by memory and system uptime using Python psutil.',
    prompt: 'Show running processes'
  },
  {
    category: 'Python Network',
    title: 'Network Interfaces & IP',
    description: 'Reads local network adapters, IPv4 addresses, link speed, and session I/O via Python.',
    prompt: 'Show network status'
  },
  {
    category: 'App Launcher',
    title: 'Open Allowlisted Desktop Apps',
    description: 'Safely launches VS Code, Chrome, Edge, Calculator, Notepad, File Explorer, Task Manager, or Settings.',
    prompt: 'Open Settings'
  },
  {
    category: 'Project Engineering',
    title: 'Analyze Local Code & Projects',
    description: 'Inspects project structure, dependencies, Git status, and runs bounded static Python checks.',
    prompt: 'Check my code'
  },
  {
    category: 'Voice & Vision',
    title: 'Hands-Free Voice & Gesture Control',
    description: 'Speak commands naturally ("Hey Cliro..."), or enable camera hand tracking for tab & approval gestures.',
    prompt: 'What can you do with voice and vision?'
  }
];

export default function KnowledgeHub({
  messages,
  projects,
  selectedProjectName,
  backendOnline,
  ollamaConnected,
  activeModel,
  onRunPrompt,
  onNavigate
}: Props) {
  const [searchQuery, setSearchQuery] = useState('');

  const normalizedQuery = searchQuery.trim().toLowerCase();
  const matchingMessages = normalizedQuery
    ? messages.filter(m => m.content.toLowerCase().includes(normalizedQuery))
    : messages.slice(-6).reverse();

  return (
    <div className="knowledge-hub">
      <div className="knowledge-summary-grid">
        <article className="workspace-info-card">
          <span>SESSION MEMORY</span>
          <strong>{messages.length} / 40 messages</strong>
          <small>Up to 20 recent turns sent on follow-up questions</small>
        </article>
        <article className="workspace-info-card">
          <span>LOCAL PROJECTS</span>
          <strong>{projects.length} registered</strong>
          <small>{selectedProjectName ? `Active: ${selectedProjectName}` : 'No active project selected'}</small>
        </article>
        <article className="workspace-info-card">
          <span>AI ENGINE</span>
          <strong>{ollamaConnected ? activeModel || 'Ollama Ready' : backendOnline ? 'Backend Online' : 'Offline'}</strong>
          <small>{ollamaConnected ? 'Local inference active' : 'Connect Ollama or configure OpenAI'}</small>
        </article>
      </div>

      <section className="knowledge-section" aria-label="Search session knowledge">
        <div className="knowledge-section-head">
          <div>
            <span className="eyebrow">SESSION KNOWLEDGE</span>
            <h3>Search conversation memory</h3>
          </div>
          <button type="button" className="workspace-action" onClick={() => onNavigate('history')}>
            FULL HISTORY
          </button>
        </div>

        <input
          type="search"
          className="knowledge-search-input"
          placeholder="Search past questions and answers in this session..."
          aria-label="Search session conversation memory"
          value={searchQuery}
          onChange={event => setSearchQuery(event.target.value)}
        />

        {matchingMessages.length === 0 ? (
          <p className="workspace-empty">
            {normalizedQuery
              ? `No session messages match "${searchQuery}".`
              : 'No conversation turns stored yet. Ask CLIRO a question to build session context.'}
          </p>
        ) : (
          <div className="knowledge-results-list">
            {matchingMessages.slice(0, 8).map((msg, index) => (
              <article key={`${msg.createdAt}-${index}`} className={`knowledge-memory-item ${msg.role}`}>
                <header>
                  <strong>{msg.role === 'user' ? 'YOU' : 'CLIRO 2060'}</strong>
                  <time dateTime={msg.createdAt}>{new Date(msg.createdAt).toLocaleString()}</time>
                </header>
                <p>{msg.content.slice(0, 260)}{msg.content.length > 260 ? '…' : ''}</p>
              </article>
            ))}
          </div>
        )}
      </section>

      <section className="knowledge-section" aria-label="Registered local projects">
        <div className="knowledge-section-head">
          <div>
            <span className="eyebrow">WORKSPACE INDEX</span>
            <h3>Local project knowledge</h3>
          </div>
          <button type="button" className="workspace-action" onClick={() => onNavigate('projects')}>
            MANAGE PROJECTS
          </button>
        </div>

        {projects.length === 0 ? (
          <p className="workspace-empty">No projects registered yet. Open or create a project in the Projects workspace.</p>
        ) : (
          <div className="knowledge-projects-grid">
            {projects.map(project => (
              <div className="knowledge-project-card" key={project.id}>
                <strong>{project.name}</strong>
                <span>{project.path}</span>
                <small>{project.language || 'Auto-detected stack'}</small>
                <div className="knowledge-project-actions">
                  <button type="button" className="action-pill" onClick={() => onNavigate('code-analysis')}>
                    Open in Code Lab
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="knowledge-section" aria-label="CLIRO capability directory">
        <div className="knowledge-section-head">
          <div>
            <span className="eyebrow">COMMAND DIRECTORY</span>
            <h3>Supported CLIRO 2060 skills</h3>
          </div>
        </div>
        <div className="knowledge-guides-grid">
          {CAPABILITY_GUIDES.map(guide => (
            <article className="knowledge-guide-card" key={guide.title}>
              <span>{guide.category}</span>
              <h4>{guide.title}</h4>
              <p>{guide.description}</p>
              <button type="button" className="action-pill" onClick={() => onRunPrompt(guide.prompt)}>
                Try: &ldquo;{guide.prompt}&rdquo;
              </button>
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}

