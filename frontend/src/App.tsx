import { lazy, Suspense, useState, useEffect, useRef, useCallback } from 'react';
import type { FormEvent } from 'react';
import { createPortal } from 'react-dom';
import ActiveModelPanel from './ActiveModelPanel';
import ActivityFeed from './ActivityFeed';
import ChatConsole from './ChatConsole';
import type { ChatAttachment } from './ChatConsole';
import CommandCenter from './CommandCenter';
import CommandNavigation from './CommandNavigation';
import CommandTopNavigation from './CommandTopNavigation';
import HolographicGlobe from './HolographicGlobe';
import KnowledgeHub from './KnowledgeHub';
import PersonalManager from './PersonalManager';
import SmartPC from './SmartPC';
import QuickActions from './QuickActions';
import SystemNexus from './SystemNexus';
import type { TelemetrySample } from './SystemNexus';
import type { HeadRotation, VoiceControls } from './VisionVoiceControls';
import type { GestureAction } from './vision/GestureRecognizer';
import type { ActiveView } from './types';
import {
  DEFAULT_SPEECH_PREFERENCES,
  classifyVoiceCommand,
  isFemaleEnglishVoice,
  LocalSpeechQueue,
  selectSpeechVoice
} from './speech';
import type { SpeechPlaybackState, SpeechPreferences } from './speech';
import {
  loadExperiencePreferences,
  saveExperiencePreferences
} from './experiencePreferences';
import type { ExperiencePreferences, InteractionLanguage } from './experiencePreferences';
import {
  configureChromeTabActions,
  getChromeBridgeStatus,
  runChromeTabGesture
} from './chromeTabActions';
import { actionLabelFor, actionStateFor, isStructuredActionSuccess } from './actionTrust';
import type { ChromeBridgeStatus, ChromeTabOperation, ChromeTabResult } from './chromeBridge';
import { mergeActivityEvent } from './activity';
import type { ActivityEvent } from './activity';
import {
  clearConversationHistory,
  conversationContext,
  loadConversationHistory,
  saveConversationHistory
} from './conversationMemory';
import type { StoredConversationMessage } from './conversationMemory';
import './index.css';
import './command-center.css';
import './cliro-2060.css';

const VisionVoiceControls = lazy(() => import('./VisionVoiceControls'));

interface BatteryStatus { percent: number; isCharging: boolean; hasBattery: boolean; }
interface SystemStatus { cpu: string; ram: string; storage: string; os: string; battery: BatteryStatus; }
interface ExtendedSystemDetails {
  device: string;
  os: string;
  processor: string;
  cpuCores: { physical: number | null; logical: number | null };
  cpuPercent: number | null;
  memory: { used: string; total: string; available: string; percent: number | null };
  uptime: string;
  bootTime: string | null;
  pythonVersion: string;
  volumes: Array<{ mount: string; totalBytes: number; usedBytes: number; freeBytes: number; usagePercent: number | null }>;
  network: {
    hostname: string;
    interfaces: Array<{ name: string; isUp: boolean; speedMbps: number | null; ipv4: string[] }>;
    bytesSentMb: number | null;
    bytesRecvMb: number | null;
  };
  topProcesses: Array<{ pid: number; name: string; memoryMb: number }>;
}
interface OllamaModelsResponse { models?: string[]; configuredModel?: string; }
interface ProviderStatusResponse {
  preferredProvider?: 'OLLAMA' | 'OPENAI';
  openaiConfigured?: boolean;
  imageGenerationConfigured?: boolean;
  imageGenerationProvider?: string;
}
interface HybridAIStatus {
  preferredProvider: 'OLLAMA' | 'OPENAI';
  automaticRouting: boolean;
  cloudFallback: boolean;
  projectCloudSharing: boolean;
  selectedOllamaModel: string;
  selectedOpenAIModel: string;
  warning?: string;
  selectionWarning?: string;
  ollama: { connected: boolean; configuredModel: string; selectedModel: string; models: string[]; error: string };
  openai: { configured: boolean; connected: boolean; configuredModel: string; selectedModel: string; models: string[]; error: string };
}
interface AIUsage {
  requestCount: number;
  errorCount: number;
  averageResponseTimeMs: number | null;
  providerRequests: { OLLAMA: number; OPENAI: number };
  providerErrors: { OLLAMA: number; OPENAI: number };
  usageScope: string;
}
interface PersonalMemoryStatus {
  enabled: boolean;
  cloudSharing: boolean;
  count: number;
  warning?: string;
}
interface PersonalMemoryRecord {
  id: string;
  category: 'user_preference' | 'project_context' | 'general_context';
  title: string;
  content: string;
  createdAt: string;
  updatedAt: string;
}
interface CodeAnalysisFinding { file?: string; line?: number; severity: 'error' | 'warning' | 'info'; type: string; message: string; }
interface CodeAnalysisResult {
  type: 'CODE_ANALYSIS';
  project: string;
  success: boolean;
  message: string;
  analysisMethod: string;
  durationMs: number;
  filesScanned: string[];
  filesSkipped: Array<{ file: string; reason: string }>;
  skippedCount: number;
  excludedDirectories: string[];
  bounded: boolean;
  findingsTruncated: boolean;
  errors: CodeAnalysisFinding[];
  warnings: CodeAnalysisFinding[];
  informationalFindings: CodeAnalysisFinding[];
}
interface Message {
  role: 'user' | 'cliro';
  content: string;
  createdAt: string;
  speechId?: string;
  isAction?: boolean;
  actionState?: 'executing' | 'success' | 'failed';
  actionLabel?: string;
  preserveFormatting?: boolean;
  kind?: 'ai' | 'response' | 'system' | 'filesystem' | 'analysis' | 'error' | 'application' | 'verified' | 'verification-error';
  analysis?: CodeAnalysisResult;
  factSource?: { title: string; url: string; provider: string };
  imageDataUrl?: string;
  verifiedAt?: string;
  cached?: boolean;
  trustProjectId?: string;
  trustRequestId?: string;
  workspaceTrustStatus?: 'TRUSTED' | 'RESTRICTED' | 'UNAVAILABLE' | 'WRONG_WORKSPACE' | 'OUTSIDE_CLIRO_ROOT' | 'CANCELLED' | 'PENDING_USER_CONFIRMATION';
}
type ActionSource = 'chat' | 'voice' | 'gesture';
type DetectedGesture = 'FIST' | 'ROTATE_LEFT' | 'ROTATE_RIGHT' | 'OPEN_PALM' | 'CLOSED_FIST' | 'THUMBS_UP' | 'THUMBS_DOWN' | 'POINT' | 'V_SIGN';
interface UserProject {
  id: string;
  name: string;
  path: string;
  createdAt: string;
  lastOpenedAt: string;
  status: 'ready';
  template?: ProjectTemplate;
  language?: string;
  buildStatus?: 'NOT_RUN' | 'BUILDING' | 'PASSED' | 'FAILED';
  testStatus?: 'NOT_RUN' | 'TESTING' | 'PASSED' | 'FAILED' | 'NOT_CONFIGURED';
  runStatus?: 'STOPPED' | 'STARTING' | 'RUNNING' | 'FAILED';
}
type ProjectTemplate = 'blank' | 'basic' | 'react' | 'node' | 'typescript' | 'python' | 'java' | 'html';
interface ProjectTreeEntry { path: string; type: 'file' | 'folder'; depth: number; }
interface GeneratedProjectFile { path: string; status: string; bytes: number; }
interface ProjectGenerationReport {
  status: string;
  model: string;
  projectPath: string;
  filesCreated: string[];
  filesPopulated: string[];
  files: GeneratedProjectFile[];
  errors: string[];
  plan: {
    summary: string;
    architecture: string[];
    directories: string[];
    files: Array<{ path: string; purpose: string }>;
    dependencies: string[];
    runInstructions: string[];
  };
}
interface ProjectSnapshot {
  project: UserProject;
  fileCount: number;
  folderCount: number;
  languages: string[];
  dependencyFiles: string[];
  dependencies: string[];
  dependencyDiagnostics: string[];
  entryPoints: string[];
  files: ProjectTreeEntry[];
  bounded: boolean;
  gitStatus: string;
  scannedAt: string;
  generation?: ProjectGenerationReport;
}
interface ProjectExecutionResult {
  executionId: string;
  projectId: string;
  status: 'AWAITING_APPROVAL' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'CANCELLED' | string;
  buildResult?: { status: string; verified: boolean; command?: { exitCode: number | null; stdout: string; stderr: string } };
  testResult?: { status: string; verified: boolean; command?: { exitCode: number | null; stdout: string; stderr: string } };
  runResult?: { status: string; verified: boolean; pid?: number; port?: number; url?: string; error?: string };
  vsCodeResult?: {
    verified?: boolean;
    message?: string;
    workspacePath?: string;
    projectId?: string;
    workspaceTrustStatus?: Message['workspaceTrustStatus'];
    states?: string[];
  };
  diagnosis?: { category: string; summary: string; suggestedFix: string };
  error?: string;
}
interface ProjectSelectionResult {
  id: string;
  name: string;
  path: string;
  fileCount: number;
  files: string[];
}
interface VisionUiStatus {
  cameraState: string;
  handTrackingState: string;
  voiceEnabled: boolean;
  voiceError: string;
}

const SPEECH_PREFERENCES_KEY = 'cliro.speech.preferences.v2';
const LEGACY_SPEECH_PREFERENCES_KEY = 'cliro.speech.preferences';
const DISPLAY_NAME_KEY = 'cliro.display-name';

function loadDisplayName(): { name: string; error: string } {
  try {
    const savedName = localStorage.getItem(DISPLAY_NAME_KEY)?.trim();
    return { name: savedName || 'Eswara', error: '' };
  } catch (error) {
    return {
      name: 'Eswara',
      error: `Display name could not be loaded: ${error instanceof Error ? error.message : String(error)}`
    };
  }
}

function isCancellationRequest(text: string): boolean {
  return /^(?:please\s+)?(?:cancel(?:\s+that)?|cancel\s*(?:pannu|பண்ணு)|வேண்டாம்|நிறுத்து|நிறுத்திவிடு)[.!?]*$/iu.test(text.trim());
}

function loadSpeechPreferences(): SpeechPreferences {
  try {
    const stored = localStorage.getItem(SPEECH_PREFERENCES_KEY);
    if (stored) {
      const parsed = JSON.parse(stored) as Partial<SpeechPreferences>;
      return {
        ...DEFAULT_SPEECH_PREFERENCES,
        ...parsed,
        enabled: typeof parsed.enabled === 'boolean' ? parsed.enabled : DEFAULT_SPEECH_PREFERENCES.enabled,
        voiceURI: typeof parsed.voiceURI === 'string' ? parsed.voiceURI : '',
        rate: typeof parsed.rate === 'number' ? Math.min(1.2, Math.max(0.7, parsed.rate)) : DEFAULT_SPEECH_PREFERENCES.rate,
        pitch: typeof parsed.pitch === 'number' ? Math.min(1.4, Math.max(0.8, parsed.pitch)) : DEFAULT_SPEECH_PREFERENCES.pitch,
        volume: typeof parsed.volume === 'number' ? Math.min(1, Math.max(0, parsed.volume)) : DEFAULT_SPEECH_PREFERENCES.volume
      };
    }
    const legacy = localStorage.getItem(LEGACY_SPEECH_PREFERENCES_KEY);
    if (legacy) {
      const parsed = JSON.parse(legacy) as Partial<SpeechPreferences>;
      return {
        ...DEFAULT_SPEECH_PREFERENCES,
        voiceURI: typeof parsed.voiceURI === 'string' ? parsed.voiceURI : '',
        rate: typeof parsed.rate === 'number' ? Math.min(1.2, Math.max(0.7, parsed.rate)) : DEFAULT_SPEECH_PREFERENCES.rate,
        pitch: typeof parsed.pitch === 'number' ? Math.min(1.4, Math.max(0.8, parsed.pitch)) : DEFAULT_SPEECH_PREFERENCES.pitch,
        volume: typeof parsed.volume === 'number' ? Math.min(1, Math.max(0, parsed.volume)) : DEFAULT_SPEECH_PREFERENCES.volume
      };
    }
    return DEFAULT_SPEECH_PREFERENCES;
  } catch {
    return DEFAULT_SPEECH_PREFERENCES;
  }
}

function historyMessage(message: Omit<Message, 'createdAt'>): Message {
  return { ...message, createdAt: new Date().toISOString() };
}

function storedConversationMessages(messages: Message[]): StoredConversationMessage[] {
  return messages.flatMap(message => {
    const isUserMessage = message.role === 'user';
    const isOrdinaryAssistantMessage = message.role === 'cliro'
      && !message.isAction
      && (message.kind === 'ai' || message.kind === 'response' || message.kind === 'verified');
    if ((!isUserMessage && !isOrdinaryAssistantMessage) || !message.content.trim()) return [];
    return [{
      role: isUserMessage ? 'user' : 'assistant',
      content: message.content,
      createdAt: message.createdAt
    }];
  });
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  const data: unknown = await response.json();
  if (!response.ok) {
    const detail = data && typeof data === 'object' && 'error' in data && typeof data.error === 'string'
      ? data.error
      : `Request failed with HTTP ${response.status}.`;
    throw new Error(detail);
  }
  return data as T;
}
interface PendingActionApproval {
  prompt: string;
  source: ActionSource;
  gesture?: DetectedGesture;
  approvalRequestId?: string;
  projectName?: string;
  projectTemplate?: ProjectTemplate;
  openInVSCode?: boolean;
  expiresAt?: string;
  approvalType?: 'DEPENDENCY_INSTALL' | 'REPAIR_FIX' | 'IMAGE_GENERATION' | 'PROJECT_MODIFICATION';
  executionId?: string;
  projectId?: string;
  projectPath?: string;
  dependencies?: string[];
  command?: string;
  repairProposal?: { filePath: string; summary: string };
  projectPlan?: {
    projectName: string;
    description: string;
    language: string;
    frontend: string;
    backend: string;
    database: string;
    features: string[];
    roles: string[];
    folders: string[];
    files: string[];
    dependencies: string[];
    commands: string[];
    testPlan: string[];
  };
  imagePlan?: {
    provider: string;
    purpose: string;
    prompt: string;
    count: number;
    projectName?: string;
    outputPaths: string[];
  };
  modificationPlan?: {
    instruction: string;
    changes: Array<{
      operation: 'CREATE' | 'REPLACE';
      path: string;
      content: string;
      diff: {
        beforeBytes: number;
        afterBytes: number;
        beforeLines: number;
        afterLines: number;
        lineDelta: number;
      };
    }>;
  };
}

const apiUrl = (path: string) => {
  const baseUrl = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '');
  if (baseUrl) return `${baseUrl}${path.startsWith('/') ? path : `/${path}`}`;
  return path;
};


function responseLabelFor(kind: Message['kind']): string {
  switch (kind) {
    case 'ai': return 'AI RESPONSE';
    case 'system': return 'SYSTEM';
    case 'filesystem': return 'PROJECT RESULT';
    case 'application': return 'APPLICATION RESULT';
    case 'error': return 'REQUEST ERROR';
    case 'verified': return 'VERIFIED';
    case 'verification-error': return 'VERIFICATION FAILED';
    default: return 'CLIRO RESPONSE';
  }
}

function formatCodeAnalysis(result: CodeAnalysisResult): string {
  const lines = [
    result.message,
    `Project: ${result.project}`,
    `Analysis method: ${result.analysisMethod}`,
    `Duration: ${result.durationMs} ms`,
    `Files scanned: ${result.filesScanned.length}`
  ];
  if (result.filesScanned.length > 0) {
    lines.push(...result.filesScanned.slice(0, 20).map(file => `  ${file}`));
    if (result.filesScanned.length > 20) lines.push(`  …and ${result.filesScanned.length - 20} more`);
  }
  if (result.skippedCount > 0) {
    lines.push(`Files skipped: ${result.skippedCount}`);
    lines.push(...result.filesSkipped.slice(0, 10).map(file => `  ${file.file}: ${file.reason}`));
    if (result.skippedCount > result.filesSkipped.length) lines.push(`  …and ${result.skippedCount - result.filesSkipped.length} more`);
  }
  if (result.excludedDirectories.length > 0) {
    lines.push(`Excluded directories: ${result.excludedDirectories.join(', ')}`);
  }

  for (const [heading, findings] of [
    ['Errors', result.errors],
    ['Warnings', result.warnings],
    ['Informational findings', result.informationalFindings]
  ] as const) {
    if (findings.length === 0) continue;
    lines.push(`${heading} (${findings.length}):`);
    lines.push(...findings.slice(0, 50).map(finding =>
      `  ${finding.type}${finding.file ? ` — ${finding.file}` : ''}${finding.line ? `:${finding.line}` : ''}\n  ${finding.message}`
    ));
    if (findings.length > 50) lines.push(`  …and ${findings.length - 50} more`);
  }
  if (result.findingsTruncated) lines.push('Some findings were omitted because the reporting limit was reached.');
  if (result.bounded) lines.push('The analysis was bounded; not every eligible project file may have been scanned.');
  return lines.join('\n');
}

function CodeAnalysisCard({ result }: { result: CodeAnalysisResult }) {
  const groups: Array<{ label: string; items: CodeAnalysisFinding[]; tone: string }> = [
    { label: 'ERROR', items: result.errors, tone: 'error' },
    { label: 'WARNING', items: result.warnings, tone: 'warning' },
    { label: 'INFO', items: result.informationalFindings, tone: 'info' }
  ];

  return (
    <section className="analysis-card">
      <div className="analysis-card-header">
        <div>
          <span className="eyebrow">STATIC INSPECTION</span>
          <h3>Code analysis</h3>
        </div>
        <span className={`analysis-status ${!result.success ? 'failed' : result.errors.length ? 'issues' : 'clean'}`}>
          {!result.success ? 'FAILED' : result.errors.length ? 'ERRORS FOUND' : result.warnings.length ? 'WARNINGS' : 'NO ERRORS'}
        </span>
      </div>
      <div className="analysis-stats">
        <div><span>PROJECT</span><strong>{result.project.toUpperCase()}</strong></div>
        <div><span>FILES SCANNED</span><strong>{result.filesScanned.length}</strong></div>
        <div><span>ERRORS</span><strong className={result.errors.length ? 'tone-error' : ''}>{result.errors.length}</strong></div>
        <div><span>WARNINGS</span><strong className={result.warnings.length ? 'tone-warning' : ''}>{result.warnings.length}</strong></div>
      </div>
      <p className="analysis-summary">{result.message}</p>
      <div className="analysis-method"><span>METHOD</span>{result.analysisMethod}</div>
      <div className="analysis-method"><span>BUILD / TEST</span>Not run · this result is static analysis only</div>
      {result.filesSkipped.some(file => /sensitive/i.test(file.reason)) && (
        <div className="analysis-method">
          <span>SENSITIVE FILES</span>
          {result.filesSkipped.filter(file => /sensitive/i.test(file.reason)).length} omitted from inspection
        </div>
      )}
      {(result.skippedCount > 0 || result.excludedDirectories.length > 0 || result.bounded) && (
        <div className="analysis-coverage">
          <span>SCAN COVERAGE</span>
          <p>
            {result.skippedCount} file(s) skipped
            {result.excludedDirectories.length > 0 ? ` · excluded ${result.excludedDirectories.join(', ')}` : ''}
            {result.bounded ? ' · analysis reached a safety bound' : ''}
          </p>
        </div>
      )}
      {result.filesScanned.length > 0 && (
        <details className="analysis-file-list">
          <summary>SCANNED FILES <span>{result.filesScanned.length}</span></summary>
          <ul>{result.filesScanned.map(file => <li key={file}>{file}</li>)}</ul>
        </details>
      )}
      {groups.filter(group => group.items.length > 0).map(group => (
        <div className="finding-group" key={group.label}>
          <h4 className={`finding-heading ${group.tone}`}>{group.label}<span>{group.items.length}</span></h4>
          {group.items.map((finding, index) => (
            <article className={`finding-item ${group.tone}`} key={`${finding.file || finding.type}-${finding.line || index}-${index}`}>
              <div className="finding-location">
                <span>{finding.file || finding.type}</span>
                {finding.line ? <strong>LINE {finding.line}</strong> : null}
              </div>
              <p>{finding.message}</p>
            </article>
          ))}
        </div>
      ))}
      <div className="analysis-footer">
        <span>{result.filesScanned.length} FILES · {result.durationMs} MS</span>
        {result.findingsTruncated ? <span>FINDINGS LIMITED</span> : null}
      </div>
    </section>
  );
}

