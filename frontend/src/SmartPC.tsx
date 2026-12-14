import { useCallback, useEffect, useState } from 'react';
import type { FormEvent } from 'react';

interface Volume {
  mount: string;
  totalBytes: number;
  usedBytes: number;
  freeBytes: number;
  usagePercent: number | null;
}

interface AppRecord {
  name: string;
  installed: boolean;
  running: boolean;
}

interface SearchResult {
  path: string;
  name: string;
  extension: string;
  sizeBytes: number;
  modifiedAt: string;
  isDirectory: boolean;
}

interface HistoryRecord {
  id: string;
  actionName: string;
  timestamp: string;
  operation: string;
  approvalStatus: string;
  executionResult: string;
  failureReason: string;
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

function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes)) return 'Unavailable';
  return `${(bytes / (1024 ** 3)).toFixed(1)} GB`;
}

export default function SmartPC() {
  const [status, setStatus] = useState<{ approvedRoots: string[]; historyCount: number } | null>(null);
  const [system, setSystem] = useState<{ os: string; cpuPercent: number; memory: { usagePercent: number }; volumes: Volume[] } | null>(null);
  const [applications, setApplications] = useState<AppRecord[]>([]);
  const [history, setHistory] = useState<HistoryRecord[]>([]);
  const [searchResults, setSearchResults] = useState<SearchResult[]>([]);
  const [root, setRoot] = useState('');
  const [nameQuery, setNameQuery] = useState('');
  const [extension, setExtension] = useState('');
  const [searchKind, setSearchKind] = useState<'files' | 'folders'>('files');
  const [notice, setNotice] = useState('');

  const refresh = useCallback(async () => {
    try {
      const [statusData, systemData, appData, historyData] = await Promise.all([
        requestJson<{ approvedRoots: string[]; historyCount: number }>(apiUrl('/api/smart-pc/status')),
        requestJson<{ os: string; cpuPercent: number; memory: { usagePercent: number }; volumes: Volume[] }>(apiUrl('/api/smart-pc/system')),
        requestJson<{ applications: AppRecord[] }>(apiUrl('/api/smart-pc/apps')),
        requestJson<{ history: HistoryRecord[] }>(apiUrl('/api/smart-pc/history'))
      ]);
      setStatus(statusData);
      setSystem(systemData);
      setApplications(appData.applications);
      setHistory(historyData.history);
      if (!root && statusData.approvedRoots.length > 0) setRoot(statusData.approvedRoots[0]);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Smart PC could not be loaded.');
    }
  }, [root]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const runSearch = async (event: FormEvent) => {
    event.preventDefault();
    try {
      const params = new URLSearchParams({ kind: searchKind, root, name: nameQuery, extension });
      const result = await requestJson<{ results: SearchResult[] }>(apiUrl(`/api/smart-pc/search?${params}`));
      setSearchResults(result.results);
      setNotice(`${result.results.length} approved result(s) found.`);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'File search failed.');
    }
  };

  const appAction = async (application: string, action: 'OPEN_APPLICATION' | 'FOCUS_APPLICATION' | 'CLOSE_APPLICATION') => {
    const requiresApproval = action === 'CLOSE_APPLICATION';
    const approved = !requiresApproval || window.confirm(`Allow CLIRO to gracefully close ${application}?`);
    if (requiresApproval && !approved) return;
    try {
      await requestJson(apiUrl('/api/smart-pc/app'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ application, action, approved })
      });
      setNotice(`${application} action completed or verified.`);
      await refresh();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Application action failed.');
    }
  };

  const openFile = async (path: string) => {
    if (!window.confirm(`Allow CLIRO to open ${path}?`)) return;
    try {
      await requestJson(apiUrl('/api/smart-pc/file/open'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ path, approved: true })
      });
      setNotice('Selected file opened.');
      await refresh();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'File could not be opened.');
    }
  };

  const revealFile = async (path: string) => {
    if (!window.confirm(`Reveal ${path} in File Explorer?`)) return;
    try {
      await requestJson(apiUrl('/api/smart-pc/file/reveal'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ path, approved: true })
      });
      setNotice('Selected file revealed.');
      await refresh();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'File could not be revealed.');
    }
  };

  const runWorkflow = async (name: string) => {
    if (!window.confirm(`Execute the ${name} workflow?`)) return;
    try {
      await requestJson(apiUrl('/api/smart-pc/workflow'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, approved: true })
      });
      setNotice(`${name} workflow completed or verified.`);
      await refresh();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Workflow failed or was cancelled.');
    }
  };

  const clearHistory = async () => {
    if (!window.confirm('Clear the Smart PC action history?')) return;
    try {
      await requestJson(apiUrl('/api/smart-pc/history'), { method: 'DELETE' });
      setNotice('Smart PC action history cleared.');
      await refresh();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Action history could not be cleared.');
    }
  };

  return (
    <div className="smart-pc">
      {notice && <p className="smart-pc-notice" role="status">{notice}</p>}
      {system && (
        <section className="smart-pc-summary">
          <article><span>OS</span><strong>{system.os}</strong></article>
          <article><span>CPU</span><strong>{system.cpuPercent}%</strong></article>
          <article><span>RAM</span><strong>{system.memory.usagePercent}%</strong></article>
          {system.volumes.map(volume => (
            <article key={volume.mount}><span>{volume.mount}</span><strong>{formatBytes(volume.freeBytes)} free</strong><small>{volume.usagePercent ?? 'Unavailable'}% used</small></article>
          ))}
        </section>
      )}

      <section className="smart-pc-panel">
        <div className="smart-pc-panel-head"><div><span className="eyebrow">APPLICATIONS</span><h3>Approved application manager</h3></div></div>
        <div className="smart-pc-app-grid">
          {applications.map(application => (
            <article key={application.name}>
              <div><strong>{application.name}</strong><small>{application.installed ? 'Installed' : 'Unavailable'} · {application.running ? 'Running' : 'Not running'}</small></div>
              <div className="smart-pc-actions">
                <button type="button" disabled={!application.installed} onClick={() => void appAction(application.name, 'OPEN_APPLICATION')}>OPEN</button>
                <button type="button" disabled={!application.running} onClick={() => void appAction(application.name, 'FOCUS_APPLICATION')}>FOCUS</button>
                <button type="button" disabled={!application.running} onClick={() => void appAction(application.name, 'CLOSE_APPLICATION')}>CLOSE</button>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="smart-pc-panel">
        <div className="smart-pc-panel-head"><div><span className="eyebrow">FILE DISCOVERY</span><h3>Approved file search</h3></div></div>
        {status && (
          <label className="smart-pc-form-label">Search root
            <select value={root} onChange={event => setRoot(event.target.value)}>
              {status.approvedRoots.map(approvedRoot => <option key={approvedRoot} value={approvedRoot}>{approvedRoot}</option>)}
            </select>
          </label>
        )}
        <form className="smart-pc-search" onSubmit={runSearch}>
          <label>Name<input value={nameQuery} onChange={event => setNameQuery(event.target.value)} /></label>
          <label>Extension<input value={extension} placeholder=".py" onChange={event => setExtension(event.target.value)} /></label>
          <label>Kind<select value={searchKind} onChange={event => setSearchKind(event.target.value === 'folders' ? 'folders' : 'files')}><option value="files">Files</option><option value="folders">Folders</option></select></label>
          <button type="submit" className="workspace-action">SEARCH</button>
        </form>
        <div className="smart-pc-results">
          {searchResults.length === 0 ? <p className="workspace-empty">No search results.</p> : searchResults.map(result => (
            <article key={result.path}>
              <div><strong>{result.name}</strong><small>{result.path} · {result.isDirectory ? 'folder' : formatBytes(result.sizeBytes)}</small></div>
              {!result.isDirectory && (
                <div className="smart-pc-actions">
                  <button type="button" onClick={() => void openFile(result.path)}>OPEN</button>
                  <button type="button" onClick={() => void revealFile(result.path)}>REVEAL</button>
                </div>
              )}
            </article>
          ))}
        </div>
      </section>

      <section className="smart-pc-panel">
        <div className="smart-pc-panel-head"><div><span className="eyebrow">WORKFLOWS</span><h3>Approved workflows</h3></div></div>
        <div className="smart-pc-workflows">
          <button type="button" className="workspace-action" onClick={() => void runWorkflow('Development workspace')}>PREPARE DEVELOPMENT WORKSPACE</button>
          <button type="button" className="workspace-action" onClick={() => void runWorkflow('Study workspace')}>PREPARE STUDY WORKSPACE</button>
        </div>
      </section>

      <section className="smart-pc-panel">
        <div className="smart-pc-panel-head">
          <div><span className="eyebrow">ACTION HISTORY</span><h3>Smart PC activity</h3></div>
          <button type="button" className="workspace-action" onClick={() => void clearHistory()}>CLEAR HISTORY</button>
        </div>
        <div className="smart-pc-history">
          {history.length === 0 ? <p className="workspace-empty">No Smart PC actions logged.</p> : history.map(entry => (
            <article key={entry.id}>
              <div><strong>{entry.actionName}</strong><small>{new Date(entry.timestamp).toLocaleString()} · {entry.approvalStatus}</small></div>
              <p>{entry.operation} — {entry.executionResult}{entry.failureReason ? ` · ${entry.failureReason}` : ''}</p>
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}
