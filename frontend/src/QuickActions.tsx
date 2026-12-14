import CommandIcon from './CommandIcon';

interface Props {
  imageGenerationConfigured: boolean;
  onNewChat: () => void;
  onCodeAndBuild: () => void;
  onAnalyze: () => void;
  onCreate: () => void;
  onAutomate: () => void;
  onProjects: () => void;
  onViewAll: () => void;
}

export default function QuickActions({
  imageGenerationConfigured,
  onNewChat,
  onCodeAndBuild,
  onAnalyze,
  onCreate,
  onAutomate,
  onProjects,
  onViewAll
}: Props) {
  return (
    <section className="nexus-panel quick-actions-panel" aria-labelledby="quick-actions-heading">
      <div className="nexus-panel-header">
        <span className="nexus-panel-title" id="quick-actions-heading">QUICK ACTIONS</span>
        <button type="button" className="panel-text-link" onClick={onViewAll}>
          View All <span aria-hidden="true">→</span>
        </button>
      </div>

      <div className="quick-tiles-grid">
        <button type="button" className="quick-tile" onClick={onNewChat}>
          <span className="quick-tile-icon"><CommandIcon name="new" size={18} /></span>
          <span className="quick-tile-label">New Chat</span>
        </button>
        <button type="button" className="quick-tile" onClick={onCodeAndBuild}>
          <span className="quick-tile-icon"><CommandIcon name="code" size={18} /></span>
          <span className="quick-tile-label">Code &amp; Build</span>
        </button>
        <button type="button" className="quick-tile" onClick={onAnalyze}>
          <span className="quick-tile-icon"><CommandIcon name="eye" size={18} /></span>
          <span className="quick-tile-label">Analyze</span>
        </button>
        <button
          type="button"
          className="quick-tile"
          title={imageGenerationConfigured ? 'Draft an image generation request in chat' : 'Draft a creative request in chat'}
          onClick={onCreate}
        >
          <span className="quick-tile-icon"><CommandIcon name="agent" size={18} /></span>
          <span className="quick-tile-label">Create</span>
        </button>
        <button type="button" className="quick-tile" onClick={onAutomate}>
          <span className="quick-tile-icon"><CommandIcon name="orbit" size={18} /></span>
          <span className="quick-tile-label">Automate</span>
        </button>
        <button type="button" className="quick-tile" onClick={onProjects}>
          <span className="quick-tile-icon"><CommandIcon name="folder" size={18} /></span>
          <span className="quick-tile-label">Projects</span>
        </button>
      </div>
    </section>
  );
}

