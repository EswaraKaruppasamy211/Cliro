import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import type { ReactNode, RefObject } from 'react';
import type { ActiveView } from './types';

const MarkdownMessage = lazy(() => import('./MarkdownMessage'));

export interface ChatAttachment {
  name: string;
  size: number;
  content: string;
}

export interface ChatMessageItem {
  role: 'user' | 'cliro';
  content: string;
  createdAt: string;
  speechId?: string;
  isAction?: boolean;
  actionState?: 'executing' | 'success' | 'failed';
  actionLabel?: string;
  preserveFormatting?: boolean;
  kind?: 'ai' | 'response' | 'system' | 'filesystem' | 'analysis' | 'error' | 'application' | 'verified' | 'verification-error';
  analysis?: unknown;
  factSource?: { title: string; url: string; provider: string };
  imageDataUrl?: string;
  verifiedAt?: string;
  cached?: boolean;
  trustProjectId?: string;
  trustRequestId?: string;
  workspaceTrustStatus?: 'TRUSTED' | 'RESTRICTED' | 'UNAVAILABLE' | 'WRONG_WORKSPACE' | 'OUTSIDE_CLIRO_ROOT' | 'CANCELLED' | 'PENDING_USER_CONFIRMATION';
}

interface Props {
  activeView: ActiveView;
  displayName: string;
  messages: ChatMessageItem[];
  input: string;
  agentState: string;
  voiceEnabled: boolean;
  isSpeaking: boolean;
  speechAvailable: boolean;
  selectedProvider: 'OLLAMA' | 'OPENAI';
  selectedProjectName?: string;
  attachment: ChatAttachment | null;
  hasPendingApproval: boolean;
  shouldAutoScroll: boolean;
  chatStorageWarning: string;
  copiedResponseId: string;
  messageFeedback: Record<string, 'like' | 'dislike'>;
  responseActionNotice: { id: string; text: string } | null;
  chatContainerRef: RefObject<HTMLDivElement | null>;
  chatInputRef: RefObject<HTMLInputElement | null>;
  whatsappButton: ReactNode;
  renderCodeAnalysis: (analysis: unknown) => ReactNode;
  renderTrustControls: (msg: ChatMessageItem) => ReactNode;
  responseLabelFor: (kind: ChatMessageItem['kind']) => string;
  onSetActiveView: (view: ActiveView) => void;
  onInputChange: (value: string) => void;
  onAttachFile: (file: File) => void;
  onClearAttachment: () => void;
  onSend: (customMessage?: string) => void;
  onNewChat: () => void;
  onClearChat: () => void;
  onToggleVoice: () => void;
  onSpeakMessage: (content: string) => void;
  onStopSpeech: () => void;
  onFocusVision: () => void;
  onScroll: () => void;
  onScrollToBottom: () => void;
  onFeedback: (createdAt: string, value: 'like' | 'dislike') => void;
  onCopy: (id: string, content: string) => void;
  onRegenerate: (messageIndex: number) => void;
  onShare: (id: string, content: string) => void;
  onFullscreenError: (message: string) => void;
}

