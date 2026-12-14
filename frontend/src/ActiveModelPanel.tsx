interface Props {
  isConnected: boolean;
  connectionKnown: boolean;
  backendOnline: boolean | null;
  selectedProvider: 'OLLAMA' | 'OPENAI';
  activeProvider: string;
  selectedModel: string;
  configuredModel: string;
  availableModels: string[];
  isProcessing: boolean;
  onSelectModel: (model: string) => void;
}

export default function ActiveModelPanel({
  isConnected,
  connectionKnown,
  backendOnline,
  selectedProvider,
  activeProvider,
  selectedModel,
  configuredModel,
  availableModels,
  isProcessing,
  onSelectModel
}: Props) {
  const modelName = selectedModel || configuredModel || (connectionKnown ? 'No model detected' : 'Checking...');
  const modelReady = selectedProvider === 'OPENAI' ? backendOnline === true : isConnected && Boolean(selectedModel || configuredModel);
  const statusText = !connectionKnown
    ? 'Checking'
    : isProcessing
      ? 'Generating'
      : modelReady
        ? 'Ready'
        : 'Offline';

  return (
    <section className={`nexus-panel active-model-panel ${isProcessing ? 'is-processing' : ''}`} aria-label="Active AI Model">
      <div className="nexus-panel-header">
        <span className="nexus-panel-title">ACTIVE AI MODEL</span>
        <span className={`model-status-pill ${!connectionKnown ? 'checking' : isConnected ? 'online' : 'offline'}`}>
          <i />
          {!connectionKnown ? 'Checking' : isConnected ? 'Online' : 'Offline'}
        </span>
      </div>

      <div className="active-model-body">
        <div className="active-model-details">
          <div className="active-model-identity">
            <div className="active-model-badge" aria-hidden="true">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
                <path d="M12 3a4 4 0 0 0-4 4v2a4 4 0 0 0 8 0V7a4 4 0 0 0-4-4z" />
                <path d="M6 11a6 6 0 0 0 12 0" />
                <path d="M12 17v4m-4 0h8" />
              </svg>
            </div>
            <div className="active-model-name-block">
              <strong>{selectedProvider === 'OPENAI' ? 'OpenAI' : 'Ollama'}</strong>
              {availableModels.length > 1 && selectedProvider === 'OLLAMA' ? (
                <select
                  className="active-model-select"
                  aria-label="Select Ollama model"
                  value={selectedModel || configuredModel}
                  onChange={event => onSelectModel(event.target.value)}
                >
                  {availableModels.map(model => (
                    <option key={model} value={model}>{model}</option>
                  ))}
                </select>
              ) : (
                <span title={modelName}>{modelName}</span>
              )}
            </div>
          </div>

          <dl className="active-model-meta">
            <div>
              <dt>Backend</dt>
              <dd className={backendOnline ? 'ok' : backendOnline === false ? 'err' : ''}>
                {backendOnline === null ? 'Checking' : backendOnline ? '✓ Connected' : '✕ Offline'}
              </dd>
            </div>
            <div>
              <dt>Model Status</dt>
              <dd className={modelReady ? 'ok' : ''}>
                {isProcessing ? '◌ Generating' : modelReady ? `✓ ${statusText}` : statusText}
              </dd>
            </div>
            {activeProvider && activeProvider !== '—' && (
              <div>
                <dt>Last Route</dt>
                <dd>{activeProvider}</dd>
              </div>
            )}
          </dl>
        </div>

        <div className="active-model-brain" aria-hidden="true">
          <svg viewBox="0 0 80 80" className="neural-brain-svg">
            <defs>
              <radialGradient id="brain-glow" cx="50%" cy="50%" r="50%">
                <stop offset="0%" stopColor="#35f2ff" stopOpacity="0.45" />
                <stop offset="100%" stopColor="#051329" stopOpacity="0" />
              </radialGradient>
            </defs>
            <circle cx="40" cy="40" r="34" fill="url(#brain-glow)" />
            <ellipse cx="40" cy="64" rx="22" ry="6" fill="none" stroke="rgba(0, 229, 255, 0.55)" strokeWidth="1.2" />
            <path
              className="brain-outline"
              d="M40 16c-9 0-16 6-16 14 0 3 1 5 2 7-3 2-5 5-5 9 0 6 5 11 12 11h14c7 0 12-5 12-11 0-4-2-7-5-9 1-2 2-4 2-7 0-8-7-14-16-14z"
            />
            <path className="brain-synapse" d="M40 18v38M29 28c4 3 8 3 11 0m0 12c-4 3-8 2-12-1m23-11c-4 3-8 3-11 0m0 12c4 3 8 2 12-1" />
            <circle className="brain-node" cx="40" cy="27" r="2.2" />
            <circle className="brain-node" cx="31" cy="36" r="2" />
            <circle className="brain-node" cx="49" cy="36" r="2" />
            <circle className="brain-node" cx="40" cy="46" r="2.2" />
          </svg>
        </div>
      </div>
    </section>
  );
}

