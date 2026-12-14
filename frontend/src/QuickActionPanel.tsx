import CommandIcon from './CommandIcon';

interface Props {
  imageGenerationConfigured: boolean;
  onWriteCode: () => void;
  onExplain: () => void;
  onResearch: () => void;
  onAnalyzeData: () => void;
  onGenerateImage: () => void;
  onAutomate: () => void;
  onOpenProjects: () => void;
  onSystemStatus: () => void;
}

export default function QuickActionPanel({
  imageGenerationConfigured,
  onWriteCode,
  onExplain,
  onResearch,
  onAnalyzeData,
  onGenerateImage,
  onAutomate,
  onOpenProjects,
  onSystemStatus
}: Props) {
  return (
    <section className="quick-action-panel" aria-labelledby="quick-action-title">
      <div className="quick-action-heading">
        <div>
          <span className="eyebrow">MISSION CONTROLS</span>
          <h3 id="quick-action-title">Quick actions</h3>
        </div>
        <span className="quick-action-live">COMMAND LINKS</span>
      </div>
      <div className="quick-action-grid">
        <button type="button" onClick={onWriteCode}><CommandIcon name="code" /><span>Write Code<small>Draft a request</small></span></button>
        <button type="button" onClick={onExplain}><CommandIcon name="chat" /><span>Explain Concept<small>Ask CLIRO</small></span></button>
        <button type="button" onClick={onResearch}><CommandIcon name="history" /><span>Research<small>Ask CLIRO</small></span></button>
        <button type="button" onClick={onAnalyzeData}><CommandIcon name="eye" /><span>Analyze Data<small>Use your data</small></span></button>
        <button
          type="button"
          disabled={!imageGenerationConfigured}
          title={imageGenerationConfigured ? 'Prepare an image generation request in chat.' : 'Image generation is not configured.'}
          onClick={onGenerateImage}
        >
          <CommandIcon name="agent" /><span>Create Image<small>{imageGenerationConfigured ? 'Draft a prompt' : 'Not configured'}</small></span>
        </button>
        <button type="button" onClick={onAutomate}><CommandIcon name="orbit" /><span>Automate Tasks<small>Draft a task</small></span></button>
        <button type="button" onClick={onOpenProjects}><CommandIcon name="folder" /><span>Open Projects<small>Project workspace</small></span></button>
        <button type="button" onClick={onSystemStatus}><CommandIcon name="activity" /><span>System Status<small>Live telemetry</small></span></button>
      </div>
      <p className="quick-action-note">Prompt actions open in chat; protected operations still require approval.</p>
    </section>
  );
}
