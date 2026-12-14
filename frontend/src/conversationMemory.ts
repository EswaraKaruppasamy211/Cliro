export interface StoredConversationMessage {
  role: 'user' | 'assistant';
  content: string;
  createdAt: string;
}

export interface ConversationStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

export interface ConversationLoadResult {
  messages: StoredConversationMessage[];
  error?: string;
}

export const CONVERSATION_STORAGE_KEY = 'cliro.conversation.v1';
const MAX_STORED_MESSAGES = 40;
const MAX_STORED_MESSAGE_CHARS = 8000;
const MAX_CONTEXT_MESSAGES = 20;
const MAX_CONTEXT_CHARS = 6000;
const INTERNAL_NARRATION_PATTERN = /^\s*(?:okay[, ]*)?(?:let['’]s (?:see|think)\b|the user (?:asked|wants|means|is asking|probably|might)\b|looking at (?:the )?(?:conversation|history|messages)\b|(?:now[, ]*)?i (?:need|should|must|have to) (?:to )?(?:understand|figure out|respond|answer|check|look|think|determine)\b|wait[,!:]?\s|let me (?:check|think|see|look)\b|the answer should\b|maybe the user\b)/im;
const CONVERSATION_REFERENCE_PATTERN = /\b(?:it|they|them|this|that|these|those|its|their|earlier|previous|above|before|again|continue|elaborate|expand|another|more(?:\s+(?:about|detail|examples?))?)\b|^(?:and|also|but|so|then)\b/i;
const SHORT_FOLLOWUP_PATTERN = /^(?:why|how|where|when|who|which|what about|how about)\b/i;

function finalAnswerOnly(content: string): string {
  let answer = content;
  for (const [opening, closing] of [
    ['<think>', '</think>'],
    ['<analysis>', '</analysis>'],
    ['<reasoning>', '</reasoning>']
  ]) {
    if (answer.includes(closing)) answer = answer.slice(answer.lastIndexOf(closing) + closing.length);
    else if (answer.includes(opening)) answer = answer.slice(0, answer.indexOf(opening));
  }
  answer = answer.trim();
  return INTERNAL_NARRATION_PATTERN.test(answer) ? '' : answer;
}

function boundedMessages(messages: StoredConversationMessage[], maxMessages: number, maxChars: number): StoredConversationMessage[] {
  const result: StoredConversationMessage[] = [];
  let totalChars = 0;
  for (const message of messages.slice(-maxMessages).reverse()) {
    const remaining = maxChars - totalChars;
    if (remaining <= 0) break;
    const content = message.content.slice(-remaining);
    result.push({ ...message, content });
    totalChars += content.length;
  }
  return result.reverse();
}

export function loadConversationHistory(storage?: ConversationStorage): ConversationLoadResult {
  try {
    const target = storage ?? window.localStorage;
    const serialized = target.getItem(CONVERSATION_STORAGE_KEY);
    if (!serialized) return { messages: [] };
    const parsed: unknown = JSON.parse(serialized);
    if (!Array.isArray(parsed)) throw new Error('Saved conversation has an invalid format.');
    const messages: StoredConversationMessage[] = parsed.map((item: unknown): StoredConversationMessage => {
      if (
        typeof item !== 'object' ||
        item === null ||
        !('role' in item) ||
        (item.role !== 'user' && item.role !== 'assistant') ||
        !('content' in item) ||
        typeof item.content !== 'string' ||
        !('createdAt' in item) ||
        typeof item.createdAt !== 'string'
      ) {
        throw new Error('Saved conversation has an invalid message.');
      }
      const role: StoredConversationMessage['role'] = item.role === 'user' ? 'user' : 'assistant';
      const content = item.content.slice(0, MAX_STORED_MESSAGE_CHARS);
      return {
        role,
        content: role === 'assistant' ? finalAnswerOnly(content) : content,
        createdAt: item.createdAt
      };
    }).filter(message => message.role === 'user' || message.content.length > 0);
    return { messages: boundedMessages(messages, MAX_STORED_MESSAGES, MAX_STORED_MESSAGES * MAX_STORED_MESSAGE_CHARS) };
  } catch {
    return {
      messages: [],
      error: 'CLIRO could not read saved conversation history from this browser. Check browser storage permissions; chat can continue without saved memory.'
    };
  }
}

export function saveConversationHistory(
  messages: StoredConversationMessage[],
  storage?: ConversationStorage
): string | undefined {
  try {
    const target = storage ?? window.localStorage;
    const bounded = boundedMessages(
      messages.map(message => ({
        ...message,
        content: (message.role === 'assistant' ? finalAnswerOnly(message.content) : message.content)
          .slice(0, MAX_STORED_MESSAGE_CHARS)
      })).filter(message => message.role === 'user' || message.content.length > 0),
      MAX_STORED_MESSAGES,
      MAX_STORED_MESSAGES * MAX_STORED_MESSAGE_CHARS
    );
    target.setItem(CONVERSATION_STORAGE_KEY, JSON.stringify(bounded));
    return undefined;
  } catch {
    return 'CLIRO could not save conversation history in this browser. Chat will continue, but memory will not persist.';
  }
}

export function clearConversationHistory(storage?: ConversationStorage): string | undefined {
  try {
    (storage ?? window.localStorage).removeItem(CONVERSATION_STORAGE_KEY);
    return undefined;
  } catch {
    return 'CLIRO could not clear saved conversation history from this browser.';
  }
}

export function latestConversationTurn<T extends { role: string }>(messages: T[]): T[] {
  let latestUserIndex = messages.length - 1;
  while (latestUserIndex >= 0 && messages[latestUserIndex].role !== 'user') {
    latestUserIndex -= 1;
  }
  return latestUserIndex < 0 ? [] : messages.slice(latestUserIndex);
}

export function conversationContext(
  messages: StoredConversationMessage[],
  latestPrompt?: string
): Array<Pick<StoredConversationMessage, 'role' | 'content'>> {
  if (latestPrompt !== undefined) {
    const prompt = latestPrompt.trim();
    const isShortQuestion = prompt.split(/\s+/).length <= 3 && SHORT_FOLLOWUP_PATTERN.test(prompt);
    if (!CONVERSATION_REFERENCE_PATTERN.test(prompt) && !isShortQuestion) return [];
  }
  return boundedMessages(messages, MAX_CONTEXT_MESSAGES, MAX_CONTEXT_CHARS)
    .map(({ role, content }) => ({ role, content }));
}