function WhatsAppComposer() {
  const [isOpen, setIsOpen] = useState(false);
  const [phone, setPhone] = useState('');
  const [message, setMessage] = useState('');
  const normalizedPhone = phone.replace(/\D/g, '');
  const isValidPhone = /^[1-9]\d{7,14}$/.test(normalizedPhone);
  const trimmedMessage = message.trim();
  const whatsappUrl = isValidPhone && trimmedMessage
    ? `https://wa.me/${normalizedPhone}?text=${encodeURIComponent(trimmedMessage)}`
    : null;

  return (
    <>
      <button
        type="button"
        className="whatsapp-toolbar-button"
        aria-expanded={isOpen}
        onClick={() => setIsOpen(true)}
      >
        <span aria-hidden="true">◉</span> WHATSAPP
      </button>
      {isOpen && createPortal(
        <div
          className="whatsapp-dialog-backdrop"
          role="presentation"
          onMouseDown={event => {
            if (event.target === event.currentTarget) setIsOpen(false);
          }}
          onKeyDown={event => {
            if (event.key === 'Escape') setIsOpen(false);
          }}
        >
          <section className="whatsapp-dialog" role="dialog" aria-modal="true" aria-labelledby="whatsapp-dialog-title">
            <header className="whatsapp-dialog-header">
              <div>
                <span className="eyebrow">SECURE HANDOFF</span>
                <h2 id="whatsapp-dialog-title">Draft a WhatsApp message</h2>
              </div>
              <button type="button" className="whatsapp-close-button" aria-label="Close WhatsApp composer" onClick={() => setIsOpen(false)}>
                ×
              </button>
            </header>
            <p className="whatsapp-dialog-copy">CLIRO will open WhatsApp with your draft. Review it there and press Send yourself.</p>
            <label className="whatsapp-field">
              <span>Recipient phone number</span>
              <input
                autoFocus
                type="tel"
                inputMode="tel"
                autoComplete="tel"
                placeholder="Country code + number, e.g. +1 555 123 4567"
                value={phone}
                onChange={event => setPhone(event.target.value)}
              />
            </label>
            {phone && !isValidPhone && (
              <p className="whatsapp-validation" role="status">Enter an international number with country code (8–15 digits).</p>
            )}
            <label className="whatsapp-field">
              <span>Message</span>
              <textarea
                rows={4}
                maxLength={2000}
                placeholder="Write the message you want to send..."
                value={message}
                onChange={event => setMessage(event.target.value)}
              />
            </label>
            <div className="whatsapp-dialog-footer">
              <span>Nothing is sent until you confirm in WhatsApp.</span>
              {whatsappUrl ? (
                <a className="whatsapp-launch-button" href={whatsappUrl} target="_blank" rel="noopener noreferrer">
                  Open WhatsApp
                  <span aria-hidden="true">↗</span>
                </a>
              ) : (
                <button className="whatsapp-launch-button" type="button" disabled>
                  Open WhatsApp
                  <span aria-hidden="true">↗</span>
                </button>
              )}
            </div>
          </section>
        </div>,
        document.body
      )}
    </>
  );
}

