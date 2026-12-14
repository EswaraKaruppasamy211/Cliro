import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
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

interface UploadedDocument {
  id: string;
  name: string;
  type: 'pdf' | 'txt';
  sizeBytes: number;
  createdAt: string;
  chunkCount: number;
  pageCount: number;
  status: string;
  ocrNotice?: string;
}

interface DocumentSource {
  documentId: string;
  documentName: string;
  pageNumber: number | null;
  chunkIndex: number;
  similarity: number;
}

interface Props {
  messages: KnowledgeMessage[];
  projects: KnowledgeProject[];
  selectedProjectName?: string;
  backendOnline: boolean | null;
  ollamaConnected: boolean;
  activeModel: string;
  openaiConfigured: boolean;
  selectedProvider: 'OLLAMA' | 'OPENAI';
  onRunPrompt: (prompt: string) => void;
  onNavigate: (view: ActiveView) => void;
}

const apiUrl = (path: string) => {
  const baseUrl = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '');
  return baseUrl ? `${baseUrl}${path}` : path;
};

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data && typeof data.error === 'string' ? data.error : `Request failed with HTTP ${response.status}.`);
  }
  return data as T;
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
  openaiConfigured,
  selectedProvider,
  onRunPrompt,
  onNavigate
}: Props) {
  const [searchQuery, setSearchQuery] = useState('');
  const [documents, setDocuments] = useState<UploadedDocument[]>([]);
  const [selectedDocumentIds, setSelectedDocumentIds] = useState<string[]>([]);
  const [cloudSharing, setCloudSharing] = useState(false);
  const [documentNotice, setDocumentNotice] = useState('');
  const [documentQuestion, setDocumentQuestion] = useState('');
  const [documentAnswer, setDocumentAnswer] = useState('');
  const [documentSources, setDocumentSources] = useState<DocumentSource[]>([]);
  const [documentProvider, setDocumentProvider] = useState<'OLLAMA' | 'OPENAI'>(selectedProvider);
  const [uploading, setUploading] = useState(false);

  const refreshDocuments = async () => {
    try {
      const [status, result] = await Promise.all([
        requestJson<{ cloudSharing: boolean }>(apiUrl('/api/documents/status')),
        requestJson<{ documents: UploadedDocument[] }>(apiUrl('/api/documents'))
      ]);
      setCloudSharing(status.cloudSharing);
      setDocuments(result.documents);
    } catch (error) {
      setDocumentNotice(error instanceof Error ? error.message : 'Documents could not be loaded.');
    }
  };

  useEffect(() => {
    void refreshDocuments();
  }, []);

  const uploadDocument = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const input = event.currentTarget.elements.namedItem('document-file') as HTMLInputElement | null;
    const file = input?.files?.[0];
    if (!file) {
      setDocumentNotice('Choose a PDF or TXT file first.');
      return;
    }
    setUploading(true);
    try {
      const formData = new FormData();
      formData.append('file', file);
      const result = await requestJson<{ document: UploadedDocument }>(apiUrl('/api/documents/upload'), {
        method: 'POST',
        body: formData
      });
      setDocumentNotice(`Indexed ${result.document.name} with ${result.document.chunkCount} chunks.`);
      setSelectedDocumentIds(current => [...current, result.document.id]);
      event.currentTarget.reset();
      await refreshDocuments();
    } catch (error) {
      setDocumentNotice(error instanceof Error ? error.message : 'Document upload failed.');
    } finally {
      setUploading(false);
    }
  };

  const setDocumentCloudSharing = async (enabled: boolean) => {
    try {
      await requestJson(apiUrl('/api/documents/status'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ cloudSharing: enabled })
      });
      setCloudSharing(enabled);
      setDocumentNotice(enabled ? 'Cloud document sharing enabled.' : 'Cloud document sharing disabled.');
    } catch (error) {
      setDocumentNotice(error instanceof Error ? error.message : 'Cloud-sharing setting could not be changed.');
    }
  };

  const deleteDocument = async (documentId: string) => {
    if (!window.confirm('Delete this uploaded document and index?')) return;
    try {
      await requestJson(apiUrl(`/api/documents/${encodeURIComponent(documentId)}`), { method: 'DELETE' });
      setSelectedDocumentIds(current => current.filter(id => id !== documentId));
      setDocumentNotice('Document deleted.');
      await refreshDocuments();
    } catch (error) {
      setDocumentNotice(error instanceof Error ? error.message : 'Document could not be deleted.');
    }
  };

  const askDocuments = async (event: FormEvent) => {
    event.preventDefault();
    if (!documentQuestion.trim()) return;
    setDocumentAnswer('');
    setDocumentSources([]);
    try {
      const result = await requestJson<{
        answer: string;
        sources: DocumentSource[];
        missingInformation: boolean;
      }>(apiUrl('/api/documents/ask'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          question: documentQuestion,
          documentIds: selectedDocumentIds,
          provider: documentProvider
        })
      });
      setDocumentAnswer(result.answer);
      setDocumentSources(result.sources);
      setDocumentNotice(result.missingInformation ? 'No relevant document text was found.' : 'Answer generated from retrieved document context.');
    } catch (error) {
      setDocumentNotice(error instanceof Error ? error.message : 'Document question could not be answered.');
    }
  };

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

      <section className="knowledge-section document-intelligence" aria-label="Document Intelligence RAG">
        <div className="knowledge-section-head">
          <div>
            <span className="eyebrow">DOCUMENT INTELLIGENCE</span>
            <h3>Upload, index, and ask</h3>
          </div>
        </div>
        <form className="document-upload-form" onSubmit={uploadDocument}>
          <label>
            PDF or TXT
            <input name="document-file" type="file" accept=".pdf,.txt,application/pdf,text/plain" disabled={uploading} />
          </label>
          <button type="submit" className="workspace-action" disabled={uploading}>
            {uploading ? 'INDEXING...' : 'UPLOAD & INDEX'}
          </button>
        </form>
        <label className="document-cloud-toggle">
          <input
            type="checkbox"
            checked={cloudSharing}
            onChange={event => void setDocumentCloudSharing(event.target.checked)}
          />
          Allow document context to be sent to OpenAI
        </label>
        <label className="document-provider-select">
          Question provider
          <select value={documentProvider} onChange={event => setDocumentProvider(event.target.value === 'OPENAI' ? 'OPENAI' : 'OLLAMA')}>
            <option value="OLLAMA">Ollama · local</option>
            <option value="OPENAI" disabled={!openaiConfigured}>OpenAI · {openaiConfigured ? 'configured' : 'not configured'}</option>
          </select>
        </label>
        <p className="document-privacy-note">
          Local embeddings use Ollama `nomic-embed-text:latest` when available. Cloud sharing is off by default.
        </p>
        {documentNotice && <p className="document-notice" role="status">{documentNotice}</p>}

        <div className="document-list">
          {documents.length === 0 ? (
            <p className="workspace-empty">No PDF or TXT documents uploaded yet.</p>
          ) : documents.map(document => (
            <article className="document-card" key={document.id}>
              <label className="document-select">
                <input
                  type="checkbox"
                  checked={selectedDocumentIds.includes(document.id)}
                  onChange={event => setSelectedDocumentIds(current => event.target.checked
                    ? [...current, document.id]
                    : current.filter(id => id !== document.id))}
                />
                <span>
                  <strong>{document.name}</strong>
                  <small>{document.type.toUpperCase()} · {document.chunkCount} chunks · {document.status}</small>
                </span>
              </label>
              <button type="button" className="action-pill" onClick={() => void deleteDocument(document.id)}>DELETE</button>
            </article>
          ))}
        </div>

        <form className="document-question-form" onSubmit={askDocuments}>
          <label>
            Ask selected documents
            <textarea
              value={documentQuestion}
              maxLength={2000}
              onChange={event => setDocumentQuestion(event.target.value)}
              placeholder="Summarize this document or find a specific rule..."
            />
          </label>
          <button type="submit" className="workspace-action" disabled={!documentQuestion.trim() || selectedDocumentIds.length === 0}>
            ASK DOCUMENTS
          </button>
        </form>

        {documentAnswer && (
          <section className="document-answer" aria-label="Document answer">
            <h4>Document answer</h4>
            <p>{documentAnswer}</p>
            {documentSources.length > 0 && (
              <div className="document-sources">
                <strong>Sources</strong>
                {documentSources.map((source, index) => (
                  <span key={`${source.documentId}-${source.chunkIndex}-${index}`}>
                    {source.documentName}{source.pageNumber ? ` · page ${source.pageNumber}` : ''} · chunk {source.chunkIndex + 1}
                  </span>
                ))}
              </div>
            )}
          </section>
        )}
      </section>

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

