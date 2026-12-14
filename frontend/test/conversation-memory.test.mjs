import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import ts from 'typescript';

const source = await readFile(new URL('../src/conversationMemory.ts', import.meta.url), 'utf8');
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 }
}).outputText;
const moduleUrl = `data:text/javascript;base64,${Buffer.from(compiled).toString('base64')}`;
const {
  clearConversationHistory,
  conversationContext,
  CONVERSATION_STORAGE_KEY,
  latestConversationTurn,
  loadConversationHistory,
  saveConversationHistory
} = await import(moduleUrl);

class MemoryStorage {
  values = new Map();

  getItem(key) {
    return this.values.get(key) ?? null;
  }

  setItem(key, value) {
    this.values.set(key, value);
  }

  removeItem(key) {
    this.values.delete(key);
  }
}

test('conversation survives reload and keeps its complete transcript for History', () => {
  const storage = new MemoryStorage();
  const messages = [
    { role: 'user', content: 'My project is called CLIRO.', createdAt: '2026-12-04T10:00:00Z' },
    { role: 'assistant', content: 'Understood.', createdAt: '2026-12-04T10:00:01Z' }
  ];

  assert.equal(saveConversationHistory(messages, storage), undefined);
  assert.deepEqual(loadConversationHistory(storage).messages, messages);
  assert.deepEqual(conversationContext(messages), [
    { role: 'user', content: 'My project is called CLIRO.' },
    { role: 'assistant', content: 'Understood.' }
  ]);
});

test('active chat shows only the latest exchange while History retains earlier turns', () => {
  const messages = [
    { role: 'user', content: 'First question', createdAt: '2026-12-04T10:00:00Z' },
    { role: 'assistant', content: 'First answer', createdAt: '2026-12-04T10:00:01Z' },
    { role: 'user', content: 'Second question', createdAt: '2026-12-04T10:00:02Z' },
    { role: 'assistant', content: 'Second answer', createdAt: '2026-12-04T10:00:03Z' }
  ];

  assert.deepEqual(latestConversationTurn(messages), messages.slice(2));
  assert.deepEqual(latestConversationTurn([]), []);
});

test('conversation context is bounded and removes reasoning from old assistant messages', () => {
  const messages = Array.from({ length: 25 }, (_, index) => ({
    role: 'user',
    content: `Message ${index}`,
    createdAt: '2026-12-04T10:00:00Z'
  }));
  assert.equal(conversationContext(messages).length, 20);
  assert.equal(conversationContext(messages)[0].content, 'Message 5');

  const storage = new MemoryStorage();
  storage.setItem(CONVERSATION_STORAGE_KEY, JSON.stringify([
    { role: 'user', content: 'Question', createdAt: '2026-12-04T10:00:00Z' },
    { role: 'assistant', content: 'Old hidden reasoning</think>Useful answer.', createdAt: '2026-12-04T10:00:01Z' }
  ]));
  assert.equal(loadConversationHistory(storage).messages[1].content, 'Useful answer.');
});

test('conversation context is sent for follow-ups but omitted for standalone questions', () => {
  const messages = [
    { role: 'user', content: 'What is Python?', createdAt: '2026-12-04T10:00:00Z' },
    { role: 'assistant', content: 'A programming language.', createdAt: '2026-12-04T10:00:01Z' }
  ];

  assert.deepEqual(conversationContext(messages, 'Where is it used?'), [
    { role: 'user', content: 'What is Python?' },
    { role: 'assistant', content: 'A programming language.' }
  ]);
  assert.deepEqual(conversationContext(messages, 'Say a few things about AI.'), []);
});

test('conversation history drops untagged assistant reasoning', () => {
  const storage = new MemoryStorage();
  storage.setItem(CONVERSATION_STORAGE_KEY, JSON.stringify([
    { role: 'user', content: 'What did I ask earlier?', createdAt: '2026-12-04T10:00:00Z' },
    {
      role: 'assistant',
      content: "Okay, let's see. The user asked what they asked earlier.",
      createdAt: '2026-12-04T10:00:01Z'
    }
  ]));

  assert.deepEqual(loadConversationHistory(storage).messages, [
    { role: 'user', content: 'What did I ask earlier?', createdAt: '2026-12-04T10:00:00Z' }
  ]);
});

test('local storage failures are visible', () => {
  const messages = Array.from({ length: 25 }, (_, index) => ({
    role: 'user',
    content: `Message ${index}`,
    createdAt: '2026-12-04T10:00:00Z'
  }));
  const blockedStorage = {
    getItem() { throw new Error('blocked'); },
    setItem() { throw new Error('blocked'); },
    removeItem() { throw new Error('blocked'); }
  };
  assert.match(loadConversationHistory(blockedStorage).error, /could not read saved conversation/i);
  assert.match(saveConversationHistory(messages, blockedStorage), /could not save conversation/i);
  assert.match(clearConversationHistory(blockedStorage), /could not clear saved conversation/i);
});

test('new session clears the persisted conversation', () => {
  const storage = new MemoryStorage();
  saveConversationHistory([
    { role: 'user', content: 'Hello', createdAt: '2026-12-04T10:00:00Z' }
  ], storage);

  assert.equal(clearConversationHistory(storage), undefined);
  assert.equal(storage.getItem(CONVERSATION_STORAGE_KEY), null);
  assert.deepEqual(loadConversationHistory(storage).messages, []);
});
