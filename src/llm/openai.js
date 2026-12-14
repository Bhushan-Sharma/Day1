// OpenAI (or any OpenAI-compatible server, e.g. a local model) via Chat Completions with tools.
import { ModelError, postJson } from './common.js';

export function toOpenAIMessages(system, messages) {
  const out = [{ role: 'system', content: system }];
  for (const m of messages) {
    if (m.role === 'user') out.push({ role: 'user', content: m.text });
    else if (m.role === 'tool') {
      for (const r of m.results) out.push({ role: 'tool', tool_call_id: r.id, content: JSON.stringify(r.result) });
    } else {
      const msg = { role: 'assistant', content: m.text || null };
      if (m.toolCalls?.length) {
        msg.tool_calls = m.toolCalls.map((tc) => ({ id: tc.id, type: 'function', function: { name: tc.name, arguments: JSON.stringify(tc.args || {}) } }));
      }
      out.push(msg);
    }
  }
  return out;
}

export function fromOpenAIResponse(data) {
  const msg = data?.choices?.[0]?.message;
  if (!msg) throw new ModelError('OpenAI returned no message', { retryable: true });
  const toolCalls = (msg.tool_calls || []).map((tc) => {
    let args = {};
    try {
      args = JSON.parse(tc.function.arguments || '{}');
    } catch {
      args = {};
    }
    return { id: tc.id, name: tc.function.name, args };
  });
  return { text: (msg.content || '').trim(), toolCalls };
}

export class OpenAIModel {
  constructor({ apiKey, model, baseUrl, fetchImpl = fetch }) {
    if (!apiKey) throw new Error('OPENAI_API_KEY is not set');
    if (!model) throw new Error('OPENAI_MODEL is not set');
    this.name = 'openai';
    this.apiKey = apiKey;
    this.model = model;
    this.baseUrl = baseUrl.replace(/\/$/, '');
    this.fetch = fetchImpl;
  }

  async complete({ system, messages, tools }) {
    const data = await postJson(
      this.fetch,
      `${this.baseUrl}/chat/completions`,
      { authorization: `Bearer ${this.apiKey}` },
      {
        model: this.model,
        messages: toOpenAIMessages(system, messages),
        tools: tools.map((t) => ({ type: 'function', function: { name: t.name, description: t.description, parameters: t.parameters } })),
      }
    );
    return fromOpenAIResponse(data);
  }
}