function App() {
  const [initialConversation] = useState(loadConversationHistory);
  const [storedDisplayProfile] = useState(loadDisplayName);
  const [displayName, setDisplayName] = useState(storedDisplayProfile.name);
  const [profileNotice, setProfileNotice] = useState(storedDisplayProfile.error);
  const [isConnected, setIsConnected] = useState<boolean>(false);
  const [availableModels, setAvailableModels] = useState<string[]>([]);
  const [selectedModel, setSelectedModel] = useState<string>('');
  const [configuredModel, setConfiguredModel] = useState<string>('');
  const [selectedProvider, setSelectedProvider] = useState<'OLLAMA' | 'OPENAI'>('OLLAMA');
  const [hybridAIStatus, setHybridAIStatus] = useState<HybridAIStatus | null>(null);
  const [aiUsage, setAiUsage] = useState<AIUsage | null>(null);
  const [hybridNotice, setHybridNotice] = useState('');
  const [activeProvider, setActiveProvider] = useState('—');
  const [openaiConfigured, setOpenaiConfigured] = useState(false);
  const [memoryStatus, setMemoryStatus] = useState<PersonalMemoryStatus>({
    enabled: false,
    cloudSharing: false,
    count: 0
  });
  const [memoryRecords, setMemoryRecords] = useState<PersonalMemoryRecord[]>([]);
  const [memoryNotice, setMemoryNotice] = useState('');
  const [memoryTitle, setMemoryTitle] = useState('');
  const [memoryContent, setMemoryContent] = useState('');
  const [memoryCategory, setMemoryCategory] = useState<PersonalMemoryRecord['category']>('general_context');
  const [editingMemoryId, setEditingMemoryId] = useState('');
  const [imageGenerationConfigured, setImageGenerationConfigured] = useState(false);
  const [imageGenerationProvider, setImageGenerationProvider] = useState('Unavailable');
  const [activityEvents, setActivityEvents] = useState<ActivityEvent[]>([]);
  const [activeExecutionId, setActiveExecutionId] = useState('');
  const [activeRunExecutionId, setActiveRunExecutionId] = useState('');
  const [connectionKnown, setConnectionKnown] = useState(false);
  const [backendOnline, setBackendOnline] = useState<boolean | null>(null);
  const [systemStatus, setSystemStatus] = useState<SystemStatus | null>(null);
  const [extendedSystemDetails, setExtendedSystemDetails] = useState<ExtendedSystemDetails | null>(null);
  const [telemetryHistory, setTelemetryHistory] = useState<TelemetrySample[]>([]);
  const [messages, setMessages] = useState<Message[]>(() => initialConversation.messages.map(message => ({
    role: message.role === 'user' ? 'user' : 'cliro',
    content: message.content,
    createdAt: message.createdAt,
    kind: message.role === 'assistant' ? 'response' : undefined
  })));
  const [chatStorageWarning, setChatStorageWarning] = useState(initialConversation.error ?? '');
  const [messageFeedback, setMessageFeedback] = useState<Record<string, 'like' | 'dislike'>>({});
  const [responseActionNotice, setResponseActionNotice] = useState<{ id: string; text: string } | null>(null);
  const [copiedResponseId, setCopiedResponseId] = useState('');
  const [input, setInput] = useState('');
  const [attachedFile, setAttachedFile] = useState<ChatAttachment | null>(null);
  const [pendingActionApproval, setPendingActionApproval] = useState<PendingActionApproval | null>(null);
  const [agentState, setAgentState] = useState<'idle' | 'listening' | 'thinking' | 'vision' | 'executing' | 'success' | 'error'>('idle');
  const [speechPlaybackState, setSpeechPlaybackState] = useState<SpeechPlaybackState>('IDLE');
  const [speechPulse, setSpeechPulse] = useState(0);
  const [mouthOpen, setMouthOpen] = useState(0);
  const [activeView, setActiveView] = useState<ActiveView>('command-center');
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [experiencePreferences, setExperiencePreferences] = useState<ExperiencePreferences>(loadExperiencePreferences);
  const [experiencePreferencesNotice, setExperiencePreferencesNotice] = useState('');
  const [systemReducedMotion, setSystemReducedMotion] = useState(() =>
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  );
  const [projects, setProjects] = useState<UserProject[]>([]);
  const [projectsLoaded, setProjectsLoaded] = useState(false);
  const [selectedProjectId, setSelectedProjectId] = useState('');
  const [projectSnapshot, setProjectSnapshot] = useState<ProjectSnapshot | null>(null);
  const [projectPanel, setProjectPanel] = useState<'create' | 'open' | null>(null);
  const [projectNameInput, setProjectNameInput] = useState('');
  const [projectFolderInput, setProjectFolderInput] = useState('');
  const projectFolderManuallyEdited = useRef(false);
  const [projectDescriptionInput, setProjectDescriptionInput] = useState('');
  const [projectPathInput, setProjectPathInput] = useState('');
  const [projectTemplateInput, setProjectTemplateInput] = useState<ProjectTemplate>('basic');
  const [projectBusy, setProjectBusy] = useState(false);
  const [projectGenerationStage, setProjectGenerationStage] = useState('');
  const [projectNotice, setProjectNotice] = useState('');
  const [projectFilePath, setProjectFilePath] = useState('');
  const [projectFileContent, setProjectFileContent] = useState('');
  const [projectQuestion, setProjectQuestion] = useState('');
  const [projectAnswer, setProjectAnswer] = useState('');
  const [projectAnalysis, setProjectAnalysis] = useState<CodeAnalysisResult | null>(null);
  const [projectAnalysisAt, setProjectAnalysisAt] = useState('');
  const [visionUiStatus, setVisionUiStatus] = useState<VisionUiStatus>({
    cameraState: 'OFF',
    handTrackingState: 'OFF',
    voiceEnabled: false,
    voiceError: ''
  });
  const [avatarHeadRotation, setAvatarHeadRotation] = useState<HeadRotation | null>(null);
  const [speechPreferences, setSpeechPreferences] = useState<SpeechPreferences>(loadSpeechPreferences);
  const voiceControlsRef = useRef<VoiceControls | null>(null);
  const [speechVoices, setSpeechVoices] = useState<SpeechSynthesisVoice[]>([]);
  const [chromeBridgeStatus, setChromeBridgeStatus] = useState<ChromeBridgeStatus>({
    connected: false,
    chromeWindowAvailable: false,
    eligibleTabCount: 0
  });
  const speechAvailable = typeof window !== 'undefined' &&
    'speechSynthesis' in window &&
    typeof SpeechSynthesisUtterance !== 'undefined';
  const speechQueueRef = useRef<LocalSpeechQueue | null>(null);
  const speechVoiceRef = useRef<SpeechSynthesisVoice | null>(null);
  const speechMessageSequenceRef = useRef(0);
  const lastRepeatableResponseRef = useRef<{ content: string; id: string } | null>(null);
  const chatContainerRef = useRef<HTMLDivElement>(null);
  const cancelApprovalRef = useRef<HTMLButtonElement>(null);
  const cancelledExecutionIdsRef = useRef(new Set<string>());
  const chatInputRef = useRef<HTMLInputElement>(null);
  const workspaceContentRef = useRef<HTMLElement>(null);
  const selectedProjectIdRef = useRef('');
  const [shouldAutoScroll, setShouldAutoScroll] = useState(true);
  const onVisionStatusChange = useCallback((status: VisionUiStatus) => {
    setVisionUiStatus(status);
  }, []);
  const onVoiceControlsReady = useCallback((controls: VoiceControls | null) => {
    voiceControlsRef.current = controls;
  }, []);
  const updateExperiencePreferences = (updates: Partial<ExperiencePreferences>) => {
    const updatedPreferences = { ...experiencePreferences, ...updates };
    setExperiencePreferences(updatedPreferences);
    try {
      saveExperiencePreferences(updatedPreferences);
      setExperiencePreferencesNotice('');
    } catch (error) {
      setExperiencePreferencesNotice(`Experience settings could not be saved: ${error instanceof Error ? error.message : String(error)}`);
    }
  };
  const onAgentModeChange = useCallback((mode: 'idle' | 'listening' | 'vision') => {
    setAgentState(current => current === 'executing' ? current : mode);
  }, []);
  const copyResponse = async (id: string, content: string) => {
    try {
      await navigator.clipboard.writeText(content);
      setCopiedResponseId(id);
      setResponseActionNotice({ id, text: 'Response copied to clipboard.' });
    } catch (error) {
      setResponseActionNotice({ id, text: `Could not copy response: ${error instanceof Error ? error.message : String(error)}` });
    }
  };
  const shareResponse = async (id: string, content: string) => {
    try {
      if (navigator.share) {
        await navigator.share({ text: content });
        setResponseActionNotice({ id, text: 'Share dialog opened.' });
      } else {
        await navigator.clipboard.writeText(content);
        setCopiedResponseId(id);
        setResponseActionNotice({ id, text: 'Sharing is unavailable; response copied to clipboard.' });
      }
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return;
      setResponseActionNotice({ id, text: `Could not share response: ${error instanceof Error ? error.message : String(error)}` });
    }
  };
  const refreshChromeBridgeStatus = useCallback(async () => {
    setChromeBridgeStatus(await getChromeBridgeStatus());
  }, []);
  useEffect(() => {
    if (initialConversation.error && messages.length === 0) return;
    const timeoutId = window.setTimeout(() => {
      setChatStorageWarning(saveConversationHistory(storedConversationMessages(messages)) ?? '');
    }, 250);
    return () => window.clearTimeout(timeoutId);
  }, [initialConversation.error, messages]);

  useEffect(() => {
    try {
      localStorage.setItem(SPEECH_PREFERENCES_KEY, JSON.stringify(speechPreferences));
    } catch (error) {
      console.error('Could not save speech preferences:', error);
    }
  }, [speechPreferences]);

  useEffect(() => {
    const preference = window.matchMedia('(prefers-reduced-motion: reduce)');
    const updateSystemMotion = () => setSystemReducedMotion(preference.matches);
    preference.addEventListener('change', updateSystemMotion);
    return () => preference.removeEventListener('change', updateSystemMotion);
  }, []);

  useEffect(() => {
    if (!speechAvailable) return;
    const synthesis = window.speechSynthesis;
    const refreshVoices = () => {
      const voices = synthesis.getVoices();
      setSpeechVoices(voices);
      speechVoiceRef.current = selectSpeechVoice(voices);
    };
    speechQueueRef.current = new LocalSpeechQueue(
      synthesis,
      text => new SpeechSynthesisUtterance(text),
      () => speechVoiceRef.current,
      setSpeechPlaybackState,
      setSpeechPulse
    );
    refreshVoices();
    synthesis.addEventListener('voiceschanged', refreshVoices);
    return () => {
      synthesis.removeEventListener('voiceschanged', refreshVoices);
      speechQueueRef.current?.stop();
      speechQueueRef.current = null;
    };
  }, [speechAvailable]);

  useEffect(() => {
    speechVoiceRef.current = selectSpeechVoice(
      speechVoices,
      speechPreferences.voiceURI,
      experiencePreferences.preferredLanguage
    );
  }, [speechVoices, speechPreferences.voiceURI, experiencePreferences.preferredLanguage]);

  useEffect(() => {
    if (speechPlaybackState !== 'SPEAKING') {
      setMouthOpen(0);
      return;
    }
    let step = 0;
    const timer = window.setInterval(() => {
      step += 1;
      const syllableWave = 0.25 + 0.52 * Math.abs(Math.sin(step * 0.85)) + 0.18 * Math.abs(Math.sin(step * 1.9));
      const combined = Math.min(1, Math.max(0.08, syllableWave * 0.72 + speechPulse * 0.28));
      setMouthOpen(combined);
    }, 90);
    return () => window.clearInterval(timer);
  }, [speechPlaybackState, speechPulse]);

  useEffect(() => {
    configureChromeTabActions({
      async authorize(action: ChromeTabOperation) {
        const response = await requestJson<{ authorizationId: string }>(
          apiUrl('/api/chrome/tab-gesture/authorize'),
          {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action })
          }
        );
        return response;
      },
      async complete(authorizationId: string, action: ChromeTabOperation, result: ChromeTabResult) {
        const response = await requestJson<{ result: ChromeTabResult }>(
          apiUrl('/api/chrome/tab-gesture/complete'),
          {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ authorizationId, action, result })
          }
        );
        return response.result;
      }
    });
    void refreshChromeBridgeStatus();
    const interval = window.setInterval(() => void refreshChromeBridgeStatus(), 5_000);
    return () => window.clearInterval(interval);
  }, [refreshChromeBridgeStatus]);

  const speakResponse = useCallback((
    text: string,
    source: ActionSource,
    id: string,
    force = false
  ) => {
    if (force || source === 'voice' || speechPreferences.enabled) {
      speechQueueRef.current?.speak(text, id, speechPreferences);
    }
  }, [speechPreferences]);

  const stopSpeech = useCallback(() => {
    speechQueueRef.current?.stop();
  }, []);

  const interruptSpeech = useCallback(() => {
    speechQueueRef.current?.interrupt();
  }, []);

  const nextSpeechMessageId = useCallback(
    () => `cliro-response-${++speechMessageSequenceRef.current}`,
    []
  );

  const appendAssistantMessage = useCallback((
    message: Omit<Message, 'createdAt' | 'role'>,
    source: ActionSource
  ) => {
    const id = nextSpeechMessageId();
    const response = historyMessage({ role: 'cliro', ...message, speechId: id });
    setMessages(previous => [...previous, response]);
    if (
      !response.isAction &&
      ['ai', 'response', 'verified', 'system', 'filesystem', 'application'].includes(response.kind || '')
    ) {
      lastRepeatableResponseRef.current = { content: response.content, id };
    }
    speakResponse(response.content, source, id);
    return response;
  }, [nextSpeechMessageId, speakResponse]);

  useEffect(() => {
    if (!activeRunExecutionId) return;
    const stream = new EventSource(apiUrl(`/api/projects/executions/${encodeURIComponent(activeRunExecutionId)}/events`));
    stream.onmessage = event => {
      try {
        const parsed = JSON.parse(event.data) as { activity?: ActivityEvent };
        if (!parsed.activity) return;
        const activity = parsed.activity;
        setActivityEvents(previous => mergeActivityEvent(previous, activity));
        if (activity.stage === 'RUNNING' && activity.status === 'FAILED') {
          appendAssistantMessage({
            content: activity.message,
            isAction: true,
            kind: 'response',
            actionState: 'failed',
            actionLabel: 'RUN PROCESS STOPPED'
          }, 'chat');
          setActiveRunExecutionId('');
          setAgentState('error');
          stream.close();
        } else if (activity.stage === 'CANCELLED') {
          setActiveRunExecutionId('');
          stream.close();
        }
      } catch (error) {
        console.error('Could not parse project execution activity:', error);
      }
    };
    stream.onerror = () => stream.close();
    return () => stream.close();
  }, [activeRunExecutionId, appendAssistantMessage]);

  const fetchModels = useCallback(async () => {
    try {
      const res = await fetch(apiUrl('/api/ai/models'), { signal: AbortSignal.timeout(7000) });
      if (!res.ok) throw new Error(`Model listing failed with status ${res.status}.`);
      const data = await res.json() as OllamaModelsResponse;
      const models = Array.isArray(data.models) ? data.models.filter(model => typeof model === 'string') : [];
      const configured = typeof data.configuredModel === 'string' ? data.configuredModel : '';
      setAvailableModels(models);
      setConfiguredModel(configured);
      setSelectedModel(current => current && models.includes(current)
        ? current
        : models.includes(configured) ? configured : models[0] || '');
    } catch {
      setAvailableModels([]);
    }
  }, []);

  const checkConnection = useCallback(async () => {
    try {
      const res = await fetch(apiUrl('/api/ai/connection'), { signal: AbortSignal.timeout(7000) });
      if (!res.ok) throw new Error(`Connection check failed with status ${res.status}.`);
      const data = await res.json();
      const connected = data.connected === true;
      setIsConnected(connected);
      setConnectionKnown(true);
      if (connected) void fetchModels();
    } catch {
      setIsConnected(false);
      setConnectionKnown(true);
    }
  }, [fetchModels]);

  const fetchSystemStatus = useCallback(async () => {
    try {
      const res = await fetch(apiUrl('/api/status'), { signal: AbortSignal.timeout(10000) });
      if (!res.ok) throw new Error(`System status request failed with status ${res.status}.`);
      const data = await res.json();
      setBackendOnline(data.status === 'online');
      if (data.system) {
        setSystemStatus(data.system);
        const cpuMatch = typeof data.system.cpu === 'string' ? data.system.cpu.match(/([0-9]+(?:\.[0-9]+)?)\s*%/) : null;
        const cpuVal = cpuMatch ? Math.min(100, Math.max(0, Number(cpuMatch[1]))) : 0;
        const ramMatch = typeof data.system.ram === 'string'
          ? data.system.ram.match(/([0-9]+(?:\.[0-9]+)?)\s*(?:[KMGT]?B)?\s*\/\s*([0-9]+(?:\.[0-9]+)?)\s*(?:[KMGT]?B)?/i)
          : null;
        const ramVal = ramMatch && Number(ramMatch[2]) > 0
          ? Math.round((Number(ramMatch[1]) / Number(ramMatch[2])) * 100)
          : 0;
        const storageMatch = typeof data.system.storage === 'string' ? data.system.storage.match(/([0-9]+(?:\.[0-9]+)?)\s*%/) : null;
        const storageVal = storageMatch ? Math.min(100, Math.max(0, Number(storageMatch[1]))) : 0;
        setTelemetryHistory(prev => [...prev.slice(-17), {
          cpu: cpuVal,
          ram: ramVal,
          storage: storageVal,
          at: new Date().toISOString()
        }]);
      }
    } catch {
      setBackendOnline(false);
    }
  }, []);

  useEffect(() => {
    void checkConnection();
    void fetchSystemStatus();
    const interval = setInterval(() => {
      void checkConnection();
      void fetchSystemStatus();
    }, 10000);
    return () => clearInterval(interval);
  }, [checkConnection, fetchSystemStatus]);

  const handleScroll = () => {
    if (!chatContainerRef.current) return;
    const { scrollTop, scrollHeight, clientHeight } = chatContainerRef.current;
    // If we are within 100px of the bottom, enable auto-scroll
    const isNearBottom = scrollHeight - scrollTop - clientHeight < 100;
    setShouldAutoScroll(isNearBottom);
  };

  const scrollToLatestMessage = () => {
    const chatContainer = chatContainerRef.current;
    if (!chatContainer) return;
    chatContainer.scrollTo({ top: chatContainer.scrollHeight, behavior: 'smooth' });
    setShouldAutoScroll(true);
  };

  useEffect(() => {
    if (pendingActionApproval) cancelApprovalRef.current?.focus();
  }, [pendingActionApproval]);

  async function fetchProviders() {
    try {
      const result = await requestJson<ProviderStatusResponse>(apiUrl('/api/ai/providers'), {
        signal: AbortSignal.timeout(7000)
      });
      setOpenaiConfigured(result.openaiConfigured === true);
      setImageGenerationConfigured(result.imageGenerationConfigured === true);
      setImageGenerationProvider(result.imageGenerationProvider || 'Unavailable');
    } catch {
      setImageGenerationConfigured(false);
      setImageGenerationProvider('Unavailable');
    }
  }

  const fetchHybridIntelligence = async () => {
    try {
      const status = await requestJson<HybridAIStatus>(apiUrl('/api/ai/intelligence'), {
        signal: AbortSignal.timeout(20000)
      });
      setHybridAIStatus(status);
      setSelectedProvider(status.preferredProvider);
      setOpenaiConfigured(status.openai.configured);
      if (status.ollama.models.includes(status.ollama.selectedModel)) {
        setSelectedModel(status.ollama.selectedModel);
      }
      try {
        const usage = await requestJson<AIUsage>(apiUrl('/api/ai/usage'), {
          signal: AbortSignal.timeout(7000)
        });
        setAiUsage(usage);
      } catch {
        setAiUsage(null);
      }
      if (status.warning) setHybridNotice(status.warning);
      else if (status.selectionWarning) setHybridNotice(status.selectionWarning);
    } catch (error) {
      setHybridNotice(error instanceof Error ? error.message : 'Advanced AI status could not be loaded.');
    }
  };

  useEffect(() => {
    void fetchProviders();
    void fetchHybridIntelligence();
  }, []);

  const fetchAIUsage = async () => {
    try {
      const usage = await requestJson<AIUsage>(apiUrl('/api/ai/usage'), {
        signal: AbortSignal.timeout(7000)
      });
      setAiUsage(usage);
    } catch {
      setAiUsage(null);
    }
  };

  const updateHybridSetting = async (
    key: 'preferredProvider' | 'automaticRouting' | 'cloudFallback' | 'projectCloudSharing' | 'selectedOllamaModel' | 'selectedOpenAIModel',
    value: string | boolean
  ) => {
    try {
      const status = await requestJson<HybridAIStatus>(apiUrl('/api/ai/intelligence'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ [key]: value })
      });
      setHybridAIStatus(status);
      setSelectedProvider(status.preferredProvider);
      if (key === 'selectedOllamaModel' && typeof value === 'string') setSelectedModel(value);
      if (status.warning) setHybridNotice(status.warning);
      else if (status.selectionWarning) setHybridNotice(status.selectionWarning);
      else setHybridNotice('Advanced AI setting saved.');
    } catch (error) {
      if (key === 'preferredProvider') setSelectedProvider(hybridAIStatus?.preferredProvider ?? 'OLLAMA');
      setHybridNotice(error instanceof Error ? error.message : 'Advanced AI setting could not be saved.');
    }
  };

  const fetchPersonalMemory = async () => {
    try {
      const status = await requestJson<PersonalMemoryStatus>(apiUrl('/api/memory/status'));
      const listed = await requestJson<{ memories: PersonalMemoryRecord[] }>(apiUrl('/api/memory'));
      setMemoryStatus(status);
      setMemoryRecords(listed.memories);
      if (status.warning) setMemoryNotice(status.warning);
    } catch (error) {
      setMemoryNotice(error instanceof Error ? error.message : 'Personal memory status could not be loaded.');
    }
  };

  useEffect(() => {
    void fetchPersonalMemory();
  }, []);

  const setPersonalMemoryEnabled = async (enabled: boolean) => {
    try {
      const status = await requestJson<PersonalMemoryStatus>(apiUrl('/api/memory/status'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ enabled })
      });
      setMemoryStatus(status);
      setMemoryNotice(enabled ? 'Personal memory enabled. Saving is still user-approved.' : 'Personal memory disabled. It will not be retrieved or updated.');
      await fetchPersonalMemory();
    } catch (error) {
      setMemoryNotice(error instanceof Error ? error.message : 'Personal memory setting could not be changed.');
    }
  };

  const setPersonalMemoryCloudSharing = async (cloudSharing: boolean) => {
    try {
      const status = await requestJson<PersonalMemoryStatus>(apiUrl('/api/memory/status'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ cloudSharing })
      });
      setMemoryStatus(status);
      setMemoryNotice(cloudSharing ? 'Cloud sharing enabled for retrieved personal memory.' : 'Cloud sharing disabled. Memory remains local.');
    } catch (error) {
      setMemoryNotice(error instanceof Error ? error.message : 'Cloud-sharing setting could not be changed.');
    }
  };

  const savePersonalMemory = async (event: FormEvent) => {
    event.preventDefault();
    if (!memoryTitle.trim() || !memoryContent.trim()) {
      setMemoryNotice('Enter both a title and memory content.');
      return;
    }
    try {
      const payload = {
        approved: true,
        category: memoryCategory,
        title: memoryTitle,
        content: memoryContent
      };
      const result = editingMemoryId
        ? await requestJson<{ memory: PersonalMemoryRecord }>(apiUrl(`/api/memory/${encodeURIComponent(editingMemoryId)}`), {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
          })
        : await requestJson<{ memory: PersonalMemoryRecord }>(apiUrl('/api/memory'), {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
          });
      setMemoryNotice(editingMemoryId ? 'Personal memory updated.' : `Saved memory: ${result.memory.title}`);
      setMemoryTitle('');
      setMemoryContent('');
      setMemoryCategory('general_context');
      setEditingMemoryId('');
      await fetchPersonalMemory();
    } catch (error) {
      setMemoryNotice(error instanceof Error ? error.message : 'Personal memory could not be saved.');
    }
  };

  const editPersonalMemory = (memory: PersonalMemoryRecord) => {
    setEditingMemoryId(memory.id);
    setMemoryCategory(memory.category);
    setMemoryTitle(memory.title);
    setMemoryContent(memory.content);
  };

  const deletePersonalMemory = async (memoryId: string) => {
    try {
      await requestJson<{ deleted: boolean }>(apiUrl(`/api/memory/${encodeURIComponent(memoryId)}`), {
        method: 'DELETE'
      });
      setMemoryNotice('Personal memory deleted.');
      await fetchPersonalMemory();
    } catch (error) {
      setMemoryNotice(error instanceof Error ? error.message : 'Personal memory could not be deleted.');
    }
  };

  const clearPersonalMemory = async () => {
    if (!window.confirm('Clear all saved personal memories? This cannot be undone.')) return;
    try {
      await requestJson<{ cleared: boolean }>(apiUrl('/api/memory'), {
        method: 'DELETE',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ confirmed: true })
      });
      setMemoryNotice('All saved personal memories cleared.');
      await fetchPersonalMemory();
    } catch (error) {
      setMemoryNotice(error instanceof Error ? error.message : 'Personal memories could not be cleared.');
    }
  };

  const handleSend = async (
    customMessage?: string,
    source: ActionSource = 'chat',
    gesture?: DetectedGesture,
    approvalDecision?: boolean,
    userMessageAlreadyShown = false,
    approvalRequestId?: string
  ): Promise<boolean> => {
    const rawSubmittedText = (customMessage ?? input).trim();
    const attachmentToSend = !customMessage ? attachedFile : null;
    if (!rawSubmittedText && !attachmentToSend) return false;

    if (speechAvailable) {
      try {
        window.speechSynthesis.resume();
      } catch {
        // Ignore browser resume errors when synthesis is idle.
      }
    }

    const wakeMatch = rawSubmittedText.match(/^(?:hey|hi|hello)\s+cliro(?:\s*[,:.!?-]?\s*(.*))?$/i);
    if (wakeMatch && !attachmentToSend) {
      const wakeCommand = (wakeMatch[1] || '').trim();
      if (!wakeCommand) {
        if (!userMessageAlreadyShown) {
          setInput('');
          setMessages(prev => [...prev, historyMessage({ role: 'user', content: rawSubmittedText })]);
        }
        const greetingReply = `I'm here, ${displayName}. How can I assist you?`;
        appendAssistantMessage({ content: greetingReply, kind: 'system' }, source === 'voice' ? 'voice' : 'chat');
        setAgentState(visionUiStatus.voiceEnabled ? 'listening' : 'idle');
        return true;
      }
    }

    const displayPromptText = rawSubmittedText || (attachmentToSend ? `Analyze attached file: ${attachmentToSend.name}` : '');
    const submittedText = attachmentToSend
      ? `${displayPromptText}\n\n[Attached local file: ${attachmentToSend.name}]\n\`\`\`\n${attachmentToSend.content}\n\`\`\``
      : wakeMatch && wakeMatch[1]?.trim()
        ? wakeMatch[1].trim()
        : displayPromptText;

    if (pendingActionApproval && approvalDecision === undefined) {
      if (!isCancellationRequest(displayPromptText)) return false;
      setMessages(prev => [...prev, historyMessage({ role: 'user', content: displayPromptText })]);
      if (pendingActionApproval.executionId) {
        void decideExecutionApproval(pendingActionApproval, false);
      } else {
        void handleSend(
          pendingActionApproval.prompt,
          pendingActionApproval.source,
          pendingActionApproval.gesture,
          false,
          true,
          pendingActionApproval.approvalRequestId
        );
      }
      return true;
    }

    if (!userMessageAlreadyShown) {
      setInput('');
      if (attachmentToSend) setAttachedFile(null);
      setMessages(prev => [...prev, historyMessage({
        role: 'user',
        content: attachmentToSend ? `${displayPromptText}\n[Attached: ${attachmentToSend.name}]` : displayPromptText
      })]);
    }

    if (isCancellationRequest(submittedText) && (activeExecutionId || activeRunExecutionId)) {
      stopSpeech();
      void stopProjectExecution(activeRunExecutionId || activeExecutionId);
      return true;
    }

    const voiceModeRequest = submittedText
      .replace(/^(?:hey\s+)?cliro\b[,:]?\s*/i, '')
      .trim()
      .toLocaleLowerCase();
    if (/^(?:please\s+)?(?:start|enable|begin)\s+(?:the\s+)?voice(?:\s+(?:mode|listening))?$|^(?:please\s+)?start\s+listening$/.test(voiceModeRequest)) {
      if (visionUiStatus.voiceEnabled) {
        appendAssistantMessage({ content: 'Voice mode is already active. Click Disable Voice to stop listening.', kind: 'system' }, source);
      } else if (voiceControlsRef.current) {
        voiceControlsRef.current.startListening();
        appendAssistantMessage({
          content: 'Voice activation was requested. Allow the browser microphone prompt if shown, then check the listening indicator before speaking.',
          kind: 'system'
        }, source);
      } else {
        appendAssistantMessage({
          content: 'Voice controls are still loading. Use the visible Enable Voice control to start listening.',
          kind: 'error'
        }, source);
      }
      return true;
    }
    if (/^(?:please\s+)?(?:stop|disable|turn off)\s+(?:the\s+)?voice(?:\s+(?:mode|listening))?$|^(?:please\s+)?stop\s+listening$/.test(voiceModeRequest)) {
      voiceControlsRef.current?.stopListening();
      stopSpeech();
      appendAssistantMessage({ content: 'Voice listening has been stopped. The microphone is off.', kind: 'system' }, 'chat');
      return true;
    }

    const voiceCommand = classifyVoiceCommand(submittedText);
    if (voiceCommand?.type === 'repeat') {
      stopSpeech();
      const lastResponse = lastRepeatableResponseRef.current;
      if (lastResponse) {
        speakResponse(lastResponse.content, source, nextSpeechMessageId(), true);
      } else {
        const message = 'There is no assistant response available to repeat yet.';
        setMessages(prev => [...prev, historyMessage({ role: 'cliro', content: message, kind: 'system' })]);
        speakResponse(message, source, nextSpeechMessageId(), true);
      }
      setAgentState('idle');
      return true;
    }

    let textToSend = submittedText;
    if (voiceCommand?.type === 'stop') {
      stopSpeech();
      if (!voiceCommand.remainingCommand) {
        setAgentState(visionUiStatus.voiceEnabled ? 'listening' : 'idle');
        return true;
      }
      textToSend = voiceCommand.remainingCommand;
    } else if (source === 'voice') {
      interruptSpeech();
    }
    const normalizedPrompt = textToSend.toLowerCase();
    const requiresApproval =
      /\bclose\b.*\bchrome\b.*\btabs?\b|\bclose\s+(?:all\s+)?tabs?\s+in\s+chrome\b|\bclose\s+(?:(?:all|open)\s+)?(?:my\s+)?(?:open\s+)?applications?\b|\bclose\s+(?:all\s+)?open\s+apps?\b/.test(normalizedPrompt) ||
      /^(?:please\s+)?(?:close|exit)\s+(?:notepad|windows notepad|notepad\.exe|calculator|windows calculator|calc|chrome|google chrome|edge|microsoft edge|vs code|vscode|code|visual studio code|explorer|file explorer|windows explorer|paint|microsoft paint|mspaint|terminal|windows terminal|command prompt|cmd|powershell|settings|task manager|this|the current|current|it|the folder|this folder|the current folder|this application|this app|the current window|this window)\b/.test(normalizedPrompt) ||
      /^press\s+(?:ctrl|control)\+v\b/.test(normalizedPrompt);
    if (requiresApproval && approvalDecision === undefined) {
      setPendingActionApproval({ prompt: textToSend, source, gesture });
      setAgentState('idle');
      return false;
    }
    setPendingActionApproval(null);
    const approvalGranted = approvalDecision === true;
    setActivityEvents([{
      stage: 'REQUEST_RECEIVED',
      status: 'QUEUED',
      message: 'Request queued for CLIRO.',
      at: new Date().toISOString()
    }]);
    setAgentState('executing');

    try {
      const res = await fetch(apiUrl('/api/ai/chat?stream=true'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          prompt: textToSend,
          model: selectedModel || configuredModel || 'qwen3:4b',
          provider: selectedProvider,
          history: conversationContext(storedConversationMessages(messages), textToSend),
          source,
          gesture,
          approvalGranted,
          approvalRequestId,
          selectedProjectId: selectedProjectIdRef.current,
          communicationStyle: experiencePreferences.assistantStyle,
          responseLanguage: experiencePreferences.preferredLanguage
        })
      });

      const displayProjectApproval = (action: {
        approvalRequestId?: string;
        approvalType?: 'DEPENDENCY_INSTALL' | 'REPAIR_FIX' | 'IMAGE_GENERATION' | 'PROJECT_MODIFICATION';
        executionId?: string;
        projectId?: string;
        projectPath?: string;
        dependencies?: string[];
        command?: string;
        repairProposal?: { filePath: string; summary: string };
        projectName?: string;
        projectTemplate?: ProjectTemplate;
        openInVSCode?: boolean;
        expiresAt?: string;
        projectPlan?: PendingActionApproval['projectPlan'];
        imagePlan?: PendingActionApproval['imagePlan'];
        modificationPlan?: PendingActionApproval['modificationPlan'];
      }) => {
        if (!action.approvalRequestId) {
          appendAssistantMessage({
            content: 'The backend requested approval but did not provide a valid approval request ID.',
            kind: 'error'
          }, source);
          setAgentState('error');
          return false;
        }
        setPendingActionApproval({
          prompt: textToSend,
          source,
          gesture,
          approvalRequestId: action.approvalRequestId,
          projectName: action.projectName,
          projectTemplate: action.projectTemplate,
          openInVSCode: action.openInVSCode,
          expiresAt: action.expiresAt,
          approvalType: action.approvalType,
          executionId: action.executionId,
          projectId: action.projectId,
          projectPath: action.projectPath,
          dependencies: action.dependencies,
          command: action.command,
          repairProposal: action.repairProposal,
          projectPlan: action.projectPlan,
          imagePlan: action.imagePlan,
          modificationPlan: action.modificationPlan
        });
        setAgentState('idle');
        return true;
      };
      
      if (!res.ok) {
        let errorMessage = `Request failed with status ${res.status}.`;
        try {
          const data = await res.json();
          if (typeof data.error === 'string' && data.error.trim()) errorMessage = data.error;
        } catch {}
        appendAssistantMessage({ content: `[ERROR] ${errorMessage}`, kind: 'error' }, source);
        setAgentState('error');
        return false;
      }

      const contentType = res.headers.get('content-type');
      if (contentType && contentType.includes('application/json')) {
         const data = await res.json();
         if (data.type === 'VERIFIED_FACT') {
             appendAssistantMessage({
               content: data.answer,
               kind: 'verified',
               factSource: data.source,
               verifiedAt: data.verifiedAt,
               cached: data.cached
             }, source);
             setAgentState('success');
         } else if (
             data.type === 'VERIFICATION_FAILED' ||
             data.type === 'VERIFICATION_UNAVAILABLE' ||
             data.type === 'CURRENT_FACT_UNAVAILABLE'
         ) {
             appendAssistantMessage({
               content: data.message ?? data.answer ?? 'Current factual information could not be verified.',
               kind: 'verification-error',
               verifiedAt: data.verifiedAt,
               cached: false
             }, source);
             setAgentState('error');
         } else if (data.type === 'AI_RESPONSE') {
             appendAssistantMessage({ content: data.answer, kind: 'ai' }, source);
             setAgentState('idle');
         } else if (data.filesystemResult?.type === 'FILESYSTEM_RESULT') {
             const filesystemResult = data.filesystemResult;
             const entries = filesystemResult.entries?.map((entry: { name: string; type: string; path: string }) =>
               `[${entry.type}] ${entry.path}`
             ) ?? [];
             const matches = filesystemResult.matches?.map((match: { path: string }) => match.path) ?? [];
             const details = [...entries, ...matches].join('\n');
             appendAssistantMessage({
               content: details ? `${filesystemResult.message}\n${details}` : filesystemResult.message,
               kind: 'filesystem'
             }, source);
             setAgentState(filesystemResult.success ? 'idle' : 'error');
         } else if (data.codeAnalysis?.type === 'CODE_ANALYSIS') {
             const analysis = data.codeAnalysis as CodeAnalysisResult;
             appendAssistantMessage({
               content: formatCodeAnalysis(analysis),
               preserveFormatting: true,
               kind: 'analysis',
               analysis
             }, source);
             setAgentState(analysis.success ? 'success' : 'error');
         } else if (data.installedApplications?.type === 'APPLICATION_LIST') {
             const applications = data.installedApplications;
             const names = applications.applications.join('\n');
             const suffix = applications.truncated ? '\n…and more registered applications were omitted.' : '';
             appendAssistantMessage({
               content: `${applications.message}\n${names}${suffix}`,
               preserveFormatting: true,
               kind: 'application'
             }, source);
             setAgentState('idle');
         } else if (data.applicationResult?.type) {
             appendAssistantMessage({
               content: data.applicationResult.message,
               kind: 'application'
             }, source);
             setAgentState(data.applicationResult.type === 'APPLICATION_NOT_FOUND' ? 'error' : 'idle');
         } else if (data.systemInfo?.type === 'SYSTEM_INFO') {
             appendAssistantMessage({ content: data.systemInfo.message, kind: 'system' }, source);
             setAgentState('idle');
         } else if (data.action?.type === 'ACTION_APPROVAL_REQUIRED') {
             displayProjectApproval(data.action);
         } else if (data.action?.type === 'ACTION_CANCELLED') {
             appendAssistantMessage({ content: data.action.message || 'Project creation cancelled. No files were created.', kind: 'system' }, source);
             setAgentState('idle');
         } else if (data.projectResult?.type || data.vsCodeResult?.type || data.executionResult?.executionId) {
             const projectResult = data.projectResult;
             const vsCodeResult = data.vsCodeResult;
             if (projectResult) {
               if (projectResult.verified === true && projectResult.projectId) {
                 selectedProjectIdRef.current = projectResult.projectId;
                 setSelectedProjectId(projectResult.projectId);
                 void refreshProjects();
               }
               appendAssistantMessage({
                 content: projectResult.message || 'Project creation returned no details.',
                 isAction: true,
                 kind: 'response',
                 actionState: projectResult.verified === true ? 'success' : 'failed',
                 actionLabel: projectResult.verified === true ? 'PROJECT VERIFIED' : 'PROJECT NOT VERIFIED'
               }, source);
             }
             if (vsCodeResult && !data.executionResult) {
               const trustRequired = vsCodeResult.workspaceTrustStatus === 'RESTRICTED';
               const trustUnavailable = vsCodeResult.workspaceTrustStatus === 'UNAVAILABLE';
               appendAssistantMessage({
                 content: [
                   vsCodeResult.message || 'VS Code returned no verification details.',
                   vsCodeResult.verified === true && vsCodeResult.workspacePath
                     ? `Workspace: ${vsCodeResult.workspacePath}`
                     : ''
                 ].filter(Boolean).join('\n'),
                 isAction: true,
                 kind: 'response',
                 actionState: vsCodeResult.verified === true ? 'success' : 'failed',
                 actionLabel: vsCodeResult.verified !== true ? 'VS CODE OPEN FAILED'
                   : trustRequired ? 'WORKSPACE TRUST REQUIRED'
                     : trustUnavailable ? 'WORKSPACE TRUST UNAVAILABLE' : 'VS CODE VERIFIED',
                 trustProjectId: trustRequired || trustUnavailable
                   ? vsCodeResult.projectId || projectResult?.projectId
                   : undefined,
                 workspaceTrustStatus: vsCodeResult.workspaceTrustStatus
               }, source);
             }
             if (data.executionResult) presentExecutionResult(data.executionResult as ProjectExecutionResult);
             else setAgentState(vsCodeResult && vsCodeResult.verified !== true ? 'error' : projectResult?.verified === true ? 'success' : 'error');
         } else if (data.action && isStructuredActionSuccess(data.action)) {
             appendAssistantMessage({
               content: data.action.message ?? 'Action completed.',
               isAction: true,
               kind: 'response',
               actionState: 'success',
               actionLabel: 'ACTION VERIFIED'
             }, source);
             setAgentState('success');
         } else if (data.action?.type) {
             const actionState = actionStateFor(data.action.type, data.action.verified);
             appendAssistantMessage({
               content: data.action.message,
               isAction: true,
               kind: 'response',
               actionState,
               actionLabel: data.action.verified === true ? 'ACTION VERIFIED' : actionLabelFor(data.action.type, data.action.message)
             }, source);
             setAgentState(actionState === 'success' ? 'success' : actionState === 'failed' ? 'error' : 'executing');
         } else {
             appendAssistantMessage({
               content: data.response ?? data.error ?? 'The backend returned an empty response.',
               kind: 'ai'
             }, source);
             setAgentState('idle');
         }
         return true;
      }

      if (!res.body) {
        appendAssistantMessage({ content: '[ERROR] The backend response stream was empty.', kind: 'error' }, source);
        setAgentState('error');
        return false;
      }
      const reader = res.body.getReader();
      const decoder = new TextDecoder('utf-8');
      
      let currentResponse = '';
      let streamFailed = false;
      let actionEventReceived = false;
      let structuredResultReceived = false;
      let streamedActionResponse: string | null = null;
      let streamErrorResponse: string | null = null;
      const streamingSpeechId = nextSpeechMessageId();
      const streamingMessage = historyMessage({
        role: 'cliro',
        content: '',
        kind: 'ai',
        speechId: streamingSpeechId
      });
      setMessages(prev => [...prev, streamingMessage]);
      let eventBuffer = '';
      let streamDone = false;
      const consumeEvent = (frame: string) => {
        const dataStr = frame
          .split(/\r?\n/)
          .filter(line => line.startsWith('data:'))
          .map(line => line.slice(5).trimStart())
          .join('\n');
        if (!dataStr) return;
        if (dataStr === '[DONE]') {
          streamDone = true;
          return;
        }
        let parsed: {
          error?: string;
          action?: {
            type?: string;
            message?: string;
            verified?: boolean;
            approvalRequestId?: string;
            approvalType?: 'DEPENDENCY_INSTALL' | 'REPAIR_FIX' | 'IMAGE_GENERATION' | 'PROJECT_MODIFICATION';
            executionId?: string;
            projectId?: string;
            projectPath?: string;
            dependencies?: string[];
            command?: string;
            repairProposal?: { filePath: string; summary: string };
            projectName?: string;
            projectTemplate?: ProjectTemplate;
            openInVSCode?: boolean;
            expiresAt?: string;
            projectPlan?: PendingActionApproval['projectPlan'];
          };
          chunk?: string;
          provider?: string;
          activity?: ActivityEvent;
          result?: {
            type?: string;
            answer?: string;
            message?: string;
            provider?: string;
            reason?: string;
            requiredConfiguration?: string[];
            verified?: boolean;
            verifiedAt?: string;
            cached?: boolean;
            source?: Message['factSource'];
            response?: string;
            action?: {
              type?: string;
              message?: string;
              verified?: boolean;
              approvalRequestId?: string;
              approvalType?: 'DEPENDENCY_INSTALL' | 'REPAIR_FIX';
              executionId?: string;
              projectId?: string;
              projectPath?: string;
              dependencies?: string[];
              command?: string;
              repairProposal?: { filePath: string; summary: string };
              projectName?: string;
              projectTemplate?: ProjectTemplate;
              openInVSCode?: boolean;
              expiresAt?: string;
              projectPlan?: PendingActionApproval['projectPlan'];
              imagePlan?: PendingActionApproval['imagePlan'];
              modificationPlan?: PendingActionApproval['modificationPlan'];
            };
            projectResult?: { type?: string; verified?: boolean; message?: string; projectId?: string };
            imageResult?: {
              type?: string;
              verified?: boolean;
              provider?: string;
              projectId?: string;
              prompt?: string;
              imagePath?: string;
              imagePaths?: string[];
              message?: string;
              images?: Array<{ path?: string; absolutePath?: string; format?: string; mimeType?: string; size?: number; verified?: boolean; error?: string }>;
            };
            projectModificationResult?: {
              verified?: boolean;
              partial?: boolean;
              changedPaths?: string[];
              verifiedPaths?: string[];
              message?: string;
            };
            projectSelection?: ProjectSelectionResult;
            vsCodeResult?: {
              type?: string;
              verified?: boolean;
              message?: string;
              application?: string;
              projectId?: string;
              projectPath?: string;
              workspacePath?: string;
              workspaceTrustStatus?: Message['workspaceTrustStatus'];
              states?: string[];
            };
            executionResult?: {
              [key: string]: unknown;
              projectSelection?: ProjectSelectionResult;
            } & ProjectExecutionResult;
            systemInfo?: { type?: string; message?: string };
            codeAnalysis?: CodeAnalysisResult;
            filesystemResult?: { type?: string; message?: string; success?: boolean };
            applicationResult?: { type?: string; message?: string };
          };
        };
        try {
          parsed = JSON.parse(dataStr);
        } catch {
          streamFailed = true;
          streamErrorResponse = 'The backend returned an invalid streaming response.';
          setMessages(prev => {
            const newMsgs = [...prev];
            const lastMessage = newMsgs[newMsgs.length - 1];
            if (lastMessage) newMsgs[newMsgs.length - 1] = { ...lastMessage, content: `[ERROR] ${streamErrorResponse}`, kind: 'error' };
            return newMsgs;
          });
          setAgentState('error');
          return;
        }
        if (parsed.activity) {
          const activity = parsed.activity;
          setActivityEvents(previous => mergeActivityEvent(previous, activity));
          if (activity.projectId && activity.actionId && [
            'DEPENDENCIES_APPROVAL_REQUIRED', 'INSTALLING_DEPENDENCIES', 'BUILDING', 'TESTING',
            'STARTING', 'DIAGNOSING', 'FIXING', 'REBUILDING'
          ].includes(activity.stage)) {
            setActiveExecutionId(activity.actionId);
          }
          if (activity.stage === 'RUN_VERIFIED' && activity.verification === true) {
            setActiveRunExecutionId(activity.actionId || '');
            setActiveExecutionId('');
          }
          if (activity.stage === 'CANCELLED') {
            setActiveRunExecutionId('');
            setActiveExecutionId('');
          }
        } else if (parsed.provider) {
          setActiveProvider(parsed.provider);
        } else if (parsed.result) {
          structuredResultReceived = true;
          setMessages(previous => previous.filter(message => message.speechId !== streamingSpeechId));
          const result = parsed.result;
          if (result.action?.type === 'ACTION_APPROVAL_REQUIRED') {
            structuredResultReceived = true;
            setMessages(previous => previous.filter(message => message.speechId !== streamingSpeechId));
            if (result.projectResult) {
              appendAssistantMessage({
                content: result.projectResult.message || 'Project creation returned no details.',
                isAction: true,
                kind: 'response',
                actionState: result.projectResult.verified === true ? 'success' : 'failed',
                actionLabel: result.projectResult.verified === true ? 'PROJECT VERIFIED' : 'PROJECT NOT VERIFIED'
              }, source);
            }
            displayProjectApproval(result.action);
          } else if (result.action?.type === 'ACTION_CANCELLED') {
            structuredResultReceived = true;
            setMessages(previous => previous.filter(message => message.speechId !== streamingSpeechId));
            appendAssistantMessage({
              content: result.action.message || 'Project creation cancelled. No files were created.',
              kind: 'system'
            }, source);
            setAgentState('idle');
          } else if (result.projectSelection) {
            selectedProjectIdRef.current = result.projectSelection.id;
            setSelectedProjectId(result.projectSelection.id);
            void refreshProjects();
            setMessages(previous => previous.filter(message => message.speechId !== streamingSpeechId));
            appendAssistantMessage({
              content: `${result.answer || `${result.projectSelection.name} is open.`}\n${result.projectSelection.fileCount} project files inspected.`,
              kind: 'filesystem'
            }, source);
            setAgentState('idle');
          } else if (result.type === 'IMAGE_GENERATION_NOT_CONFIGURED') {
            appendAssistantMessage({
              content: [
                result.message || result.answer || 'Image generation provider is not configured.',
                result.provider ? `Provider: ${result.provider}` : '',
                result.reason ? `Reason: ${result.reason}` : '',
                Array.isArray(result.requiredConfiguration) && result.requiredConfiguration.length > 0
                  ? `Required configuration: ${result.requiredConfiguration.join(', ')}`
                  : ''
              ].filter(Boolean).join('\n'),
              kind: 'system'
            }, source);
            setAgentState('idle');
          } else if (result.imageResult) {
            setMessages(previous => previous.filter(message => message.speechId !== streamingSpeechId));
            const images = Array.isArray(result.imageResult.images) ? result.imageResult.images : [];
            const verified = result.imageResult.verified === true;
            const summary = images.map((image: { path?: string; absolutePath?: string; size?: number; verified?: boolean; error?: string }) =>
              image.path
                ? `${image.verified ? 'Verified' : 'Not verified'}: ${image.absolutePath || image.path}${image.size ? ` (${image.size} bytes)` : ''}${image.error ? ` — ${image.error}` : ''}`
                : `${image.verified ? 'Generated' : 'Not verified'} image${image.size ? ` (${image.size} bytes)` : ''}${image.error ? ` — ${image.error}` : ''}`
            ).join('\n');
            const generatedProjectId = result.imageResult.projectId;
            const preview = typeof generatedProjectId === 'string'
              ? images.find((image: { path?: string; verified?: boolean }) =>
                image.verified === true && typeof image.path === 'string'
              )
              : undefined;
            appendAssistantMessage({
              content: `${verified ? (result.imageResult.message || 'Image generated successfully.') : 'Image generation completed with verification failures.'}${summary ? `\n${summary}` : ''}`,
              kind: verified ? 'filesystem' : 'error',
              ...(preview?.path && generatedProjectId ? {
                imageDataUrl: apiUrl(
                  `/api/projects/${encodeURIComponent(generatedProjectId)}/image?path=${encodeURIComponent(preview.path)}`
                )
              } : {})
            }, source);
            if (images.some((image: { path?: string }) => image.path)) void refreshProjects();
            setAgentState(verified ? 'success' : 'error');
          } else if (result.projectModificationResult) {
            setMessages(previous => previous.filter(message => message.speechId !== streamingSpeechId));
            const modification = result.projectModificationResult;
            const changedPaths = Array.isArray(modification.changedPaths) ? modification.changedPaths : [];
            appendAssistantMessage({
              content: modification.verified === true
                ? `Project files changed and verified. Build and test were not run.\n${changedPaths.join('\n')}`
                : `${modification.partial ? 'Project modification stopped partway through; changed files may remain.' : 'Project modification was not verified.'}${modification.message ? `\n${modification.message}` : ''}${changedPaths.length ? `\nChanged paths:\n${changedPaths.join('\n')}` : ''}${modification.verifiedPaths?.length ? `\nRead-back verified:\n${modification.verifiedPaths.join('\n')}` : ''}`,
              isAction: true,
              kind: modification.verified === true ? 'response' : 'error',
              actionState: modification.verified === true ? 'success' : 'failed',
              actionLabel: modification.verified === true ? 'FILES VERIFIED' : 'MODIFICATION NOT VERIFIED'
            }, source);
            void refreshProjects();
            setAgentState(modification.verified === true ? 'success' : 'error');
          } else if (
            result.type === 'IMAGE_GENERATION_CANCELLED' ||
            result.type === 'IMAGE_CAPABILITY_UNSUPPORTED' ||
            result.type === 'IMAGE_GENERATION_FAILED' ||
            result.type === 'IMAGE_GENERATION_PROVIDER_ERROR' ||
            result.type === 'IMAGE_GENERATION_INVALID_REQUEST' ||
            result.type === 'IMAGE_GENERATION_INVALID_PROVIDER_RESPONSE' ||
            result.type === 'PROJECT_MODIFICATION_UNAVAILABLE' ||
            result.type === 'PROJECT_MODIFICATION_FAILED' ||
            result.type === 'GENERATION_FAILED' ||
            result.type === 'INVALID_PLAN'
          ) {
            appendAssistantMessage({
              content: result.answer || result.message || 'The requested operation could not be completed.',
              kind: result.type === 'IMAGE_GENERATION_CANCELLED' ? 'system' : 'error'
            }, source);
            setAgentState(result.type === 'IMAGE_GENERATION_CANCELLED' ? 'idle' : 'error');
          } else if (result.projectResult || result.vsCodeResult || result.executionResult) {
            structuredResultReceived = true;
            setMessages(previous => previous.filter(message => message.speechId !== streamingSpeechId));
            const projectResult = result.projectResult;
            const vsCodeResult = result.vsCodeResult;
            if (projectResult) {
              if (projectResult.verified === true && projectResult.projectId) {
                selectedProjectIdRef.current = projectResult.projectId;
                setSelectedProjectId(projectResult.projectId);
                void refreshProjects();
              }
              appendAssistantMessage({
                content: projectResult.message || 'Project creation returned no details.',
                isAction: true,
                kind: 'response',
                actionState: projectResult.verified === true ? 'success' : 'failed',
                actionLabel: projectResult.verified === true ? 'PROJECT VERIFIED' : 'PROJECT NOT VERIFIED'
              }, source);
            }
            if (vsCodeResult && !result.executionResult) {
              appendAssistantMessage({
                content: [
                  vsCodeResult.message || 'VS Code returned no verification details.',
                  vsCodeResult.verified === true && vsCodeResult.workspacePath
                    ? `Workspace: ${vsCodeResult.workspacePath}`
                    : ''
                ].filter(Boolean).join('\n'),
                isAction: true,
                kind: 'response',
                actionState: vsCodeResult.verified === true ? 'success' : 'failed',
                actionLabel: vsCodeResult.verified === true ? 'VS CODE VERIFIED' : 'VS CODE OPEN FAILED'
              }, source);
            }
            if (result.executionResult) presentExecutionResult(result.executionResult);
            else setAgentState(vsCodeResult && vsCodeResult.verified !== true ? 'error' : projectResult?.verified === true ? 'success' : 'error');
          } else if (result.type === 'VERIFIED_FACT') {
            setActiveProvider('WEB VERIFIED');
            appendAssistantMessage({
              content: result.answer || '',
              kind: 'verified',
              factSource: result.source,
              verifiedAt: result.verifiedAt,
              cached: result.cached
            }, source);
            setAgentState('success');
          } else if (
            result.type === 'CURRENT_FACT_UNAVAILABLE' ||
            result.type === 'VERIFICATION_FAILED' ||
            result.type === 'VERIFICATION_UNAVAILABLE'
          ) {
            streamFailed = true;
            setActiveProvider('WEB VERIFIED');
            appendAssistantMessage({
              content: result.message ?? result.answer ?? 'Current factual information could not be verified.',
              kind: 'verification-error',
              verifiedAt: result.verifiedAt,
              cached: false
            }, source);
            setAgentState('error');
          } else if (result.action?.type) {
            const action = result.action;
            const actionState = actionStateFor(action.type || '', action.verified);
            actionEventReceived = true;
            streamedActionResponse = action.message || '';
            setMessages(prev => [...prev, historyMessage({
              role: 'cliro',
              content: action.message || '',
              isAction: true,
              kind: 'response',
              actionState,
              actionLabel: action.verified === true ? 'ACTION VERIFIED' : actionLabelFor(action.type || '', action.message || '')
            })]);
            setAgentState(actionState === 'success' ? 'success' : actionState === 'failed' ? 'error' : 'executing');
          } else if (result.systemInfo?.type === 'SYSTEM_INFO') {
            appendAssistantMessage({ content: result.systemInfo.message || '', kind: 'system' }, source);
            setAgentState('idle');
          } else if (result.codeAnalysis?.type === 'CODE_ANALYSIS') {
            appendAssistantMessage({
              content: formatCodeAnalysis(result.codeAnalysis),
              preserveFormatting: true,
              kind: 'analysis',
              analysis: result.codeAnalysis
            }, source);
            setAgentState(result.codeAnalysis.success ? 'success' : 'error');
          } else if (result.filesystemResult?.type === 'FILESYSTEM_RESULT') {
            appendAssistantMessage({ content: result.filesystemResult.message || '', kind: 'filesystem' }, source);
            setAgentState(result.filesystemResult.success ? 'idle' : 'error');
          } else if (result.applicationResult?.type) {
            appendAssistantMessage({ content: result.applicationResult.message || '', kind: 'application' }, source);
            setAgentState(result.applicationResult.type === 'APPLICATION_NOT_FOUND' ? 'error' : 'idle');
          } else {
            appendAssistantMessage({
              content: result.answer ?? result.response ?? result.message ?? 'The backend returned an empty response.',
              kind: result.type === 'CLARIFICATION' ? 'system' : 'ai'
            }, source);
            setAgentState('idle');
          }
        } else if (parsed.error) {
          streamFailed = true;
          const streamError = parsed.error;
          streamErrorResponse = streamError;
          setMessages(prev => {
            const newMsgs = [...prev];
            const lastMessage = newMsgs[newMsgs.length - 1];
            if (lastMessage) newMsgs[newMsgs.length - 1] = { ...lastMessage, role: 'cliro', content: `[ERROR] ${streamError}`, kind: 'error' };
            return newMsgs;
          });
          setAgentState('error');
        } else if (parsed.action?.type) {
          const action = parsed.action;
          const actionType = action.type;
          if (!actionType) return;
          if (actionType === 'ACTION_APPROVAL_REQUIRED') {
            actionEventReceived = true;
            streamedActionResponse = '';
            setMessages(previous => previous.filter(message => message.speechId !== streamingSpeechId));
            displayProjectApproval(action);
            return;
          }
          if (actionType === 'ACTION_CANCELLED') {
            actionEventReceived = true;
            streamedActionResponse = action.message || 'Project creation cancelled. No files were created.';
            setMessages(previous => previous.filter(message => message.speechId !== streamingSpeechId));
            appendAssistantMessage({ content: streamedActionResponse, kind: 'system' }, source);
            setAgentState('idle');
            return;
          }
          const actionState = actionStateFor(actionType, action.verified);
          actionEventReceived = true;
          if (actionState === 'failed') streamFailed = true;
          streamedActionResponse = action.message || '';
          setMessages(prev => {
            const newMsgs = [...prev];
            const lastMessage = newMsgs[newMsgs.length - 1];
            if (lastMessage) {
              newMsgs[newMsgs.length - 1] = {
                ...lastMessage,
                role: 'cliro',
                content: action.message || '',
                isAction: true,
                kind: 'response',
                actionState,
                actionLabel: action.verified === true ? 'ACTION VERIFIED' : actionLabelFor(actionType, action.message || '')
              };
            }
            return newMsgs;
          });
          setAgentState(actionState === 'failed' ? 'error' : actionState);
        } else if (typeof parsed.chunk === 'string') {
          setAgentState('thinking');
          currentResponse += parsed.chunk;
          setMessages(prev => {
            const newMsgs = [...prev];
            const lastMessage = newMsgs[newMsgs.length - 1];
            if (lastMessage) {
              newMsgs[newMsgs.length - 1] = {
                ...lastMessage,
                content: currentResponse,
                isAction: false
              };
            }
            return newMsgs;
          });
        }
      };

      while (true) {
        const { done, value } = await reader.read();
        if (value) eventBuffer += decoder.decode(value, { stream: true });
        const frames = eventBuffer.split(/\r?\n\r?\n/);
        eventBuffer = frames.pop() || '';
        for (const frame of frames) {
          consumeEvent(frame);
          if (streamDone) break;
        }
        if (streamDone || done) break;
      }
      eventBuffer += decoder.decode();
      if (eventBuffer.trim() && !streamDone) consumeEvent(eventBuffer);
      const finalStreamErrorResponse = streamErrorResponse;
      if (finalStreamErrorResponse) {
        speakResponse(finalStreamErrorResponse, source, streamingSpeechId);
      } else if (streamedActionResponse) {
        speakResponse(streamedActionResponse, source, streamingSpeechId);
      } else if (!streamFailed && !actionEventReceived && currentResponse.trim()) {
        lastRepeatableResponseRef.current = { content: currentResponse, id: streamingSpeechId };
        speakResponse(currentResponse, source, streamingSpeechId);
      }
      void fetchAIUsage();
      if (!streamFailed && !actionEventReceived && !structuredResultReceived) setAgentState('idle');
      return actionEventReceived || !streamFailed;
    } catch (e: any) {
      appendAssistantMessage({ content: `[ERROR] Connection failed: ${e.message}`, kind: 'error' }, source);
      setAgentState('error');
      return false;
    }
  };

  const refreshProjects = useCallback(async () => {
    try {
      const result = await requestJson<{ projects: UserProject[] }>(apiUrl('/api/projects'), {
        signal: AbortSignal.timeout(10_000)
      });
      const projectList = Array.isArray(result.projects) ? result.projects : [];
      setProjects(projectList);
      setProjectsLoaded(true);
      const targetId = projectList.some(project => project.id === selectedProjectIdRef.current)
        ? selectedProjectIdRef.current
        : projectList[0]?.id || '';
      selectedProjectIdRef.current = targetId;
      setSelectedProjectId(targetId);
      if (targetId) {
        const snapshot = await requestJson<ProjectSnapshot>(apiUrl(`/api/projects/${encodeURIComponent(targetId)}`), {
          signal: AbortSignal.timeout(20_000)
        });
        setProjectSnapshot(snapshot);
      } else {
        setProjectSnapshot(null);
      }
      setProjectNotice('');
      return projectList;
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      setProjectsLoaded(false);
      setProjectNotice(`Unable to load registered projects: ${message}`);
      return null;
    }
  }, []);

  const presentExecutionResult = (execution: ProjectExecutionResult) => {
    let allVerified = execution.status === 'COMPLETED';
    const addOutcome = (
      label: string,
      details: string,
      verified: boolean,
      trustProjectId?: string,
      workspaceTrustStatus?: Message['workspaceTrustStatus']
    ) => {
      allVerified = allVerified && verified;
      appendAssistantMessage({
        content: details,
        isAction: true,
        kind: 'response',
        actionState: verified ? 'success' : 'failed',
        actionLabel: label,
        trustProjectId,
        workspaceTrustStatus
      }, 'chat');
    };
    if (execution.buildResult) {
      const buildOutput = execution.buildResult.command?.stderr || execution.buildResult.command?.stdout;
      addOutcome(
        execution.buildResult.verified ? 'BUILD PASSED' : 'BUILD FAILED',
        `Build status: ${execution.buildResult.status}${execution.buildResult.command?.exitCode !== undefined
          ? ` · exit code ${execution.buildResult.command.exitCode}` : ''}${buildOutput ? `\n${buildOutput}` : ''}`,
        execution.buildResult.verified === true
      );
    }
    if (execution.testResult) {
      const configured = execution.testResult.status !== 'NOT_CONFIGURED';
      const testOutput = execution.testResult.command?.stderr || execution.testResult.command?.stdout;
      addOutcome(
        execution.testResult.status === 'NOT_CONFIGURED' ? 'TEST NOT CONFIGURED'
          : execution.testResult.verified ? 'TEST PASSED' : 'TEST FAILED',
        `Test status: ${execution.testResult.status}${testOutput ? `\n${testOutput}` : ''}`,
        execution.testResult.verified === true && (configured || execution.testResult.status === 'NOT_CONFIGURED')
      );
    }
    if (execution.runResult) {
      addOutcome(
        execution.runResult.verified ? 'RUNNING VERIFIED' : 'RUN FAILED',
        execution.runResult.verified && execution.runResult.url
          ? `Process ${execution.runResult.pid} returned HTTP at ${execution.runResult.url}.`
          : execution.runResult.error || `Run status: ${execution.runResult.status}`,
        execution.runResult.verified === true
      );
      if (execution.runResult.verified && execution.runResult.status === 'RUNNING') {
        setActiveRunExecutionId(execution.executionId);
      }
    }
    if (execution.vsCodeResult) {
      const trustStatus = execution.vsCodeResult.workspaceTrustStatus;
      const trustRequired = trustStatus === 'RESTRICTED';
      addOutcome(
        !execution.vsCodeResult.verified ? 'VS CODE OPEN FAILED'
          : trustRequired ? 'WORKSPACE TRUST REQUIRED'
            : trustStatus === 'UNAVAILABLE' ? 'WORKSPACE TRUST UNAVAILABLE'
              : 'VS CODE VERIFIED',
        execution.vsCodeResult.workspacePath
          ? `${execution.vsCodeResult.message || ''}\nWorkspace: ${execution.vsCodeResult.workspacePath}`.trim()
          : execution.vsCodeResult.message || 'VS Code workspace verification failed.',
        execution.vsCodeResult.verified === true,
        trustStatus === 'RESTRICTED' || trustStatus === 'UNAVAILABLE'
          ? execution.vsCodeResult.projectId || execution.projectId
          : undefined,
        trustStatus
      );
    }
    if (execution.diagnosis) {
      addOutcome(
        `DIAGNOSIS · ${execution.diagnosis.category}`,
        `${execution.diagnosis.summary}\nSuggested fix: ${execution.diagnosis.suggestedFix}`,
        false
      );
    }
    if (execution.error) addOutcome('EXECUTION FAILED', execution.error, false);
    setActiveExecutionId('');
    setAgentState(allVerified ? 'success' : 'error');
  };

  const requestProjectWorkspaceTrust = async (projectId: string, messageId: string, cancel = false) => {
    const updateTrustMessage = (updates: Partial<Message>) => {
      setMessages(previous => previous.map(message =>
        message.speechId === messageId ? { ...message, ...updates } : message
      ));
    };
    try {
      if (cancel) {
        const existing = messages.find(message => message.speechId === messageId);
        if (!existing?.trustRequestId) return;
        const response = await fetch(apiUrl(`/api/projects/${encodeURIComponent(projectId)}/vscode/trust/cancel`), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ requestId: existing.trustRequestId })
        });
        if (!response.ok) {
          const body = await response.json().catch(() => ({}));
          throw new Error(typeof body.error === 'string' ? body.error : `Trust cancellation failed with HTTP ${response.status}.`);
        }
        updateTrustMessage({
          content: 'Trust request cancelled. CLIRO did not change VS Code workspace trust.',
          workspaceTrustStatus: 'CANCELLED',
          trustRequestId: undefined
        });
        return;
      }

      updateTrustMessage({
        content: 'Opening VS Code’s native Workspace Trust controls. Confirm the trust decision in VS Code; CLIRO will only report trusted after VS Code confirms it.',
        workspaceTrustStatus: 'PENDING_USER_CONFIRMATION'
      });
      const startResponse = await fetch(apiUrl(`/api/projects/${encodeURIComponent(projectId)}/vscode/trust`), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ approve: true })
      });
      const startBody = await startResponse.json();
      if (!startResponse.ok || typeof startBody.request?.requestId !== 'string') {
        throw new Error(typeof startBody.error === 'string' ? startBody.error : `Trust request failed with HTTP ${startResponse.status}.`);
      }
      const requestId: string = startBody.request.requestId;
      updateTrustMessage({ trustRequestId: requestId });

      for (let attempt = 0; attempt < 80; attempt += 1) {
        await new Promise(resolve => window.setTimeout(resolve, 1500));
        const response = await fetch(apiUrl(`/api/projects/${encodeURIComponent(projectId)}/vscode/trust`));
        const body = await response.json();
        if (!response.ok) {
          throw new Error(typeof body.error === 'string' ? body.error : `Trust state check failed with HTTP ${response.status}.`);
        }
        if (body.trustStatus === 'TRUSTED') {
          updateTrustMessage({
            content: 'VS Code confirmed that this CLIRO project workspace is trusted.',
            workspaceTrustStatus: 'TRUSTED',
            trustRequestId: undefined,
            actionLabel: 'WORKSPACE TRUST VERIFIED'
          });
          return;
        }
        if (body.trustStatus === 'CANCELLED') {
          updateTrustMessage({
            content: 'The workspace trust request was cancelled. The project remains open in VS Code and was not trusted by CLIRO.',
            workspaceTrustStatus: 'CANCELLED',
            trustRequestId: undefined,
            actionLabel: 'TRUST REQUEST CANCELLED'
          });
          return;
        }
      }
      updateTrustMessage({
        content: 'VS Code has not confirmed trust. The project remains open; choose Trust Folder in VS Code, or cancel this request.',
        workspaceTrustStatus: 'RESTRICTED',
        actionLabel: 'WORKSPACE TRUST STILL REQUIRED'
      });
    } catch (error) {
      updateTrustMessage({
        content: error instanceof Error ? error.message : String(error),
        workspaceTrustStatus: 'UNAVAILABLE',
        trustRequestId: undefined,
        actionLabel: 'WORKSPACE TRUST UNAVAILABLE'
      });
    }
  };

  const decideExecutionApproval = async (approval: PendingActionApproval, approve: boolean) => {
    if (!approval.executionId || !approval.approvalRequestId) {
      appendAssistantMessage({ content: 'The execution approval is missing its backend-issued identifiers.', kind: 'error' }, approval.source);
      setAgentState('error');
      setPendingActionApproval(null);
      return;
    }
    setPendingActionApproval(null);
    setAgentState(approve ? 'executing' : 'idle');
    try {
      const response = await fetch(apiUrl(`/api/projects/executions/${encodeURIComponent(approval.executionId)}/approval?stream=true`), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ approvalRequestId: approval.approvalRequestId, approve })
      });
      if (!response.ok || !response.body) {
        let message = `Execution approval failed with HTTP ${response.status}.`;
        try {
          const body = await response.json();
          if (typeof body.error === 'string') message = body.error;
        } catch {}
        throw new Error(message);
      }
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let execution: ProjectExecutionResult | undefined;
      let streamError = '';
      const consume = (frame: string) => {
        const data = frame.split(/\r?\n/).filter(line => line.startsWith('data:')).map(line => line.slice(5).trimStart()).join('\n');
        if (!data || data === '[DONE]') return;
        const parsed = JSON.parse(data) as {
          activity?: ActivityEvent;
          error?: string;
          result?: { executionResult?: ProjectExecutionResult };
        };
        if (parsed.activity) {
          setActivityEvents(previous => mergeActivityEvent(previous, parsed.activity!));
          if (parsed.activity.projectId && parsed.activity.actionId && [
            'INSTALLING_DEPENDENCIES', 'BUILDING', 'TESTING', 'STARTING',
            'DIAGNOSING', 'FIXING', 'REBUILDING'
          ].includes(parsed.activity.stage)) {
            setActiveExecutionId(parsed.activity.actionId);
          }
          if (parsed.activity.stage === 'RUN_VERIFIED' && parsed.activity.verification === true) {
            setActiveRunExecutionId(approval.executionId!);
            setActiveExecutionId('');
          }
          if (parsed.activity.stage === 'CANCELLED') {
            setActiveExecutionId('');
            setActiveRunExecutionId('');
          }
          if (parsed.activity.stage === 'COMPLETED') setActiveExecutionId('');
        }
        if (parsed.error) streamError = parsed.error;
        if (parsed.result?.executionResult) execution = parsed.result.executionResult;
      };
      while (true) {
        const { done, value } = await reader.read();
        if (value) buffer += decoder.decode(value, { stream: true });
        const frames = buffer.split(/\r?\n\r?\n/);
        buffer = frames.pop() || '';
        for (const frame of frames) consume(frame);
        if (done) break;
      }
      buffer += decoder.decode();
      if (buffer.trim()) consume(buffer);
      if (streamError) throw new Error(streamError);
      if (!execution) throw new Error('The backend completed approval without returning execution state.');
      if (!approve) {
        setActiveExecutionId('');
        appendAssistantMessage({
          content: approval.approvalType === 'DEPENDENCY_INSTALL'
            ? 'Dependency installation was cancelled. No build, test, or run stages were started.'
            : 'The proposed repair was cancelled. No repair was applied.',
          kind: 'system'
        }, approval.source);
        setAgentState('idle');
      } else {
        presentExecutionResult(execution);
      }
      await refreshProjects();
    } catch (error) {
      setActiveExecutionId('');
      if (cancelledExecutionIdsRef.current.delete(approval.executionId)) {
        setAgentState('idle');
        return;
      }
      appendAssistantMessage({
        content: `[ERROR] ${error instanceof Error ? error.message : String(error)}`,
        kind: 'error'
      }, approval.source);
      setAgentState('error');
    }
  };

  const stopProjectExecution = async (executionId: string) => {
    cancelledExecutionIdsRef.current.add(executionId);
    if (cancelledExecutionIdsRef.current.size > 20) {
      const oldest = cancelledExecutionIdsRef.current.values().next().value;
      if (oldest) cancelledExecutionIdsRef.current.delete(oldest);
    }
    try {
      const result = await requestJson<{ executionResult: ProjectExecutionResult & { events?: ActivityEvent[] } }>(
        apiUrl(`/api/projects/executions/${encodeURIComponent(executionId)}/cancel`),
        { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({}) }
      );
      for (const event of result.executionResult.events || []) {
        if (event.stage === 'CANCELLED') setActivityEvents(previous => mergeActivityEvent(previous, event));
      }
      setActiveExecutionId('');
      setActiveRunExecutionId('');
      appendAssistantMessage({ content: 'CLIRO-owned project execution was stopped.', kind: 'system' }, 'chat');
      setAgentState('idle');
    } catch (error) {
      cancelledExecutionIdsRef.current.delete(executionId);
      appendAssistantMessage({
        content: `Unable to stop project execution: ${error instanceof Error ? error.message : String(error)}`,
        kind: 'error'
      }, 'chat');
      setAgentState('error');
    }
  };

  const fetchExtendedSystemDetails = useCallback(async () => {
    try {
      const details = await requestJson<ExtendedSystemDetails>(apiUrl('/api/system/details'), {
        signal: AbortSignal.timeout(10000)
      });
      setExtendedSystemDetails(details);
    } catch {
      // Fall back gracefully to basic /api/status telemetry if extended details are unavailable.
    }
  }, []);

  const navigateToView = (view: ActiveView) => {
    setActiveView(view);
    if (view === 'projects' || view === 'code-analysis' || view === 'knowledge') void refreshProjects();
    if (view === 'system') void fetchExtendedSystemDetails();
  };

  const startNewSession = () => {
    setPendingActionApproval(null);
    setMessages([]);
    setInput('');
    setAttachedFile(null);
    setChatStorageWarning(clearConversationHistory() ?? '');
    setAgentState('idle');
    setActiveView('command-center');
    window.requestAnimationFrame(() => chatInputRef.current?.focus());
  };

  const preparePrompt = (prompt: string, view: ActiveView = 'command-center') => {
    setActiveView(view);
    setInput(prompt);
    window.requestAnimationFrame(() => chatInputRef.current?.focus());
  };

  const focusVisionControl = (control: 'vision' | 'voice') => {
    setActiveView('agent');
    window.requestAnimationFrame(() => {
      const controlIndex = control === 'vision' ? 0 : 1;
      document.querySelectorAll<HTMLButtonElement>('.vision-control-button')[controlIndex]?.focus();
    });
  };

  const toggleNavigation = () => {
    if (window.matchMedia('(max-width: 680px)').matches) {
      setMobileNavOpen(open => !open);
    } else {
      setSidebarCollapsed(collapsed => !collapsed);
    }
  };

  const saveDisplayName = () => {
    const normalizedName = displayName.trim().slice(0, 40);
    if (!normalizedName) {
      setProfileNotice('Enter a display name before saving.');
      return;
    }
    try {
      localStorage.setItem(DISPLAY_NAME_KEY, normalizedName);
      setDisplayName(normalizedName);
      setProfileNotice('Display name saved on this device.');
    } catch (error) {
      setProfileNotice(`Display name could not be saved: ${error instanceof Error ? error.message : String(error)}`);
    }
  };

  const selectProject = async (projectId: string) => {
    selectedProjectIdRef.current = projectId;
    setSelectedProjectId(projectId);
    setProjectAnalysis(null);
    setProjectAnalysisAt('');
    setProjectBusy(true);
    setProjectNotice('');
    setProjectAnswer('');
    setProjectFilePath('');
    setProjectFileContent('');
    try {
      const snapshot = await requestJson<ProjectSnapshot>(apiUrl(`/api/projects/${encodeURIComponent(projectId)}`), {
        signal: AbortSignal.timeout(20_000)
      });
      setProjectSnapshot(snapshot);
      setProjectFilePath('');
      setProjectFileContent('');
    } catch (error) {
      setProjectSnapshot(null);
      setProjectNotice(error instanceof Error ? error.message : String(error));
    } finally {
      setProjectBusy(false);
    }
  };

  const openExistingProject = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setProjectBusy(true);
    setProjectNotice('');
    try {
      const snapshot = await requestJson<ProjectSnapshot>(apiUrl('/api/projects/open'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ path: projectPathInput })
      });
      setProjectSnapshot(snapshot);
      selectedProjectIdRef.current = snapshot.project.id;
      setSelectedProjectId(snapshot.project.id);
      setProjectPanel(null);
      setProjectPathInput('');
      setProjectFilePath('');
      setProjectFileContent('');
      setProjectAnalysis(null);
      setProjectAnalysisAt('');
      await refreshProjects();
      setSelectedProjectId(snapshot.project.id);
      setMessages(prev => [...prev,
        historyMessage({ role: 'user', content: `Open existing project: ${snapshot.project.path}` }),
        historyMessage({
          role: 'cliro',
          content: `Opened ${snapshot.project.name}. Scanned ${snapshot.fileCount} visible files and ${snapshot.folderCount} folders.`,
          kind: 'filesystem'
        })
      ]);
      setProjectNotice(`Opened and scanned ${snapshot.project.name}.`);
    } catch (error) {
      setProjectNotice(error instanceof Error ? error.message : String(error));
    } finally {
      setProjectBusy(false);
    }
  };

  const createProject = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setProjectBusy(true);
    setProjectNotice('');
    setProjectGenerationStage('Connecting to local Ollama…');
    try {
      const response = await fetch(apiUrl('/api/projects/create?stream=true'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        signal: AbortSignal.timeout(15 * 60 * 1000),
        body: JSON.stringify({
          name: projectNameInput,
          folderName: projectFolderInput,
          template: projectTemplateInput,
          language: projectTemplateInput,
          description: projectDescriptionInput,
          generateWithAi: true,
          confirmed: true
        })
      });
      if (!response.ok) {
        const data = await response.json().catch(() => undefined) as { error?: string } | undefined;
        throw new Error(data?.error || `Project generation failed with HTTP ${response.status}.`);
      }
      if (!response.body) throw new Error('Project generation returned no progress stream.');
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      const generatedResult: { snapshot?: ProjectSnapshot & {
        activityEvents?: ActivityEvent[];
        generationNotice?: string;
      } } = {};
      const consumeLine = (line: string) => {
        if (!line.startsWith('data: ')) return;
        const data = line.slice(6).trim();
        if (!data || data === '[DONE]') return;
        const event = JSON.parse(data) as {
          progress?: { stage?: string; message?: string; file?: { path?: string } };
          result?: ProjectSnapshot & { activityEvents?: ActivityEvent[]; generationNotice?: string };
          error?: string;
        };
        if (event.progress) {
          const currentFile = event.progress.file?.path;
          setProjectGenerationStage([
            event.progress.stage?.replaceAll('_', ' ') || 'Generating project',
            event.progress.message,
            currentFile
          ].filter(Boolean).join(' · '));
        }
        if (event.error) throw new Error(event.error);
        if (event.result) generatedResult.snapshot = event.result;
      };
      while (true) {
        const { value, done } = await reader.read();
        buffer += decoder.decode(value, { stream: !done });
        const lines = buffer.split(/\r?\n/);
        buffer = lines.pop() || '';
        for (const line of lines) consumeLine(line);
        if (done) break;
      }
      if (buffer) consumeLine(buffer);
      if (!generatedResult.snapshot) throw new Error('Project generation ended without a verified project result.');
      const generatedSnapshot = generatedResult.snapshot;
      setProjectGenerationStage(`Completed · ${generatedSnapshot.generation?.filesPopulated.length || generatedSnapshot.fileCount} populated file(s)`);
      if (generatedSnapshot.activityEvents) setActivityEvents(generatedSnapshot.activityEvents);
      setProjectSnapshot(generatedSnapshot);
      selectedProjectIdRef.current = generatedSnapshot.project.id;
      setSelectedProjectId(generatedSnapshot.project.id);
      setProjectPanel(null);
      setProjectNameInput('');
      setProjectFolderInput('');
      projectFolderManuallyEdited.current = false;
      setProjectDescriptionInput('');
      setProjectPathInput('');
      setProjectTemplateInput('basic');
      setProjectFilePath('');
      setProjectFileContent('');
      setProjectAnalysis(null);
      setProjectAnalysisAt('');
      await refreshProjects();
      setSelectedProjectId(generatedSnapshot.project.id);
      setMessages(prev => [...prev,
        historyMessage({ role: 'user', content: `Create project ${generatedSnapshot.project.name}` }),
        historyMessage({
          role: 'cliro',
          content: [
            `Created ${generatedSnapshot.project.name} at ${generatedSnapshot.project.path}. The directory exists and its initial scan found ${generatedSnapshot.fileCount} visible files.`,
            generatedSnapshot.generationNotice
          ].filter(Boolean).join('\n'),
          kind: 'filesystem'
        })
      ]);
      setProjectNotice([
        `Created and verified ${generatedSnapshot.project.name}.`,
        generatedSnapshot.generationNotice
      ].filter(Boolean).join(' '));
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      setProjectGenerationStage(`Failed · ${message}`);
      setProjectNotice(message);
    } finally {
      setProjectBusy(false);
    }
  };

  const openProjectLocation = async (action: 'open-folder' | 'open-vscode') => {
    if (!projectSnapshot) return;
    setProjectBusy(true);
    setProjectNotice('');
    try {
      const result = await requestJson<{ verified: boolean; message: string }>(
        apiUrl(`/api/projects/${encodeURIComponent(projectSnapshot.project.id)}/${action}`),
        { method: 'POST' }
      );
      if (!result.verified) throw new Error(result.message || 'The project location could not be opened.');
      setProjectNotice(result.message);
    } catch (error) {
      setProjectNotice(error instanceof Error ? error.message : String(error));
    } finally {
      setProjectBusy(false);
    }
  };

  const refreshProjectSnapshot = async () => {
    if (!selectedProjectId) return;
    setProjectBusy(true);
    setProjectNotice('');
    try {
      const snapshot = await requestJson<ProjectSnapshot>(apiUrl(`/api/projects/${encodeURIComponent(selectedProjectId)}`), {
        signal: AbortSignal.timeout(20_000)
      });
      setProjectSnapshot(snapshot);
      setMessages(prev => [...prev,
        historyMessage({ role: 'user', content: `Refresh project scan: ${snapshot.project.name}` }),
        historyMessage({
          role: 'cliro',
          content: `Scan completed at ${new Date(snapshot.scannedAt).toLocaleString()}: ${snapshot.fileCount} visible files, ${snapshot.folderCount} folders.`,
          kind: 'filesystem'
        })
      ]);
      setProjectNotice(`Project scan refreshed at ${new Date(snapshot.scannedAt).toLocaleTimeString()}.`);
    } catch (error) {
      setProjectNotice(error instanceof Error ? error.message : String(error));
    } finally {
      setProjectBusy(false);
    }
  };

  const runProjectAnalysis = async (filePath?: string) => {
    if (!selectedProjectId) return;
    setProjectBusy(true);
    setProjectNotice('');
    try {
      const endpoint = filePath ? 'analyze-file' : 'analyze';
      const result = await requestJson<{ analysis: CodeAnalysisResult }>(
        apiUrl(`/api/projects/${encodeURIComponent(selectedProjectId)}/${endpoint}`),
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(filePath ? { path: filePath } : {})
        }
      );
      setProjectAnalysis(result.analysis);
      setProjectAnalysisAt(new Date().toISOString());
      const prompt = filePath ? `Analyze file ${filePath} in ${result.analysis.project}` : `Analyze project ${result.analysis.project}`;
      setMessages(prev => [...prev,
        historyMessage({ role: 'user', content: prompt }),
        historyMessage({
          role: 'cliro',
          content: formatCodeAnalysis(result.analysis),
          preserveFormatting: true,
          kind: 'analysis',
          analysis: result.analysis
        })
      ]);
      setProjectNotice(result.analysis.message);
      setAgentState(result.analysis.success ? 'success' : 'error');
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      setProjectNotice(`Analysis failed: ${message}`);
      setAgentState('error');
    } finally {
      setProjectBusy(false);
    }
  };

  const viewProjectFile = async (filePath: string) => {
    if (!selectedProjectId) return;
    setProjectBusy(true);
    setProjectNotice('');
    try {
      const result = await requestJson<{ path: string; content: string }>(
        apiUrl(`/api/projects/${encodeURIComponent(selectedProjectId)}/file?path=${encodeURIComponent(filePath)}`),
        { signal: AbortSignal.timeout(10_000) }
      );
      setProjectFilePath(result.path);
      setProjectFileContent(result.content);
      setMessages(prev => [...prev,
        historyMessage({ role: 'user', content: `View project file: ${result.path}` }),
        historyMessage({ role: 'cliro', content: `Displayed ${result.path} in the read-only project viewer.`, kind: 'filesystem' })
      ]);
    } catch (error) {
      setProjectNotice(error instanceof Error ? error.message : String(error));
      setProjectFilePath('');
      setProjectFileContent('');
    } finally {
      setProjectBusy(false);
    }
  };

  const askAboutProject = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedProjectId || !projectQuestion.trim()) return;
    const question = projectQuestion.trim();
    setProjectBusy(true);
    setProjectNotice('');
    setProjectAnswer('');
    setMessages(prev => [...prev, historyMessage({ role: 'user', content: question })]);
    try {
      const result = await requestJson<{ project: { name: string }; answer: string }>(
        apiUrl(`/api/projects/${encodeURIComponent(selectedProjectId)}/ask`),
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ question, model: selectedModel || configuredModel })
        }
      );
      setProjectAnswer(result.answer);
      appendAssistantMessage({ content: result.answer, kind: 'ai' }, 'chat');
      setProjectQuestion('');
      setAgentState('idle');
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      setProjectNotice(`Project question failed: ${message}`);
      setMessages(prev => [...prev, historyMessage({ role: 'cliro', content: `[ERROR] ${message}`, kind: 'error' })]);
      setAgentState('error');
    } finally {
      setProjectBusy(false);
    }
  };

  const onGestureAction = async (action: GestureAction, approved = false): Promise<string> => {
    if (action === 'STOP_SPEECH') {
      stopSpeech();
      return 'SPEECH STOPPED';
    }
    if (action === 'OPEN_AI_WORKSPACE') {
      navigateToView('agent');
      return 'AI WORKSPACE OPENED';
    }
    if (action === 'OPEN_ANTIGRAVITY' ||
        action === 'VOLUME_UP' || action === 'VOLUME_DOWN' ||
        action === 'MINIMIZE_WINDOWS' || action === 'LOCK_SCREEN') {
      const result = await requestJson<{ type: string; verified?: boolean; message?: string }>(
        apiUrl('/api/gesture/action'),
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ action, approved })
        }
      );
      const expectedSuccessType = action === 'OPEN_ANTIGRAVITY' ? 'APPLICATION_OPENED' : 'ACTION_SUCCESS';
      if (result.type !== expectedSuccessType || result.verified !== true) {
        throw new Error(result.message || `The ${action.replaceAll('_', ' ').toLowerCase()} action was not verified.`);
      }
      return result.message || `${action.replaceAll('_', ' ')} completed`;
    }
    if (action === 'OPEN_VSCODE') {
      const submitted = await handleSend('Open VS Code', 'gesture');
      return submitted ? 'OPEN VS CODE REQUESTED' : 'OPEN VS CODE REQUEST NOT SENT';
    }
    const chromeOperation = runChromeTabGesture(action);
    if (chromeOperation) {
      const result = await chromeOperation;
      const updatedStatus = await getChromeBridgeStatus();
      setChromeBridgeStatus(updatedStatus);
      const isVerifiedSuccess = result.type === 'ACTION_SUCCESS' && result.verified;
      const actionTitle = action === 'CLOSE_CHROME_TAB'
        ? 'Tab closed'
        : action === 'NEXT_CHROME_TAB' ? 'Next tab' : 'Previous tab';
      const content = isVerifiedSuccess
        ? `Chrome: ${actionTitle}`
        : result.type === 'ACTION_UNAVAILABLE' && !updatedStatus.connected
          ? `Chrome: Bridge unavailable — ${result.message}`
          : result.type === 'ACTION_UNAVAILABLE'
            ? `Chrome: Action unavailable — ${result.message}`
            : `Chrome: Verification failed — ${result.message}`;
      appendAssistantMessage({
        content,
        kind: 'system',
        isAction: true,
        actionState: isVerifiedSuccess ? 'success' : 'failed',
        actionLabel: isVerifiedSuccess ? `CHROME · ${actionTitle.toUpperCase()}` : 'CHROME ACTION NOT VERIFIED'
      }, 'gesture');
      return content.toUpperCase();
    }
    if (action === 'TOGGLE_VOICE_OUTPUT') {
      setSpeechPreferences(current => ({ ...current, enabled: !current.enabled }));
      return `VOICE OUTPUT ${speechPreferences.enabled ? 'DISABLED FOR TYPED RESPONSES' : 'ENABLED FOR TYPED RESPONSES'}`;
    }
    if (action === 'SELECT') {
      if (activeView === 'agent' || activeView === 'command-center') chatInputRef.current?.focus();
      else workspaceContentRef.current?.focus();
      return 'ACTIVE CLIRO VIEW FOCUSED';
    }
    if (action === 'CANCEL' || action === 'APPROVE') {
      if (!pendingActionApproval) {
        if (action === 'APPROVE') {
          stopSpeech();
          return 'SPEECH STOPPED';
        }
        return 'NONE';
      }
      if (action === 'CANCEL') {
        setPendingActionApproval(null);
        setMessages(prev => [...prev, historyMessage({
          role: 'cliro',
          content: 'Permission request cancelled by gesture. No system action was run.',
          kind: 'system'
        })]);
        setAgentState('idle');
        return 'PERMISSION REQUEST CANCELLED';
      }
      const approval = pendingActionApproval;
      const completed = await handleSend(approval.prompt, approval.source, 'THUMBS_UP', true, true);
      return completed ? 'APPROVAL SENT' : 'APPROVAL NOT COMPLETED';
    }
    return 'NONE';
  };

  const getRamPercentage = (ramString: string) => {
    if (!ramString) return 0;
    const parts = ramString.match(/([0-9]+(?:\.[0-9]+)?)\s*(?:[KMGT]?B)?\s*\/\s*([0-9]+(?:\.[0-9]+)?)\s*(?:[KMGT]?B)?/i);
    if (parts && parts.length === 3) {
      const used = parseFloat(parts[1]);
      const total = parseFloat(parts[2]);
      if (total > 0) return Math.round((used / total) * 100);
    }
    return 0;
  };

  const getStatusPercentage = (value: string | undefined) => {
    const match = value?.match(/([0-9]+(?:\.[0-9]+)?)\s*%/);
    return match ? Math.min(100, Math.max(0, Number(match[1]))) : null;
  };
  const ramPercentage = systemStatus ? getRamPercentage(systemStatus.ram) : null;
  const cpuPercentage = getStatusPercentage(systemStatus?.cpu);
  const storagePercentage = getStatusPercentage(systemStatus?.storage);
  const batteryPercentage = systemStatus?.battery?.hasBattery ? systemStatus.battery.percent : null;
  const activeViewTitle: Record<ActiveView, string> = {
    'command-center': 'CLIRO 2060 · AI COMMAND CENTER',
    agent: 'AI Agent',
    system: 'System',
    history: 'History',
    projects: 'Projects',
    'code-analysis': 'Code Analysis',
    knowledge: 'Knowledge Hub',
    'personal-manager': 'Personal Manager',
    'smart-pc': 'Smart PC',
    settings: 'Settings'
  };
  const isAgentView = activeView === 'agent' || activeView === 'command-center';
  const avatarState = speechPlaybackState === 'SPEAKING'
    ? 'speaking'
    : agentState === 'error'
      ? 'error'
      : visionUiStatus.voiceError
        ? 'error'
      : agentState === 'success'
        ? 'success'
        : agentState === 'executing'
          ? 'executing'
          : agentState === 'thinking'
            ? 'thinking'
            : agentState === 'listening' || visionUiStatus.voiceEnabled
              ? 'listening'
              : 'idle';

  const handleRegenerate = (messageIndex: number) => {
    for (let idx = messageIndex - 1; idx >= 0; idx -= 1) {
      if (messages[idx].role === 'user' && messages[idx].content.trim()) {
        void handleSend(messages[idx].content, 'chat');
        return;
      }
    }
  };

  const handleToggleVoiceControl = () => {
    voiceControlsRef.current?.toggleListening();
  };

  const handleAttachFile = (file: File) => {
    const reader = new FileReader();
    reader.onload = () => {
      const text = typeof reader.result === 'string' ? reader.result.slice(0, 12_000) : '';
      if (!text.trim()) {
        setChatStorageWarning(`Attached file "${file.name}" is empty or unreadable as text.`);
        return;
      }
      setAttachedFile({ name: file.name, size: file.size, content: text });
      setChatStorageWarning('');
    };
    reader.onerror = () => {
      setChatStorageWarning(`Could not read "${file.name}". Only local UTF-8 text and code files are supported.`);
    };
    reader.readAsText(file);
  };

  const handleSpeakMessage = (content: string) => {
    if (!speechAvailable) return;
    try {
      window.speechSynthesis.resume();
    } catch {
      // Ignore browser resume errors when synthesis is idle.
    }
    speakResponse(content, 'chat', nextSpeechMessageId(), true);
  };

  const selectedProjectName = projects.find(p => p.id === selectedProjectId)?.name;

  const chatConsoleElement = (
    <ChatConsole
      activeView={activeView}
      displayName={displayName}
      messages={messages}
      input={input}
      agentState={agentState}
      voiceEnabled={visionUiStatus.voiceEnabled}
      isSpeaking={speechPlaybackState === 'SPEAKING'}
      speechAvailable={speechAvailable}
      selectedProvider={selectedProvider}
      selectedProjectName={selectedProjectName}
      attachment={attachedFile}
      hasPendingApproval={pendingActionApproval !== null}
      shouldAutoScroll={shouldAutoScroll}
      chatStorageWarning={chatStorageWarning}
      copiedResponseId={copiedResponseId}
      messageFeedback={messageFeedback}
      responseActionNotice={responseActionNotice}
      chatContainerRef={chatContainerRef}
      chatInputRef={chatInputRef}
      whatsappButton={<WhatsAppComposer />}
      renderCodeAnalysis={(analysis) => <CodeAnalysisCard result={analysis as CodeAnalysisResult} />}
      responseLabelFor={responseLabelFor}
      onSetActiveView={navigateToView}
      onInputChange={setInput}
      onAttachFile={handleAttachFile}
      onClearAttachment={() => setAttachedFile(null)}
      onSend={customMessage => void handleSend(customMessage)}
      onNewChat={startNewSession}
      onClearChat={() => {
        setPendingActionApproval(null);
        setMessages([]);
        setAttachedFile(null);
        setChatStorageWarning(clearConversationHistory() ?? '');
        setAgentState('idle');
      }}
      onToggleVoice={handleToggleVoiceControl}
      onSpeakMessage={handleSpeakMessage}
      onStopSpeech={stopSpeech}
      onFocusVision={() => focusVisionControl('vision')}
      onScroll={handleScroll}
      onScrollToBottom={scrollToLatestMessage}
      onFeedback={(createdAt, value) => setMessageFeedback(current => {
        const next = { ...current };
        if (next[createdAt] === value) delete next[createdAt];
        else next[createdAt] = value;
        return next;
      })}
      onCopy={(id, content) => void copyResponse(id, content)}
      onRegenerate={handleRegenerate}
      onShare={(id, content) => void shareResponse(id, content)}
      renderTrustControls={(msg) => (
        msg.trustProjectId && msg.speechId ? (
          <div className="trust-action-controls">
            {msg.workspaceTrustStatus === 'PENDING_USER_CONFIRMATION' ? (
              msg.trustRequestId && (
                <button
                  type="button"
                  className="action-pill"
                  onClick={() => void requestProjectWorkspaceTrust(msg.trustProjectId!, msg.speechId!, true)}
                >
                  Cancel trust request
                </button>
              )
            ) : msg.workspaceTrustStatus === 'RESTRICTED' ? (
              <button
                type="button"
                className="action-pill"
                onClick={() => void requestProjectWorkspaceTrust(msg.trustProjectId!, msg.speechId!)}
              >
                Trust this CLIRO project
              </button>
            ) : null}
          </div>
        ) : null
      )}
      onFullscreenError={setChatStorageWarning}
    />
  );

  return (
    <div
      className={`app-container app-shell ${sidebarCollapsed ? 'navigation-collapsed' : ''}`}
      data-state={speechPlaybackState === 'SPEAKING' ? 'speaking' : agentState}
      data-theme={experiencePreferences.theme}
      data-density={experiencePreferences.density}
      data-motion={experiencePreferences.motion === 'reduced' || (experiencePreferences.motion === 'system' && systemReducedMotion) ? 'reduced' : 'full'}
      data-animations={experiencePreferences.animationsEnabled ? 'enabled' : 'disabled'}
    >
      <CommandTopNavigation
        backendOnline={backendOnline}
        ollamaOnline={isConnected}
        ollamaKnown={connectionKnown}
        modelStatus={`${selectedProvider} · ${selectedModel || configuredModel || (connectionKnown ? 'No model detected' : 'Checking')}`}
        displayName={displayName}
        navigationExpanded={window.matchMedia('(max-width: 680px)').matches ? mobileNavOpen : !sidebarCollapsed}
        notificationCount={(pendingActionApproval ? 1 : 0) + activityEvents.length}
        recentEvents={activityEvents}
        hasPendingApproval={pendingActionApproval !== null}
        voiceOutputEnabled={speechPreferences.enabled}
        isSpeaking={speechPlaybackState === 'SPEAKING'}
        onToggleVoiceOutput={() => setSpeechPreferences(current => ({ ...current, enabled: !current.enabled }))}
        onStopSpeech={stopSpeech}
        onToggleNavigation={toggleNavigation}
        onOpenActivity={() => navigateToView('history')}
        onOpenSettings={() => navigateToView('settings')}
      />
      <CommandNavigation
        activeView={activeView}
        backendOnline={backendOnline}
        ollamaConnected={isConnected}
        chromeConnected={chromeBridgeStatus.connected}
        activityEvents={activityEvents}
        collapsed={sidebarCollapsed}
        mobileOpen={mobileNavOpen}
        onNavigate={navigateToView}
        onFocusControl={focusVisionControl}
        onNewSession={startNewSession}
        onCloseMobile={() => setMobileNavOpen(false)}
      />
      {mobileNavOpen && <button type="button" className="mobile-navigation-scrim" aria-label="Close navigation" onClick={() => setMobileNavOpen(false)} />}

      {/* CENTER STAGE */}
      <main className="center-stage">
        <div className={`vision-voice-drawer ${activeView === 'command-center' && visionUiStatus.cameraState === 'OFF' && !visionUiStatus.voiceEnabled ? 'compact-on-bridge' : ''}`}>
          <Suspense fallback={<div className="vision-control-loading" role="status">Loading voice and vision controls…</div>}>
            <VisionVoiceControls
              onVoiceActivity={interruptSpeech}
              onVoiceCommand={transcript => {
                return handleSend(transcript, 'voice');
              }}
              onGestureAction={onGestureAction}
              onHeadRotation={setAvatarHeadRotation}
              onStatusChange={onVisionStatusChange}
              onAgentMode={onAgentModeChange}
              assistantState={avatarState}
              preferredLanguage={experiencePreferences.preferredLanguage}
              onPreferredLanguageChange={(preferredLanguage: InteractionLanguage) => updateExperiencePreferences({ preferredLanguage })}
              onVoiceControlsReady={onVoiceControlsReady}
            />
          </Suspense>
        </div>

        <div className={`workspace-viewport ${isAgentView ? 'chat-workspace' : 'page-workspace'} ${activeView === 'command-center' ? 'dashboard-workspace' : ''}`}>
          {activeView !== 'command-center' && <HolographicGlobe headRotation={avatarHeadRotation} />}
        {activeView === 'command-center' ? (
          <CommandCenter
            displayName={displayName}
            avatarState={avatarState}
            mouthOpen={mouthOpen}
            headRotation={avatarHeadRotation}
            chatConsole={chatConsoleElement}
          />
        ) : isAgentView ? (
          <>
            <section className="agent-overview" aria-label="CLIRO AI Agent capabilities">
              <header>
                <span className="eyebrow">LOCAL AI COMPUTER AGENT</span>
                <h2>What CLIRO can do</h2>
                <p>Local AI, live device details, project inspection, and bounded computer actions in one workspace.</p>
              </header>
              <div className="agent-capabilities">
                <section>
                  <ul>
                    <li>Understand natural-language commands.</li>
                    <li>Chat using your configured local Ollama model.</li>
                    <li>Answer general questions and explain concepts.</li>
                    <li>Current facts that need web verification are reported as unavailable rather than guessed.</li>
                    <li>Read live system information.</li>
                    <li>Open and inspect user-selected local projects.</li>
                  </ul>
                </section>
                <section>
                  <div className="agent-example-list">
                    <ul>
                      <li>Inspect project structure and check Python files for syntax issues.</li>
                      <li>Launch supported allowlisted applications.</li>
                      <li>Use camera-based hand gestures for CLIRO UI controls.</li>
                      <li>Use browser speech recognition when enabled.</li>
                      <li>Keep interaction history for this session.</li>
                    </ul>
                  </div>
                </section>
              </div>
              <section className="agent-quick-prompts" aria-label="Quick examples">
                <span>QUICK EXAMPLES</span>
                <div className="agent-example-list">
                  {['Show my CPU usage', 'Show running processes', 'Show network status', 'Open Notepad', 'Open Settings', 'Check my code'].map(example => (
                    <button type="button" key={example} className="action-pill" onClick={() => void handleSend(example)}>
                      {example}
                    </button>
                  ))}
                </div>
              </section>
              <details className="agent-recent-activity">
                <summary>HISTORY · {messages.length} MESSAGES</summary>
                <p>Earlier questions and answers are stored in the History view.</p>
                <button type="button" className="action-pill" onClick={() => setActiveView('history')}>OPEN HISTORY</button>
              </details>
            </section>
            {chatConsoleElement}
          </>
        ) : (
          <section className="workspace-view" aria-labelledby="workspace-view-title" ref={workspaceContentRef} tabIndex={-1}>
            <header className="workspace-view-heading">
              <span className="eyebrow">CLIRO / WORKSPACE</span>
              <h2 id="workspace-view-title">{activeViewTitle[activeView]}</h2>
            </header>
            {activeView === 'system' && (
              <div className="system-monitor-suite">
                <div className="system-monitor-actions">
                  <button type="button" className="workspace-action" onClick={() => void fetchExtendedSystemDetails()}>
                    REFRESH PYTHON TELEMETRY
                  </button>
                </div>
                <div className="workspace-metric-grid">
                  <article className="workspace-info-card"><span>CPU</span><strong>{systemStatus?.cpu || 'Unavailable'}</strong><small>{extendedSystemDetails?.processor || ''}</small></article>
                  <article className="workspace-info-card"><span>RAM</span><strong>{systemStatus?.ram || 'Unavailable'}</strong><small>{extendedSystemDetails ? `${extendedSystemDetails.memory.available} free` : ''}</small></article>
                  <article className="workspace-info-card"><span>STORAGE</span><strong>{systemStatus?.storage || 'Unavailable'}</strong></article>
                  <article className="workspace-info-card"><span>BATTERY</span><strong>{systemStatus?.battery?.hasBattery ? `${systemStatus.battery.percent}% · ${systemStatus.battery.isCharging ? 'Charging' : 'On battery'}` : 'No battery data'}</strong></article>
                  <article className="workspace-info-card"><span>OPERATING SYSTEM</span><strong>{extendedSystemDetails?.os || systemStatus?.os || 'Unavailable'}</strong><small>{extendedSystemDetails?.device || ''}</small></article>
                  <article className="workspace-info-card"><span>SYSTEM UPTIME</span><strong>{extendedSystemDetails?.uptime || 'Loading…'}</strong><small>{extendedSystemDetails?.bootTime ? `Boot: ${extendedSystemDetails.bootTime}` : ''}</small></article>
                  <article className="workspace-info-card"><span>PYTHON RUNTIME</span><strong>{extendedSystemDetails ? `Python ${extendedSystemDetails.pythonVersion}` : 'Active'}</strong><small>{extendedSystemDetails?.cpuCores.logical ? `${extendedSystemDetails.cpuCores.physical ?? '?'} physical / ${extendedSystemDetails.cpuCores.logical} logical cores` : ''}</small></article>
                  <article className="workspace-info-card"><span>OLLAMA</span><strong>{connectionKnown ? isConnected ? 'Connected' : 'Offline' : 'Checking'}</strong><small>Model: {selectedModel || configuredModel || 'Not detected'}</small></article>
                </div>

                {extendedSystemDetails && (
                  <div className="system-details-panels">
                    <section className="system-subpanel" aria-label="Storage volumes">
                      <h3>DISK VOLUMES</h3>
                      <div className="system-table">
                        {extendedSystemDetails.volumes.map(vol => (
                          <div className="system-table-row" key={vol.mount}>
                            <strong>{vol.mount}</strong>
                            <span>{(vol.usedBytes / 1024 ** 3).toFixed(1)} GB / {(vol.totalBytes / 1024 ** 3).toFixed(1)} GB</span>
                            <em>{vol.usagePercent !== null ? `${vol.usagePercent}%` : '—'}</em>
                          </div>
                        ))}
                      </div>
                    </section>

                    <section className="system-subpanel" aria-label="Network interfaces">
                      <h3>NETWORK ({extendedSystemDetails.network.hostname})</h3>
                      <div className="system-table">
                        {extendedSystemDetails.network.interfaces.map(iface => (
                          <div className="system-table-row" key={iface.name}>
                            <strong>{iface.name}</strong>
                            <span>{iface.ipv4.join(', ') || 'No external IPv4'}</span>
                            <em>{iface.isUp ? 'UP' : 'DOWN'}</em>
                          </div>
                        ))}
                      </div>
                    </section>

                    <section className="system-subpanel" aria-label="Top running processes">
                      <h3>TOP PROCESSES (PYTHON PSUTIL)</h3>
                      <div className="system-table">
                        {extendedSystemDetails.topProcesses.map(proc => (
                          <div className="system-table-row" key={`${proc.pid}-${proc.name}`}>
                            <strong>{proc.name}</strong>
                            <span>PID {proc.pid}</span>
                            <em>{proc.memoryMb} MB</em>
                          </div>
                        ))}
                      </div>
                    </section>
                  </div>
                )}
              </div>
            )}
            {activeView === 'history' && (
              <div className="workspace-history">
                <p className="workspace-history-note">Full transcript for this session. Starting a new session clears it.</p>
                {messages.length === 0
                  ? <p className="workspace-empty">No interactions in this session yet.</p>
                  : messages.map((message, index) => (
                    <article className={`workspace-history-entry ${message.role}`} key={`history-${index}`}>
                      <div>
                        <span>{message.role === 'user' ? 'YOU' : responseLabelFor(message.kind)}</span>
                        <time dateTime={message.createdAt}>{new Date(message.createdAt).toLocaleString()}</time>
                      </div>
                      <p>{message.content || (message.actionState === 'executing' ? 'Action in progress…' : '')}</p>
                      {message.factSource && <a href={message.factSource.url} target="_blank" rel="noreferrer">{message.factSource.title}</a>}
                    </article>
                  ))}
              </div>
            )}
            {activeView === 'projects' && (
              <div className="project-workspace">
                <div className="project-workspace-actions">
                  <button type="button" className="workspace-action" onClick={() => { setProjectPanel('create'); setProjectNotice(''); setProjectGenerationStage(''); projectFolderManuallyEdited.current = false; }}>CREATE NEW PROJECT</button>
                  <button type="button" className="workspace-action" onClick={() => { setProjectPanel('open'); setProjectNotice(''); }}>OPEN EXISTING PROJECT</button>
                  <button type="button" className="workspace-action" onClick={() => void refreshProjects()} disabled={projectBusy}>REFRESH PROJECTS</button>
                </div>
                {projectNotice && <p className="project-notice" role="status">{projectNotice}</p>}
                {projectPanel && (
                  <form className="project-form" onSubmit={projectPanel === 'create' ? createProject : openExistingProject}>
                    <h3>{projectPanel === 'create' ? 'CREATE PROJECT' : 'OPEN EXISTING PROJECT'}</h3>
                    {projectPanel === 'create' && (
                      <label>
                        PROJECT NAME
                        <input
                          value={projectNameInput}
                          onChange={event => {
                            const value = event.target.value;
                            setProjectNameInput(value);
                            if (!projectFolderManuallyEdited.current) {
                              setProjectFolderInput(value.toLowerCase().trim().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 80));
                            }
                          }}
                          maxLength={100}
                          required
                        />
                      </label>
                    )}
                    {projectPanel === 'create' && (
                      <label>
                        PROJECT LANGUAGE / STACK
                        <select value={projectTemplateInput} onChange={event => setProjectTemplateInput(event.target.value as ProjectTemplate)}>
                          <option value="basic">Basic starter</option>
                          <option value="node">Node.js</option>
                          <option value="typescript">TypeScript</option>
                          <option value="python">Python</option>
                          <option value="java">Java</option>
                          <option value="html">HTML / CSS / JavaScript</option>
                          <option value="react">React + TypeScript + Vite</option>
                          <option value="blank">General purpose</option>
                        </select>
                      </label>
                    )}
                    {projectPanel === 'create' && (
                      <label>
                        PROJECT FOLDER NAME
                        <input
                          value={projectFolderInput}
                          onChange={event => {
                            projectFolderManuallyEdited.current = true;
                            setProjectFolderInput(event.target.value);
                          }}
                          maxLength={80}
                          required
                        />
                        <small>Created only inside the configured E:\CLIROProjects workspace. Existing folders are never overwritten.</small>
                      </label>
                    )}
                    {projectPanel === 'create' && (
                      <label>
                        PROJECT DESCRIPTION AND REQUIREMENTS
                        <textarea
                          value={projectDescriptionInput}
                          onChange={event => setProjectDescriptionInput(event.target.value)}
                          placeholder="Describe the features, workflows, and any technical requirements."
                          maxLength={8000}
                          rows={5}
                          required
                        />
                        <small>Local Ollama creates a project plan first, then generates and verifies the planned files. Generated code is not executed.</small>
                      </label>
                    )}
                    {projectPanel === 'create'
                      ? <p>Projects are created under E:\CLIROProjects or the configured E: workspace. CLIRO will never overwrite an existing project.</p>
                      : <>
                          <label>
                            EXISTING PROJECT DIRECTORY
                            <input
                              value={projectPathInput}
                              onChange={event => setProjectPathInput(event.target.value)}
                              placeholder="E:\\MyProjects\\MyApplication"
                              maxLength={1024}
                              required
                            />
                          </label>
                          <p>Use an absolute local path. CLIRO will not scan protected Windows directories. Opening a project registers only its name and path; source files are not stored in the registry.</p>
                        </>}
                    <div className="project-workspace-actions">
                      <button type="submit" className="workspace-action" disabled={projectBusy}>
                        {projectBusy ? 'WORKING…' : projectPanel === 'create' ? 'CREATE PROJECT' : 'SCAN AND OPEN'}
                      </button>
                      <button type="button" className="workspace-action secondary" onClick={() => setProjectPanel(null)} disabled={projectBusy}>CANCEL</button>
                    </div>
                  </form>
                )}
                {projectsLoaded && projects.length === 0 && !projectBusy && (
                  <div className="project-empty-state">
                    <h3>NO PROJECTS YET</h3>
                    <p>Open an existing project directory or create a new one to start a workspace.</p>
                  </div>
                )}
                {projects.length > 0 && (
                  <div className="project-list" aria-label="Registered user projects">
                    {projects.map(project => (
                      <button
                        type="button"
                        key={project.id}
                        className={`project-list-item ${selectedProjectId === project.id ? 'selected' : ''}`}
                        onClick={() => void selectProject(project.id)}
                      >
                        <strong>{project.name}</strong>
                        <span>{project.path}</span>
                        <small>{project.status === 'ready' ? 'READY' : 'DIRECTORY UNAVAILABLE'}{project.template ? ` · ${project.template.toUpperCase()}` : ''}{project.language ? ` · ${project.language}` : ''}{project.buildStatus ? ` · BUILD ${project.buildStatus}` : ''}{project.testStatus ? ` · TEST ${project.testStatus}` : ''}{project.runStatus ? ` · RUN ${project.runStatus}` : ''} · Last opened {new Date(project.lastOpenedAt).toLocaleString()}</small>
                      </button>
                    ))}
                  </div>
                )}
                {projectBusy && <p className="workspace-empty" role="status">{projectGenerationStage || 'Scanning or loading the selected project…'}</p>}
                {projectSnapshot && (
                  <section className="project-snapshot" aria-label={`${projectSnapshot.project.name} project details`}>
                    <header>
                      <span className="eyebrow">PROJECT OVERVIEW</span>
                      <h3>{projectSnapshot.project.name}</h3>
                      <p>{projectSnapshot.project.path}</p>
                    </header>
                    {projectSnapshot.generation && (
                      <section className="project-generation-report" aria-label="Project generation result">
                        <h3>GENERATION {projectSnapshot.generation.status}</h3>
                        <p>Model: {projectSnapshot.generation.model} · {projectSnapshot.generation.filesCreated.length} files created · {projectSnapshot.generation.filesPopulated.length} files populated</p>
                        {projectSnapshot.generation.errors.length > 0 && (
                          <ul>{projectSnapshot.generation.errors.map(error => <li key={error}>{error}</li>)}</ul>
                        )}
                        <ul>
                          {projectSnapshot.generation.files.map(file => (
                            <li key={file.path}>{file.path} · {file.status} · {file.bytes} bytes</li>
                          ))}
                        </ul>
                        <div className="project-snapshot-actions">
                          <button type="button" className="workspace-action" onClick={() => void openProjectLocation('open-folder')} disabled={projectBusy}>OPEN PROJECT FOLDER</button>
                          <button type="button" className="workspace-action" onClick={() => void openProjectLocation('open-vscode')} disabled={projectBusy}>OPEN IN VS CODE</button>
                        </div>
                      </section>
                    )}
                    <div className="workspace-metric-grid">
                      <article className="workspace-info-card"><span>FILES</span><strong>{projectSnapshot.fileCount}{projectSnapshot.bounded ? '+' : ''}</strong></article>
                      <article className="workspace-info-card"><span>FOLDERS</span><strong>{projectSnapshot.folderCount}</strong></article>
                      <article className="workspace-info-card"><span>LANGUAGES</span><strong>{projectSnapshot.languages.join(', ') || 'None detected'}</strong></article>
                      <article className="workspace-info-card"><span>DEPENDENCY MANIFESTS</span><strong>{projectSnapshot.dependencyFiles.join(', ') || 'None detected'}</strong></article>
                      <article className="workspace-info-card"><span>DECLARED DEPENDENCIES</span><strong>{projectSnapshot.dependencies.join(', ') || 'None detected'}</strong></article>
                      <article className="workspace-info-card"><span>ENTRY POINTS</span><strong>{projectSnapshot.entryPoints.join(', ') || 'No candidates detected'}</strong></article>
                      <article className="workspace-info-card"><span>GIT STATUS</span><strong>{projectSnapshot.gitStatus}</strong></article>
                    </div>
                    {projectSnapshot.dependencyDiagnostics.length > 0 && (
                      <p className="project-notice">{projectSnapshot.dependencyDiagnostics.join(' ')}</p>
                    )}
                    <div className="project-snapshot-actions">
                      <button type="button" className="workspace-action" onClick={() => void refreshProjectSnapshot()} disabled={projectBusy}>REFRESH SCAN</button>
                      <button type="button" className="workspace-action" onClick={() => void runProjectAnalysis()} disabled={projectBusy}>ANALYZE PROJECT</button>
                      <span>Scanned {new Date(projectSnapshot.scannedAt).toLocaleString()}{projectSnapshot.bounded ? ' · limits reached' : ''}</span>
                    </div>
                    <div className="project-tree-panel">
                      <h3>FILE TREE</h3>
                      {projectSnapshot.files.length === 0
                        ? <p className="workspace-empty">No visible files or folders were found.</p>
                        : projectSnapshot.files.map(entry => entry.type === 'folder'
                          ? <div className="project-tree-entry folder" key={entry.path} style={{ paddingLeft: `${12 + entry.depth * 14}px` }}>▸ {entry.path.split('/').at(-1)}/</div>
                          : <button
                              type="button"
                              className={`project-tree-entry file ${projectFilePath === entry.path ? 'selected' : ''}`}
                              key={entry.path}
                              style={{ paddingLeft: `${12 + entry.depth * 14}px` }}
                              onClick={() => void viewProjectFile(entry.path)}
                            >{entry.path.split('/').at(-1)}</button>)}
                    </div>
                    {projectFilePath && (
                      <div className="project-file-view">
                        <h3>VIEW FILE · {projectFilePath}</h3>
                        <pre>{projectFileContent}</pre>
                        <button type="button" className="workspace-action" onClick={() => void runProjectAnalysis(projectFilePath)} disabled={projectBusy}>ANALYZE FILE</button>
                      </div>
                    )}
                  </section>
                )}
              </div>
            )}
            {activeView === 'code-analysis' && (
              <div className="project-workspace">
                <p>Select a registered user project. Analysis uses CLIRO’s bounded static analyzer; it does not run a project build or test suite.</p>
                <label className="project-select-label">
                  SELECT PROJECT
                  <select value={selectedProjectId} onChange={event => void selectProject(event.target.value)} disabled={projects.length === 0 || projectBusy}>
                    <option value="">No project selected</option>
                    {projects.map(project => <option value={project.id} key={project.id}>{project.name} — {project.path}</option>)}
                  </select>
                </label>
                {projectsLoaded && projects.length === 0 && !projectBusy && (
                  <div className="project-empty-state">
                    <h3>NO PROJECTS YET</h3>
                    <button type="button" className="workspace-action" onClick={() => navigateToView('projects')}>OPEN PROJECTS WORKSPACE</button>
                  </div>
                )}
                {projectNotice && <p className="project-notice" role="status">{projectNotice}</p>}
                {projectSnapshot && (
                  <>
                    <div className="project-analysis-actions">
                      <button type="button" className="workspace-action" onClick={() => void runProjectAnalysis()} disabled={projectBusy}>ANALYZE PROJECT</button>
                      <button type="button" className="workspace-action" onClick={() => void runProjectAnalysis()} disabled={projectBusy}>REFRESH ANALYSIS</button>
                      <button type="button" className="workspace-action" onClick={() => projectFilePath && void runProjectAnalysis(projectFilePath)} disabled={projectBusy || !projectFilePath}>ANALYZE FILE</button>
                      <button type="button" className="workspace-action" onClick={() => projectFilePath && void viewProjectFile(projectFilePath)} disabled={projectBusy || !projectFilePath}>VIEW FILE</button>
                    </div>
                    <div className="project-tree-panel compact">
                      <h3>SELECT A FILE TO VIEW OR ANALYZE</h3>
                      {projectSnapshot.files.filter(entry => entry.type === 'file').map(entry => (
                        <button
                          type="button"
                          className={`project-tree-entry file ${projectFilePath === entry.path ? 'selected' : ''}`}
                          key={entry.path}
                          style={{ paddingLeft: `${12 + entry.depth * 14}px` }}
                          onClick={() => { setProjectFilePath(entry.path); void viewProjectFile(entry.path); }}
                        >{entry.path}</button>
                      ))}
                    </div>
                    {projectAnalysis && (
                      <section className="project-analysis-results">
                        <div className="analysis-method"><span>ANALYSIS TIME</span>{projectAnalysisAt ? new Date(projectAnalysisAt).toLocaleString() : 'Unavailable'}</div>
                        <div className="analysis-method"><span>LANGUAGES</span>{projectSnapshot.languages.join(', ') || 'None detected'}</div>
                        <CodeAnalysisCard result={projectAnalysis} />
                        {projectAnalysis.filesSkipped.length > 0 && (
                          <details className="analysis-file-list">
                            <summary>SKIPPED FILE DETAILS <span>{projectAnalysis.skippedCount}</span></summary>
                            <ul>{projectAnalysis.filesSkipped.map((file, index) => <li key={`${file.file}-${index}`}>{file.file}: {file.reason}</li>)}</ul>
                          </details>
                        )}
                      </section>
                    )}
                    <form className="project-question-form" onSubmit={askAboutProject}>
                      <label>
                        ASK CLIRO ABOUT THIS CODE
                        <input value={projectQuestion} onChange={event => setProjectQuestion(event.target.value)} maxLength={2000} placeholder="Where is the backend entry point?" disabled={projectBusy} />
                      </label>
                      <button type="submit" className="workspace-action" disabled={projectBusy || !projectQuestion.trim()}>ASK ABOUT PROJECT</button>
                      {projectAnswer && <p className="project-answer">{projectAnswer}</p>}
                    </form>
                  </>
                )}
              </div>
            )}
            {activeView === 'personal-manager' && <PersonalManager />}
            {activeView === 'smart-pc' && <SmartPC />}
            {activeView === 'knowledge' && (
              <KnowledgeHub
                messages={messages}
                projects={projects}
                selectedProjectName={selectedProjectName}
                backendOnline={backendOnline}
                ollamaConnected={isConnected}
                activeModel={selectedModel || configuredModel}
                openaiConfigured={openaiConfigured}
                selectedProvider={selectedProvider}
                onRunPrompt={prompt => {
                  setActiveView('command-center');
                  void handleSend(prompt);
                }}
                onNavigate={navigateToView}
              />
            )}
            {activeView === 'settings' && (
              <div className="workspace-settings">
                <section className="experience-settings" aria-labelledby="experience-settings-title">
                  <div>
                    <span className="eyebrow">CLIRO EXPERIENCE</span>
                    <h3 id="experience-settings-title">Assistant and accessibility</h3>
                    <p>These preferences stay in this browser. Language and response style are sent with chat requests so the selected provider can follow them.</p>
                  </div>
                  <label>
                    Communication style
                    <select
                      value={experiencePreferences.assistantStyle}
                      onChange={event => updateExperiencePreferences({ assistantStyle: event.target.value as ExperiencePreferences['assistantStyle'] })}
                    >
                      <option value="professional">Professional</option>
                      <option value="friendly">Friendly</option>
                      <option value="concise">Concise</option>
                      <option value="detailed">Detailed</option>
                    </select>
                  </label>
                  <label>
                    Preferred language
                    <select
                      value={experiencePreferences.preferredLanguage}
                      onChange={event => updateExperiencePreferences({ preferredLanguage: event.target.value as InteractionLanguage })}
                    >
                      <option value="auto">Automatic</option>
                      <option value="en-IN">English</option>
                      <option value="ta-IN">Tamil</option>
                      <option value="tanglish">Tanglish</option>
                    </select>
                  </label>
                  <label>
                    Theme
                    <select
                      value={experiencePreferences.theme}
                      onChange={event => updateExperiencePreferences({ theme: event.target.value as ExperiencePreferences['theme'] })}
                    >
                      <option value="holographic">Holographic cyan</option>
                      <option value="midnight">Midnight blue</option>
                      <option value="high-contrast">High contrast</option>
                    </select>
                  </label>
                  <label>
                    UI density
                    <select
                      value={experiencePreferences.density}
                      onChange={event => updateExperiencePreferences({ density: event.target.value as ExperiencePreferences['density'] })}
                    >
                      <option value="comfortable">Comfortable</option>
                      <option value="compact">Compact</option>
                    </select>
                  </label>
                  <label>
                    Motion preference
                    <select
                      value={experiencePreferences.motion}
                      onChange={event => updateExperiencePreferences({ motion: event.target.value as ExperiencePreferences['motion'] })}
                    >
                      <option value="system">Follow system</option>
                      <option value="reduced">Reduce motion</option>
                    </select>
                  </label>
                  <label className="memory-setting-toggle">
                    <input
                      type="checkbox"
                      checked={experiencePreferences.animationsEnabled}
                      onChange={event => updateExperiencePreferences({ animationsEnabled: event.target.checked })}
                    />
                    Enable assistant animations
                  </label>
                  {experiencePreferencesNotice && <p role="alert">{experiencePreferencesNotice}</p>}
                  <p role="status">Browser voice recognition support and available Tamil voices vary by browser and operating system. Voice starts only after you explicitly enable it.</p>
                </section>
                <section className="memory-settings" aria-labelledby="memory-settings-title">
                  <div>
                    <span className="eyebrow">PERSONAL MEMORY</span>
                    <h3 id="memory-settings-title">Approved local memories</h3>
                    <p>Personal memory is optional and off by default. CLIRO only saves memories after you explicitly approve them.</p>
                  </div>
                  <label className="memory-setting-toggle">
                    <input
                      type="checkbox"
                      checked={memoryStatus.enabled}
                      onChange={event => void setPersonalMemoryEnabled(event.target.checked)}
                    />
                    Enable personal memory
                  </label>
                  <label className="memory-setting-toggle">
                    <input
                      type="checkbox"
                      checked={memoryStatus.cloudSharing}
                      disabled={!memoryStatus.enabled || !openaiConfigured}
                      onChange={event => void setPersonalMemoryCloudSharing(event.target.checked)}
                    />
                    Share retrieved memories with OpenAI
                  </label>
                  <p role="status">
                    {memoryStatus.count} saved memory/memories · cloud sharing {memoryStatus.cloudSharing ? 'on' : 'off'}.
                    {' '}Ollama memory retrieval stays local.
                  </p>
                  {memoryNotice && <p role="status">{memoryNotice}</p>}
                  {memoryStatus.enabled && (
                    <form className="memory-form" onSubmit={savePersonalMemory}>
                      <label>
                        Category
                        <select value={memoryCategory} onChange={event => setMemoryCategory(event.target.value as PersonalMemoryRecord['category'])}>
                          <option value="general_context">General context</option>
                          <option value="user_preference">User preference</option>
                          <option value="project_context">Project context</option>
                        </select>
                      </label>
                      <label>
                        Title
                        <input value={memoryTitle} maxLength={80} onChange={event => setMemoryTitle(event.target.value)} />
                      </label>
                      <label>
                        Memory
                        <textarea value={memoryContent} maxLength={2000} onChange={event => setMemoryContent(event.target.value)} />
                      </label>
                      <div className="memory-form-actions">
                        <button type="submit" className="workspace-action">{editingMemoryId ? 'UPDATE MEMORY' : 'SAVE MEMORY'}</button>
                        {editingMemoryId && (
                          <button type="button" className="workspace-action" onClick={() => {
                            setEditingMemoryId('');
                            setMemoryTitle('');
                            setMemoryContent('');
                            setMemoryCategory('general_context');
                          }}>CANCEL</button>
                        )}
                      </div>
                    </form>
                  )}
                  {memoryStatus.enabled && memoryRecords.length > 0 && (
                    <div className="memory-list">
                      {memoryRecords.map(memory => (
                        <article className="memory-record" key={memory.id}>
                          <div>
                            <span>{memory.category.replace('_', ' ').toUpperCase()}</span>
                            <h4>{memory.title}</h4>
                            <p>{memory.content}</p>
                          </div>
                          <div className="memory-record-actions">
                            <button type="button" onClick={() => editPersonalMemory(memory)}>EDIT</button>
                            <button type="button" onClick={() => void deletePersonalMemory(memory.id)}>DELETE</button>
                          </div>
                        </article>
                      ))}
                    </div>
                  )}
                  {memoryStatus.enabled && (
                    <button type="button" className="workspace-action memory-clear" onClick={() => void clearPersonalMemory()}>
                      CLEAR ALL MEMORIES
                    </button>
                  )}
                  <p>Do not add passwords, API keys, financial details, health details, or other sensitive information.</p>
                </section>
                <section className="provider-settings" aria-labelledby="provider-settings-title">
                  <div>
                    <span className="eyebrow">ADVANCED AI</span>
                    <h3 id="provider-settings-title">Hybrid intelligence routing</h3>
                    <p>CLIRO classifies requests locally and keeps Ollama as the default. Cloud requests are used only when OpenAI is explicitly preferred for a routed task or cloud fallback is enabled.</p>
                    <p>Memory, document, and project context each require their own cloud-sharing consent. The latest actual provider is shown below; no private context is silently transferred.</p>
                    <p>Chat turns are saved in this browser and shown in History. Up to 20 recent turns are sent as context so CLIRO can understand follow-up questions. New session clears the saved conversation.</p>
                  </div>
                  <label>
                    Preferred provider
                    <select value={selectedProvider} onChange={event => {
                      const provider = event.target.value === 'OPENAI' ? 'OPENAI' : 'OLLAMA';
                      setSelectedProvider(provider);
                      void updateHybridSetting('preferredProvider', provider);
                    }}>
                      <option value="OLLAMA">Ollama · local</option>
                      <option value="OPENAI" disabled={!openaiConfigured}>OpenAI · {openaiConfigured ? 'configured' : 'not configured'}</option>
                    </select>
                  </label>
                  <label className="memory-setting-toggle">
                    <input
                      type="checkbox"
                      checked={hybridAIStatus?.automaticRouting ?? true}
                      onChange={event => void updateHybridSetting('automaticRouting', event.target.checked)}
                    />
                    Automatically route by task type
                  </label>
                  <label className="memory-setting-toggle">
                    <input
                      type="checkbox"
                      checked={hybridAIStatus?.cloudFallback ?? false}
                      disabled={!openaiConfigured}
                      onChange={event => void updateHybridSetting('cloudFallback', event.target.checked)}
                    />
                    Allow OpenAI fallback if local Ollama fails
                  </label>
                  <label className="memory-setting-toggle">
                    <input
                      type="checkbox"
                      checked={hybridAIStatus?.projectCloudSharing ?? false}
                      disabled={!openaiConfigured}
                      onChange={event => void updateHybridSetting('projectCloudSharing', event.target.checked)}
                    />
                    Allow local project context to be sent to OpenAI
                  </label>
                  <label>
                    Installed Ollama model
                    <select
                      value={hybridAIStatus?.ollama.selectedModel || selectedModel || hybridAIStatus?.ollama.configuredModel || ''}
                      onChange={event => void updateHybridSetting('selectedOllamaModel', event.target.value)}
                    >
                      {(hybridAIStatus?.ollama.models ?? availableModels).map(model => <option key={model} value={model}>{model}</option>)}
                    </select>
                  </label>
                  <label>
                    Available OpenAI model
                    <select
                      value={hybridAIStatus?.selectedOpenAIModel || hybridAIStatus?.openai.configuredModel || ''}
                      disabled={!openaiConfigured || !(hybridAIStatus?.openai.models.length)}
                      onChange={event => void updateHybridSetting('selectedOpenAIModel', event.target.value)}
                    >
                      {(hybridAIStatus?.openai.models ?? []).map(model => <option key={model} value={model}>{model}</option>)}
                    </select>
                  </label>
                  <div className="hybrid-provider-health">
                    <article className="workspace-info-card">
                      <span>OLLAMA · LOCAL</span>
                      <strong>{hybridAIStatus?.ollama.connected ? 'Connected' : 'Unavailable'}</strong>
                      <small>{hybridAIStatus?.ollama.selectedModel || configuredModel || 'Model not detected'}</small>
                      {hybridAIStatus?.ollama.error && <small>{hybridAIStatus.ollama.error}</small>}
                    </article>
                    <article className="workspace-info-card">
                      <span>OPENAI · OPTIONAL CLOUD</span>
                      <strong>{hybridAIStatus?.openai.connected ? 'Available' : openaiConfigured ? 'Unavailable' : 'Not configured'}</strong>
                      <small>{hybridAIStatus?.openai.selectedModel || 'No model selected'}</small>
                      {hybridAIStatus?.openai.error && <small>{hybridAIStatus.openai.error}</small>}
                    </article>
                  </div>
                  <div className="hybrid-usage" aria-label="AI usage summary">
                    <strong>AI usage · current backend session</strong>
                    <span>Latest provider: {activeProvider} · selected preference: {selectedProvider}</span>
                    <span>{aiUsage?.requestCount ?? 0} requests · {aiUsage?.errorCount ?? 0} errors · average {aiUsage?.averageResponseTimeMs === null || aiUsage?.averageResponseTimeMs === undefined ? '—' : `${aiUsage.averageResponseTimeMs} ms`}</span>
                    <span>Local: {aiUsage?.providerRequests.OLLAMA ?? 0} ({aiUsage?.providerErrors.OLLAMA ?? 0} errors) · Cloud: {aiUsage?.providerRequests.OPENAI ?? 0} ({aiUsage?.providerErrors.OPENAI ?? 0} errors)</span>
                    <small>{aiUsage?.usageScope || 'No provider requests measured yet.'}</small>
                  </div>
                  {hybridNotice && <p role="status">{hybridNotice}</p>}
                  {!openaiConfigured && <p role="status">OpenAI is optional. Configure OPENAI_API_KEY in the backend environment to enable it; the key is never sent to this frontend.</p>}
                  {chatStorageWarning && <p role="status">{chatStorageWarning}</p>}
                  <p role="status">
                    Image generation: {imageGenerationConfigured
                      ? `${imageGenerationProvider} configured; generated assets still require approval.`
                      : 'not configured. Configure OPENAI_API_KEY and IMAGE_GENERATION_PROVIDER=openai in the backend environment.'}
                  </p>
                </section>
                <section className="profile-settings" aria-labelledby="profile-settings-title">
                  <div>
                    <span className="eyebrow">LOCAL PROFILE</span>
                    <h3 id="profile-settings-title">Display name</h3>
                    <p>This name personalizes the command center on this device. It is not an account or authentication profile.</p>
                  </div>
                  <form onSubmit={event => { event.preventDefault(); saveDisplayName(); }}>
                    <label htmlFor="cliro-display-name">Name shown in your greeting</label>
                    <div className="profile-name-controls">
                      <input id="cliro-display-name" value={displayName} maxLength={40} onChange={event => setDisplayName(event.target.value)} />
                      <button type="submit" className="workspace-action">SAVE NAME</button>
                    </div>
                  </form>
                  {profileNotice && <p role="status">{profileNotice}</p>}
                </section>
                <section className="speech-settings" aria-labelledby="speech-settings-title">
                  <div>
                    <span className="eyebrow">LOCAL TEXT TO SPEECH</span>
                    <h3 id="speech-settings-title">Response voice</h3>
                    <p>Voice commands are spoken automatically. Typed responses use speech only when enabled here.</p>
                  </div>
                  <label className="speech-setting-toggle">
                    <input
                      type="checkbox"
                      checked={speechPreferences.enabled}
                      disabled={!speechAvailable}
                      onChange={event => setSpeechPreferences(current => ({ ...current, enabled: event.target.checked }))}
                    />
                    Speak typed responses
                  </label>
                  <p>Speech output is local browser synthesis. Volume, voice, rate, and pitch are controlled below; no notification sounds play automatically.</p>
                  <label>
                    Preferred voice
                    <select
                      value={speechPreferences.voiceURI}
                      disabled={!speechAvailable || speechVoices.length === 0}
                      onChange={event => setSpeechPreferences(current => ({ ...current, voiceURI: event.target.value }))}
                    >
                      <option value="">Prefer an available female English voice</option>
                      {speechVoices.map(voice => (
                        <option key={voice.voiceURI} value={voice.voiceURI}>
                          {voice.name} ({voice.lang}){voice.default ? ' · system default' : ''}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Speech rate · {speechPreferences.rate.toFixed(2)}
                    <input type="range" min="0.7" max="1.2" step="0.05" value={speechPreferences.rate}
                      onChange={event => setSpeechPreferences(current => ({ ...current, rate: Number(event.target.value) }))} />
                  </label>
                  <label>
                    Pitch · {speechPreferences.pitch.toFixed(2)}
                    <input type="range" min="0.8" max="1.4" step="0.05" value={speechPreferences.pitch}
                      onChange={event => setSpeechPreferences(current => ({ ...current, pitch: Number(event.target.value) }))} />
                  </label>
                  <label>
                    Volume · {Math.round(speechPreferences.volume * 100)}%
                    <input type="range" min="0" max="1" step="0.05" value={speechPreferences.volume}
                      onChange={event => setSpeechPreferences(current => ({ ...current, volume: Number(event.target.value) }))} />
                  </label>
                  {!speechAvailable && <p role="status">Local browser speech synthesis is not available.</p>}
                  {speechAvailable && speechVoices.length === 0 && <p role="status">Loading voices from the browser…</p>}
                  {speechAvailable && speechVoices.length > 0 && !speechPreferences.voiceURI &&
                    experiencePreferences.preferredLanguage === 'ta-IN' &&
                    !speechVoices.some(voice => /^ta(?:-|$)/i.test(voice.lang))
                    && <p role="status">No Tamil speech voice is available in this browser; the selected fallback voice may not speak Tamil correctly.</p>}
                  {speechAvailable && speechVoices.length > 0 && !speechPreferences.voiceURI &&
                    experiencePreferences.preferredLanguage !== 'ta-IN' &&
                    !isFemaleEnglishVoice(selectSpeechVoice(speechVoices, '', experiencePreferences.preferredLanguage))
                    && <p role="status">No voice is identified as female; an English system voice is selected as a fallback.</p>}
                  <button type="button" className="workspace-action" onClick={() => speechQueueRef.current?.stop()} disabled={!speechAvailable}>
                    STOP SPEECH
                  </button>
                </section>
                <article className="workspace-info-card"><span>OLLAMA MODEL</span><strong>{selectedModel || configuredModel || 'Not detected'}</strong></article>
                <article className="workspace-info-card"><span>BACKEND</span><strong>{import.meta.env.VITE_API_URL || 'http://localhost:3001 (Vite proxy)'}</strong></article>
                <article className="workspace-info-card"><span>FRONTEND</span><strong>{window.location.origin}</strong></article>
                <article className="workspace-info-card"><span>VISION</span><strong>{visionUiStatus.cameraState} · TRACKING {visionUiStatus.handTrackingState}</strong></article>
                <article className="workspace-info-card"><span>VOICE</span><strong>{visionUiStatus.voiceEnabled ? 'ENABLED' : 'OFF'}</strong></article>
                <article className="workspace-info-card"><span>SPEECH STATE</span><strong>{speechPlaybackState}</strong></article>
              </div>
            )}
          </section>
        )}
        </div>
        {activeView === 'command-center' && <div className="dashboard-footer">CLIRO <span>•</span> INFINITE POSSIBILITIES</div>}

        {pendingActionApproval && (
          <div className="action-approval-overlay">
            <section
              className="action-approval-dialog"
              role="alertdialog"
              aria-modal="true"
              aria-labelledby="action-approval-title"
              aria-describedby="action-approval-description"
            >
              <span className="eyebrow">PERMISSION CHECK</span>
              <h2 id="action-approval-title">
                {pendingActionApproval.executionId
                  ? pendingActionApproval.approvalType === 'DEPENDENCY_INSTALL'
                    ? 'DEPENDENCY INSTALL REQUIRES APPROVAL'
                    : 'PROJECT REPAIR REQUIRES APPROVAL'
                  : pendingActionApproval.approvalType === 'IMAGE_GENERATION'
                    ? 'IMAGE GENERATION REQUIRES APPROVAL'
                    : pendingActionApproval.approvalType === 'PROJECT_MODIFICATION'
                      ? 'PROJECT CHANGES REQUIRE APPROVAL'
                  : pendingActionApproval.approvalRequestId
                  ? 'PROJECT CREATION REQUIRES APPROVAL'
                  : 'Approve this system action?'}
              </h2>
              <p id="action-approval-description">
                {pendingActionApproval.executionId
                  ? pendingActionApproval.approvalType === 'DEPENDENCY_INSTALL'
                    ? `Project files are created and verified. CLIRO will execute only after approval: ${pendingActionApproval.command || 'npm install'}. Dependencies: ${(pendingActionApproval.dependencies || []).join(', ')}. Working directory: ${pendingActionApproval.projectPath}. No install has started.`
                    : `CLIRO diagnosed an execution error: ${pendingActionApproval.repairProposal?.summary || 'a safe repair is available'}. Approving will create only ${pendingActionApproval.repairProposal?.filePath || 'the verified missing project file'} using a non-overwriting write.`
                  : pendingActionApproval.approvalType === 'IMAGE_GENERATION'
                  ? `CLIRO will send this prompt to ${pendingActionApproval.imagePlan?.provider || 'the configured image provider'} and generate ${pendingActionApproval.imagePlan?.count || 1} image(s) for ${pendingActionApproval.imagePlan?.purpose || 'the requested asset'}.${pendingActionApproval.imagePlan?.projectName ? ` Approved output will be saved in ${pendingActionApproval.imagePlan.projectName}.` : ' The image will be returned as a preview and not saved to a project.'} No provider request or file write has started.`
                  : pendingActionApproval.approvalType === 'PROJECT_MODIFICATION'
                  ? `CLIRO prepared exact changes for ${pendingActionApproval.projectId || 'the selected project'}. Approving applies only the listed file contents. No build or test will run automatically.`
                  : pendingActionApproval.approvalRequestId
                  ? `CLIRO is ready to create ${pendingActionApproval.projectName || 'this project'} using the ${pendingActionApproval.projectTemplate || 'selected'} starter${pendingActionApproval.openInVSCode ? ' and open its folder in VS Code' : ''}. The backend validated the destination; approval expires ${pendingActionApproval.expiresAt ? new Date(pendingActionApproval.expiresAt).toLocaleTimeString() : 'soon'}. Existing directories are never overwritten.`
                  : pendingActionApproval.prompt.toLowerCase().includes('chrome')
                    ? 'CLIRO will close controllable Chrome tabs. Unsaved page data may be lost.'
                    : 'CLIRO will request graceful closure of visible user application windows. Browser and system components are excluded; unsaved-data prompts will not be bypassed.'}
              </p>
              {pendingActionApproval.projectPlan && (
                <div className="project-plan-summary" aria-label="Project plan">
                  <h3>PROJECT PLAN READY</h3>
                  <p>{pendingActionApproval.projectPlan.description}</p>
                  <p><strong>Stack:</strong> {pendingActionApproval.projectPlan.language} · {pendingActionApproval.projectPlan.frontend} frontend · {pendingActionApproval.projectPlan.backend} backend · {pendingActionApproval.projectPlan.database}</p>
                  <p><strong>Roles:</strong> {pendingActionApproval.projectPlan.roles.join(', ')}</p>
                  <p><strong>Features:</strong> {pendingActionApproval.projectPlan.features.join(' · ')}</p>
                  <p><strong>Files:</strong> {pendingActionApproval.projectPlan.files.join(', ')}</p>
                  {pendingActionApproval.projectPlan.dependencies.length > 0 && (
                    <p><strong>Dependencies (not installed):</strong> {pendingActionApproval.projectPlan.dependencies.join(', ')}</p>
                  )}
                  <p><strong>Verification plan:</strong> {pendingActionApproval.projectPlan.testPlan.join(' · ')}</p>
                </div>
              )}
              {pendingActionApproval.imagePlan && (
                <div className="project-plan-summary" aria-label="Image generation plan">
                  <h3>IMAGE PLAN · {pendingActionApproval.imagePlan.provider.toUpperCase()}</h3>
                  <p><strong>Purpose:</strong> {pendingActionApproval.imagePlan.purpose}</p>
                  <p><strong>Prompt:</strong> {pendingActionApproval.imagePlan.prompt}</p>
                  <p><strong>Count:</strong> {pendingActionApproval.imagePlan.count}</p>
                  {pendingActionApproval.imagePlan.outputPaths.length > 0 && (
                    <p><strong>Output:</strong> {pendingActionApproval.imagePlan.outputPaths.join(', ')}</p>
                  )}
                </div>
              )}
              {pendingActionApproval.modificationPlan && (
                <div className="project-plan-summary" aria-label="Project modification plan">
                  <h3>EXACT FILE CHANGES · {pendingActionApproval.modificationPlan.changes.length}</h3>
                  <p><strong>Request:</strong> {pendingActionApproval.modificationPlan.instruction}</p>
                  {pendingActionApproval.modificationPlan.changes.map(change => (
                    <details key={change.path}>
                      <summary>{change.operation} · {change.path} · {change.diff.beforeLines} → {change.diff.afterLines} lines</summary>
                      <pre>{change.content}</pre>
                    </details>
                  ))}
                </div>
              )}
              <div className="action-approval-buttons">
                <button
                  ref={cancelApprovalRef}
                  type="button"
                  className="action-approval-cancel"
                  onClick={() => {
                    const approval = pendingActionApproval;
                    if (approval.executionId) void decideExecutionApproval(approval, false);
                    else void handleSend(
                        approval.prompt,
                        approval.source,
                        approval.gesture,
                        false,
                        true,
                        approval.approvalRequestId
                      );
                  }}
                >
                  Cancel
                </button>
                <button
                  type="button"
                  className="action-approval-approve"
                  onClick={() => {
                    const approval = pendingActionApproval;
                    if (approval.executionId) void decideExecutionApproval(approval, true);
                    else void handleSend(
                        approval.prompt,
                        approval.source,
                        approval.gesture,
                        true,
                        true,
                        approval.approvalRequestId
                      );
                  }}
                >
                  {pendingActionApproval.approvalType === 'IMAGE_GENERATION'
                    ? 'Generate image'
                    : pendingActionApproval.approvalType === 'PROJECT_MODIFICATION'
                      ? 'Apply changes'
                      : pendingActionApproval.executionId || pendingActionApproval.approvalRequestId ? 'Approve' : 'Approve once'}
                </button>
              </div>
            </section>
          </div>
        )}
      </main>

      {/* RIGHT SIDEBAR */}
      <aside className="glass-panel right-sidebar" aria-label="System Nexus and CLIRO Activity">
        <SystemNexus
          cpuPercentage={cpuPercentage}
          ramPercentage={ramPercentage}
          storagePercentage={storagePercentage}
          batteryPercentage={batteryPercentage}
          batteryDetail={systemStatus?.battery?.hasBattery ? (systemStatus.battery.isCharging ? 'Charging' : 'Battery') : undefined}
          osLabel={systemStatus?.os || (backendOnline === false ? 'Unavailable' : 'Checking')}
          backendOnline={backendOnline}
          telemetryHistory={telemetryHistory}
        />

        <ActiveModelPanel
          isConnected={isConnected}
          connectionKnown={connectionKnown}
          backendOnline={backendOnline}
          selectedProvider={selectedProvider}
          activeProvider={activeProvider}
          selectedModel={selectedModel}
          configuredModel={configuredModel}
          availableModels={availableModels}
          isProcessing={agentState === 'executing' || agentState === 'thinking'}
          onSelectModel={model => {
            setSelectedModel(model);
            void updateHybridSetting('selectedOllamaModel', model);
          }}
        />

        <section className="nexus-panel activity-feed-panel" aria-label="Request activity" aria-live="polite">
          <ActivityFeed
            agentState={agentState}
            speechPlaybackState={speechPlaybackState}
            voiceEnabled={visionUiStatus.voiceEnabled}
            cameraState={visionUiStatus.cameraState}
            projectBusy={projectBusy}
            recentEvents={activityEvents.slice(-10)}
            stopControl={(activeRunExecutionId || (activeExecutionId && agentState === 'executing')) ? (
              <button
                type="button"
                className="execution-stop-button"
                onClick={() => void stopProjectExecution(activeRunExecutionId || activeExecutionId)}
              >
                {activeRunExecutionId ? 'Stop CLIRO project' : 'Cancel execution'}
              </button>
            ) : null}
            onViewHistory={() => navigateToView('history')}
          />
        </section>

        <nav className="command-module-shortcuts" aria-label="Command center shortcuts">
          <strong>MODULE SHORTCUTS</strong>
          <button type="button" onClick={() => navigateToView('settings')}>Memory &amp; AI settings</button>
          <button type="button" onClick={() => navigateToView('personal-manager')}>Personal Manager</button>
          <button type="button" onClick={() => navigateToView('knowledge')}>Knowledge Hub</button>
          <button type="button" onClick={() => navigateToView('smart-pc')}>Smart PC</button>
          <button type="button" onClick={() => navigateToView('system')}>System overview</button>
        </nav>

        <QuickActions
          imageGenerationConfigured={imageGenerationConfigured}
          onNewChat={startNewSession}
          onCodeAndBuild={() => navigateToView('projects')}
          onAnalyze={() => navigateToView('code-analysis')}
          onCreate={() => preparePrompt(imageGenerationConfigured ? 'Generate an image of ' : 'Help me design ', 'command-center')}
          onAutomate={() => preparePrompt('Help me automate this task: ', 'command-center')}
          onProjects={() => navigateToView('projects')}
          onViewAll={() => navigateToView('agent')}
        />

        <button
          type="button"
          className={`voice-wake-dock ${visionUiStatus.voiceEnabled ? 'listening' : ''}`}
          onClick={handleToggleVoiceControl}
          aria-pressed={visionUiStatus.voiceEnabled}
          aria-label={visionUiStatus.voiceEnabled ? 'Voice active — click to stop listening' : 'Click to start voice assistant'}
        >
          <span className="voice-dock-mic" aria-hidden="true">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <rect x="9" y="2" width="6" height="13" rx="3" />
              <path d="M5 10v2a7 7 0 0 0 14 0v-2M12 19v3m-4 0h8" />
            </svg>
          </span>
          <span className="voice-dock-wave" aria-hidden="true">
            <i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i />
          </span>
          <span className="voice-dock-copy">
            <strong>
              {avatarState === 'speaking'
                ? 'Speaking…'
                : avatarState === 'executing'
                  ? 'Executing…'
                  : avatarState === 'thinking'
                    ? 'Thinking…'
                    : avatarState === 'error'
                      ? 'Needs attention'
                      : visionUiStatus.voiceEnabled
                        ? 'Listening…'
                        : 'Voice is off'}
            </strong>
            <small>{visionUiStatus.voiceEnabled ? 'Click to stop listening' : 'Click to enable microphone access'}</small>
          </span>
        </button>
      </aside>
    </div>
  );
}

export default App;
