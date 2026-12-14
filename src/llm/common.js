// Shared pieces for the model adapters.
//
// Conversation history is stored in one neutral shape, so switching provider keeps every
// customer's ongoing chat:
//   {role: 'user', text}
//   {role: 'assistant', text?, toolCalls?: [{id, name, args, meta?}]}
//   {role: 'tool', results: [{id, name, result}]}
// Each adapter exposes: name, and complete({system, messages, tools}) -> {text, toolCalls}.
import crypto from 'node:crypto';

export class ModelError extends Error {
  constructor(message, { status = 0, retryable = false } = {}) {
    super(message);
    this.status = status;
    this.retryable = retryable;
  }
}

export const callId = () => `call_${crypto.randomBytes(6).toString('hex')}`;

export async function postJson(fetchImpl, url, headers, body, timeoutMs = 45000) {
  let res;
  try {
    res = await fetchImpl(url, {
      method: 'POST',
      headers: { 'content-type': 'application/json', ...headers },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(timeoutMs),
    });
  } catch (err) {
    throw new ModelError(`network error: ${err.message}`, { retryable: true });
  }
  const text = await res.text();
  if (!res.ok) {
    const retryable = res.status === 429 || res.status >= 500;
    throw new ModelError(`HTTP ${res.status}: ${text.slice(0, 300)}`, { status: res.status, retryable });
  }
  try {
    return JSON.parse(text);
  } catch {
    throw new ModelError('model returned invalid JSON', { retryable: true });
  }
}
