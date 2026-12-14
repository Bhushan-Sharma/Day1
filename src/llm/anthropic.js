// Anthropic Claude over the Messages API with tool use.
import { ModelError, postJson } from './common.js';

export function toAnthropicMessages(messages) {
  const out = [];
  const push = (role, content) => {
    const last = out[out.length - 1];
    // The API wants alternating turns; merge neighbours with the same role.
    if (last && last.role === role) last.content.push(...content);
    else out.push({ role, content: [...content] });
  };
  for (const m of messages) {
    if (m.role === 'user') push('user', [{ type: 'text', text: m.text }]);
    else if (m.role === 'tool') {
      push('user', m.results.map((r) => ({ type: 'tool_result', tool_use_id: r.id, content: JSON.stringify(r.result) })));
    } else {
      const content = [];
      if (m.text) content.push({ type: 'text', text: m.text });
      for (const tc of m.toolCalls || []) content.push({ type: 'tool_use', id: tc.id, name: tc.name, input: tc.args || {} });
      if (content.length) push('assistant', content);
    }
  }
  return out;
}

export function fromAnthropicResponse(data) {
  const blocks = data?.content || [];
  const text = blocks.filter((b) => b.type === 'text').map((b) => b.text).join('').trim();
  const toolCalls = blocks.filter((b) => b.type === 'tool_use').map((b) => ({ id: b.id, name: b.name, args: b.input || {} }));
  if (!text && !toolCalls.length) throw new ModelError(`Claude returned no content (${data?.stop_reason})`, { retryable: true });
  return { text, toolCalls };
}

export class AnthropicModel {
  constructor({ apiKey, model, fetchImpl = fetch }) {
    if (!apiKey) throw new Error('ANTHROPIC_API_KEY is not set');
    this.name = 'anthropic';
    this.apiKey = apiKey;
    this.model = model;
    this.fetch = fetchImpl;
  }

  async complete({ system, messages, tools }) {
    const data = await postJson(
      this.fetch,
      'https://api.anthropic.com/v1/messages',
      { 'x-api-key': this.apiKey, 'anthropic-version': '2023-06-01' },
      {
        model: this.model,
        max_tokens: 1024,
        system,
        messages: toAnthropicMessages(messages),
        tools: tools.map((t) => ({ name: t.name, description: t.description, input_schema: t.parameters })),
      }
    );
    return fromAnthropicResponse(data);
  }
}