export default function ChatConsole({
  activeView,
  displayName,
  messages,
  input,
  agentState,
  voiceEnabled,
  isSpeaking,
  speechAvailable,
  selectedProvider,
  selectedProjectName,
  attachment,
  hasPendingApproval,
  shouldAutoScroll,
  chatStorageWarning,
  copiedResponseId,
  messageFeedback,
  responseActionNotice,
  chatContainerRef,
  chatInputRef,
  whatsappButton,
  renderCodeAnalysis,
  renderTrustControls,
  responseLabelFor,
  onSetActiveView,
  onInputChange,
  onAttachFile,
  onClearAttachment,
  onSend,
  onNewChat,
  onClearChat,
  onToggleVoice,
  onSpeakMessage,
  onStopSpeech,
  onFocusVision,
  onScroll,
  onScrollToBottom,
  onFeedback,
  onCopy,
  onRegenerate,
  onShare,
  onFullscreenError
}: Props) {
  const [contextOpen, setContextOpen] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const container = chatContainerRef.current;
    if (!container) return;

    const scrollToLatest = () => {
      if (shouldAutoScroll) container.scrollTop = container.scrollHeight;
    };
    const frameId = window.requestAnimationFrame(scrollToLatest);
    const resizeObserver = new ResizeObserver(scrollToLatest);
    Array.from(container.children).forEach(child => resizeObserver.observe(child));

    return () => {
      window.cancelAnimationFrame(frameId);
      resizeObserver.disconnect();
    };
  }, [chatContainerRef, messages, shouldAutoScroll]);

  const toggleFullscreen = () => {
    const req = document.fullscreenElement
      ? document.exitFullscreen()
      : document.documentElement.requestFullscreen();
    void req.catch(error => {
      onFullscreenError(`Fullscreen unavailable: ${error instanceof Error ? error.message : String(error)}`);
    });
  };

  const scrollChatBy = (deltaY: number) => {
    const chatContainer = chatContainerRef.current;
    if (!chatContainer) return;
    chatContainer.scrollTo({ top: chatContainer.scrollTop + deltaY, behavior: 'smooth' });
  };

  const scrollToTop = () => {
    chatContainerRef.current?.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const canRegenerate = (index: number): boolean => {
    if (agentState === 'executing' || hasPendingApproval) return false;
    for (let i = index - 1; i >= 0; i -= 1) {
      if (messages[i].role === 'user' && messages[i].content.trim()) return true;
    }
    return false;
  };

  return (
    <section className="chat-console-frame" aria-label="CLIRO AI Chat Console">
      <nav className="dashboard-chat-toolbar" aria-label="Chat tools">
        <div className="dashboard-chat-tabs">
          <button
            type="button"
            className={activeView === 'command-center' ? 'active' : ''}
            aria-current={activeView === 'command-center' ? 'page' : undefined}
            onClick={() => onSetActiveView('command-center')}
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
              <path d="M21 11.5a8.4 8.4 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.4 8.4 0 0 1-3.8-.9L3 21l1.9-5.7a8.4 8.4 0 0 1-.9-3.8A8.5 8.5 0 0 1 8.7 3.9a8.4 8.4 0 0 1 3.8-.9h.5a8.5 8.5 0 0 1 8 8z" />
            </svg>
            Chat
          </button>
          <button type="button" onClick={() => onSetActiveView('history')}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
              <circle cx="12" cy="12" r="9" />
              <path d="M12 7v5l3 2" />
            </svg>
            History ({messages.length})
          </button>
          <button
            type="button"
            className={contextOpen ? 'active' : ''}
            aria-expanded={contextOpen}
            onClick={() => setContextOpen(open => !open)}
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
              <rect x="4" y="4" width="16" height="16" rx="2" />
              <path d="M8 9h8M8 13h8M8 17h5" />
            </svg>
            Context
          </button>
          <button
            type="button"
            className={activeView === 'agent' ? 'active' : ''}
            aria-current={activeView === 'agent' ? 'page' : undefined}
            onClick={() => onSetActiveView('agent')}
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
              <path d="m14.7 6.3 3 3M4 20l4.5-1 10-10a2.1 2.1 0 0 0-3-3l-10 10L4 20z" />
            </svg>
            Tools
          </button>
        </div>

        <div className="dashboard-chat-actions">
          {isSpeaking && (
            <button type="button" className="toolbar-stop-speech" onClick={onStopSpeech} title="Stop CLIRO voice playback">
              ■ Stop Voice
            </button>
          )}
          <button type="button" className="toolbar-new-chat" onClick={onNewChat} title="Start a new chat">
            + New Chat
          </button>
          {whatsappButton}
          <button type="button" onClick={onFocusVision} title="Open Vision & Gesture controls">
            Vision
          </button>
          <button type="button" onClick={onClearChat} title="Clear conversation">
            Clear
          </button>
          <button
            type="button"
            aria-label="Toggle fullscreen"
            title="Toggle fullscreen"
            onClick={toggleFullscreen}
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
              <path d="M8 3H5a2 2 0 0 0-2 2v3m13-5h3a2 2 0 0 1 2 2v3M3 16v3a2 2 0 0 0 2 2h3m13-5v3a2 2 0 0 1-2 2h-3" />
            </svg>
          </button>
        </div>
      </nav>

      {contextOpen && (
        <div className="chat-context-strip" role="note">
          <span>
            <strong>CONTEXT AWARE:</strong> {messages.length} message(s) in session · Follow-ups include up to 20 recent turns
            {selectedProjectName ? ` · Active project: ${selectedProjectName}` : ''}
          </span>
          <button type="button" onClick={() => setContextOpen(false)}>Hide</button>
        </div>
      )}

      <div className="chat-scroll-stage">
        <div className="chat-container" ref={chatContainerRef} onScroll={onScroll} aria-label="Conversation history">
          {messages.length === 0 ? (
            <div className="chat-empty-console">
              <div className="welcome-msg">
                <span className="eyebrow">CLIRO 2060 · NEURAL INTERFACE READY</span>
                <h3>How can I help you today, {displayName}?</h3>
                <p>Ask anything, inspect local projects, attach a local file, or issue voice &amp; gesture commands.</p>
              </div>
              <div className="quick-actions">
                <button type="button" className="action-pill" onClick={() => onSend('Open VS Code')}>Open VS Code</button>
                <button type="button" className="action-pill" onClick={() => onSend('Check my battery')}>Check my battery</button>
                <button type="button" className="action-pill" onClick={() => onSend('Show running processes')}>Running processes</button>
                <button type="button" className="action-pill" onClick={() => onSend('Show network status')}>Network status</button>
              </div>
            </div>
          ) : (
            messages.map((msg, i) => (
              <div key={`${msg.createdAt}-${i}`} className={`msg-row ${msg.role} ${msg.kind || ''} ${msg.actionState || ''}`}>
                <div className="msg-bubble-wrapper">
                  {msg.role === 'cliro' && (
                    <div className="cliro-avatar" aria-hidden="true">C</div>
                  )}

                  <div className={msg.role === 'user' ? 'user-bubble' : `cliro-bubble ${msg.kind || 'response'}-bubble ${msg.isAction ? 'action-bubble' : ''}`}>
                    {msg.role === 'cliro' && (
                      <div className="cliro-msg-head">
                        <strong>CLIRO 2060</strong>
                        <span className="msg-dot" aria-hidden="true">•</span>
                        <time className="message-timestamp" dateTime={msg.createdAt}>
                          {new Date(msg.createdAt).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                        </time>
                        {!msg.isAction && <span className="response-kind-badge">{responseLabelFor(msg.kind)}</span>}
                      </div>
                    )}

                    {msg.role === 'cliro' && msg.isAction && (
                      <>
                        <div className={`action-status-text ${msg.actionState === 'executing' ? 'status-executing' : msg.actionState === 'success' ? 'status-success' : 'status-failed'}`}>
                          <span className={`action-state-mark ${msg.actionState || ''}`}>
                            {msg.actionState === 'success' ? '✓' : msg.actionState === 'failed' ? '!' : '◌'}
                          </span>
                          {msg.actionLabel || (msg.actionState === 'executing' ? 'EXECUTING' : msg.actionState === 'success' ? 'ACTION COMPLETED' : 'ACTION FAILED')}
                        </div>
                        <div className="action-body-copy">{msg.content}</div>
                        {renderTrustControls(msg)}
                        {msg.actionState === 'executing' && (
                          <div className="action-progress-bg"><div className="action-progress-fill" /></div>
                        )}
                      </>
                    )}

                    {msg.role === 'cliro' && !msg.isAction && msg.analysis ? renderCodeAnalysis(msg.analysis) : null}

                    {msg.role === 'cliro' && !msg.isAction && !msg.analysis && (
                      <>
                        {msg.kind === 'verified' && <strong className="verified-answer-label">Answer:</strong>}
                        {msg.preserveFormatting ? (
                          <pre className="response-content">{msg.content}</pre>
                        ) : (
                          <div className="response-content">
                            {msg.content ? (
                              <Suspense fallback={<span className="markdown-loading" role="status">Rendering response…</span>}>
                                <MarkdownMessage content={msg.content} />
                              </Suspense>
                            ) : (
                              <div className="typing-indicator" role="status" aria-label="CLIRO is responding">
                                <i /><i /><i />
                              </div>
                            )}
                          </div>
                        )}
                        {msg.imageDataUrl && (
                          <img className="generated-image-preview" src={msg.imageDataUrl} alt="Verified generated image preview" />
                        )}
                        {msg.kind === 'verified' && msg.factSource && (
                          <div className="verified-fact-meta">
                            <span>Source: <a href={msg.factSource.url} target="_blank" rel="noreferrer">{msg.factSource.title}</a></span>
                            <span>Provider: {msg.factSource.provider}</span>
                            {msg.verifiedAt && <span>Verified: {new Date(msg.verifiedAt).toLocaleString()}</span>}
                            {msg.cached && <span>Cached result</span>}
                          </div>
                        )}
                        {msg.kind === 'verification-error' && msg.verifiedAt && (
                          <div className="verified-fact-meta">Not verified · {new Date(msg.verifiedAt).toLocaleString()}</div>
                        )}
                      </>
                    )}

                    {msg.role === 'cliro' && !msg.isAction && !msg.analysis && msg.content && (
                      <div className="message-response-actions">
                        <button
                          type="button"
                          className={messageFeedback[msg.createdAt] === 'like' ? 'selected' : ''}
                          aria-label="Like response"
                          aria-pressed={messageFeedback[msg.createdAt] === 'like'}
                          onClick={() => onFeedback(msg.createdAt, 'like')}
                        >
                          Like
                        </button>
                        <button
                          type="button"
                          className={messageFeedback[msg.createdAt] === 'dislike' ? 'selected' : ''}
                          aria-label="Dislike response"
                          aria-pressed={messageFeedback[msg.createdAt] === 'dislike'}
                          onClick={() => onFeedback(msg.createdAt, 'dislike')}
                        >
                          Dislike
                        </button>
                        <button type="button" aria-label="Copy response" onClick={() => onCopy(msg.createdAt, msg.content)}>
                          {copiedResponseId === msg.createdAt ? 'Copied' : 'Copy'}
                        </button>
                        {speechAvailable && (
                          <button
                            type="button"
                            aria-label={isSpeaking ? 'Stop speaking' : 'Speak response aloud'}
                            onClick={() => (isSpeaking ? onStopSpeech() : onSpeakMessage(msg.content))}
                          >
                            {isSpeaking ? 'Stop' : 'Speak'}
                          </button>
                        )}
                        <button
                          type="button"
                          aria-label="Regenerate response"
                          disabled={!canRegenerate(i)}
                          onClick={() => onRegenerate(i)}
                        >
                          Regenerate
                        </button>
                        <button type="button" aria-label="Share response" onClick={() => onShare(msg.createdAt, msg.content)}>
                          Share
                        </button>
                        {responseActionNotice?.id === msg.createdAt && <span className="action-notice" role="status">{responseActionNotice.text}</span>}
                      </div>
                    )}

                    {msg.role === 'user' && (
                      <>
                        <div className="user-msg-head">
                          <span>You</span>
                          <span className="msg-dot" aria-hidden="true">•</span>
                          <time dateTime={msg.createdAt}>
                            {new Date(msg.createdAt).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                          </time>
                        </div>
                        <div className="user-msg-content">{msg.content}</div>
                        <div className="user-meta">✓✓</div>
                      </>
                    )}
                  </div>

                  {msg.role === 'user' && (
                    <div className="user-avatar" aria-hidden="true">
                      {displayName.trim().slice(0, 1).toUpperCase() || 'U'}
                    </div>
                  )}
                </div>
              </div>
            ))
          )}
        </div>

        <div className="chat-scroll-controls" aria-label="Chat scroll controls">
          <button type="button" className="chat-scroll-btn" aria-label="Scroll to top" title="Scroll to top" onClick={scrollToTop}>
            ⤒
          </button>
          <button type="button" className="chat-scroll-btn" aria-label="Scroll up" title="Scroll up" onClick={() => scrollChatBy(-220)}>
            ▲
          </button>
          <button type="button" className="chat-scroll-btn" aria-label="Scroll down" title="Scroll down" onClick={() => scrollChatBy(220)}>
            ▼
          </button>
          <button type="button" className="chat-scroll-btn" aria-label="Scroll to bottom" title="Scroll to latest message" onClick={onScrollToBottom}>
            ⤓
          </button>
        </div>
      </div>

      {!shouldAutoScroll && (
        <button
          type="button"
          className="chat-scroll-to-bottom"
          aria-label="Scroll to latest message"
          title="Scroll to latest message"
          onClick={onScrollToBottom}
        >
          ↓ Latest
        </button>
      )}

      <div className="input-wrapper">
        {attachment && (
          <div className="chat-attachment-chip" role="status">
            <span>Attached: <strong>{attachment.name}</strong> ({Math.max(1, Math.round(attachment.size / 1024))} KB)</span>
            <button type="button" aria-label="Remove attached file" onClick={onClearAttachment}>×</button>
          </div>
        )}
        <input
          ref={fileInputRef}
          type="file"
          className="visually-hidden-file-input"
          accept=".txt,.md,.json,.csv,.py,.ts,.tsx,.js,.jsx,.html,.css,.log,.yaml,.yml,.xml"
          onChange={event => {
            const file = event.target.files?.[0];
            if (file) onAttachFile(file);
            event.target.value = '';
          }}
        />
        <div className="input-glass">
          <span className="input-prefix" aria-hidden="true">✦</span>
          <input
            ref={chatInputRef}
            type="text"
            aria-label="Ask CLIRO anything"
            placeholder={attachment ? `Ask CLIRO about ${attachment.name}...` : 'Ask CLIRO anything...'}
            value={input}
            onChange={event => onInputChange(event.target.value)}
            onKeyDown={event => {
              if (event.key === 'Enter') onSend();
            }}
            disabled={agentState === 'executing' || hasPendingApproval}
          />
          <div className="input-tools">
            <span className="input-mode">{selectedProvider}</span>
            {voiceEnabled && (
              <span className="composer-waveform" role="img" aria-label="Voice listening">
                <i /><i /><i /><i /><i /><i /><i />
              </span>
            )}
            <button
              type="button"
              className="btn-attach"
              aria-label="Attach local text or code file"
              title="Attach local text or code file"
              onClick={() => fileInputRef.current?.click()}
              disabled={agentState === 'executing' || hasPendingApproval}
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                <path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" />
              </svg>
            </button>
            <button
              type="button"
              className={`btn-voice ${voiceEnabled ? 'enabled' : ''}`}
              aria-label={voiceEnabled ? 'Disable voice control' : 'Enable voice control'}
              title={voiceEnabled ? 'Disable voice control' : 'Enable voice control'}
              onClick={onToggleVoice}
            >
              <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                <rect x="9" y="2" width="6" height="13" rx="3" />
                <path d="M5 10v2a7 7 0 0 0 14 0v-2M12 19v3m-4 0h8" />
              </svg>
            </button>
            <button
              type="button"
              className="btn-send"
              aria-label="Send message"
              onClick={() => onSend()}
              disabled={agentState === 'executing' || hasPendingApproval || (!input.trim() && !attachment)}
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                <line x1="22" x2="11" y1="2" y2="13" />
                <polygon points="22 2 15 22 11 13 2 9 22 2" />
              </svg>
            </button>
          </div>
        </div>
        <div className="input-hint">
          {chatStorageWarning && <p role="status">{chatStorageWarning}</p>}
          {voiceEnabled ? (
            <span className="listening-banner">
              <i aria-hidden="true" /> Listening... Say &ldquo;Hey CLIRO&rdquo; or speak a command...
            </span>
          ) : (
            <span>ENTER TO TRANSMIT • {selectedProvider} INTELLIGENCE</span>
          )}
        </div>
      </div>
    </section>
  );
}
