import assert from 'node:assert/strict';
import test from 'node:test';
import { AnthropicModel, toAnthropicMessages } from '../src/llm/anthropic.js';
import { GeminiModel, toGeminiContents } from '../src/llm/gemini.js';
import { OpenAIModel, toOpenAIMessages } from '../src/llm/openai.js';

const HISTORY = [
  { role: 'user', text: 'hi' },
  { role: 'assistant', toolCalls: [{ id: 'call_1', name: 'list_services', args: {} }] },
  { role: 'tool', results: [{ id: 'call_1', name: 'list_services', result: { ok: true } }] },
  { role: 'assistant', text: 'We do haircuts.' },
  { role: 'user', text: 'great' },
];
const TOOLS = [{ name: 'list_services', description: 'x', parameters: { type: 'object', properties: {} } }];

function fakeFetch(response, seen) {
  return async (url, init) => {
    seen.push({ url, init, body: JSON.parse(init.body) });
    return { ok: true, status: 200, text: async () => JSON.stringify(response) };
  };
}

test('gemini: history mapping and function call parsing', async () => {
  const contents = toGeminiContents(HISTORY);
  assert.equal(contents[1].role, 'model');
  assert.equal(contents[1].parts[0].thoughtSignature, 'skip_thought_signature_validator');
  assert.equal(contents[2].parts[0].functionResponse.name, 'list_services');

  const seen = [];
  const model = new GeminiModel({
    apiKey: 'k',
    model: 'm',
    fetchImpl: fakeFetch({ candidates: [{ content: { parts: [{ functionCall: { name: 'find_slots', args: { date: '2026-12-15' } }, thoughtSignature: 'sig' }] } }] }, seen),
  });
  const out = await model.complete({ system: 'sys', messages: HISTORY, tools: TOOLS });
  assert.equal(out.toolCalls[0].name, 'find_slots');
  assert.equal(out.toolCalls[0].meta.thoughtSignature, 'sig');
  assert.equal(seen[0].body.systemInstruction.parts[0].text, 'sys');
  assert.equal(seen[0].init.headers['x-goog-api-key'], 'k');
});

test('gemini: falls back to the backup model when overloaded', async () => {
  const urls = [];
  const fetchImpl = async (url) => {
    urls.push(url);
    if (urls.length === 1) return { ok: false, status: 503, text: async () => 'busy' };
    return { ok: true, status: 200, text: async () => JSON.stringify({ candidates: [{ content: { parts: [{ text: 'hello' }] } }] }) };
  };
  const model = new GeminiModel({ apiKey: 'k', model: 'main', backupModels: ['backup'], fetchImpl });
  assert.equal((await model.complete({ system: '', messages: HISTORY, tools: TOOLS })).text, 'hello');
  assert.match(urls[1], /backup/);
});

test('anthropic: tool_use / tool_result mapping', async () => {
  const msgs = toAnthropicMessages(HISTORY);
  assert.deepEqual(msgs.map((m) => m.role), ['user', 'assistant', 'user', 'assistant', 'user']);
  assert.equal(msgs[1].content[0].type, 'tool_use');
  assert.equal(msgs[2].content[0].tool_use_id, 'call_1');

  const seen = [];
  const model = new AnthropicModel({ apiKey: 'k', model: 'claude-x', fetchImpl: fakeFetch({ content: [{ type: 'tool_use', id: 'toolu_1', name: 'list_services', input: {} }], stop_reason: 'tool_use' }, seen) });
  const out = await model.complete({ system: 'sys', messages: HISTORY, tools: TOOLS });
  assert.equal(out.toolCalls[0].id, 'toolu_1');
  assert.equal(seen[0].body.tools[0].input_schema.type, 'object');
  assert.equal(seen[0].init.headers['anthropic-version'], '2023-06-01');
});

test('openai: tool_calls mapping', async () => {
  const msgs = toOpenAIMessages('sys', HISTORY);
  assert.equal(msgs[0].role, 'system');
  assert.equal(msgs[2].tool_calls[0].function.name, 'list_services');
  assert.equal(msgs[3].role, 'tool');

  const seen = [];
  const model = new OpenAIModel({
    apiKey: 'k',
    model: 'gpt-x',
    baseUrl: 'https://example.test/v1',
    fetchImpl: fakeFetch({ choices: [{ message: { content: null, tool_calls: [{ id: 'c9', type: 'function', function: { name: 'list_services', arguments: '{}' } }] } }] }, seen),
  });
  const out = await model.complete({ system: 'sys', messages: HISTORY, tools: TOOLS });
  assert.equal(out.toolCalls[0].id, 'c9');
  assert.equal(seen[0].url, 'https://example.test/v1/chat/completions');
});
