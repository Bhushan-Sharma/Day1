// Google Gemini over plain REST (generateContent with function calling).
import { ModelError, callId, postJson } from './common.js';

// Gemini asks for the thought signature it attached to a function call to be sent back.
// History written by another provider has none; this documented value skips the check.
const NO_SIGNATURE = 'skip_thought_signature_validator';

export function toGeminiContents(messages) {
  const geminiIds = new Set(); // call ids Gemini itself issued; only those are echoed back
  return messages.map((m) => {
    if (m.role === 'user') return { role: 'user', parts: [{ text: m.text }] };
    if (m.role === 'tool') {
      return {
        role: 'user',
        parts: m.results.map((r) => ({
          functionResponse: { ...(geminiIds.has(r.id) ? { id: r.id } : {}), name: r.name, response: { result: r.result } },
        })),
      };
    }
    const parts = [];
    if (m.text) parts.push({ text: m.text });
    (m.toolCalls || []).forEach((tc, i) => {
      const fromGemini = Boolean(tc.meta?.geminiId);
      if (fromGemini) geminiIds.add(tc.id);
      const part = { functionCall: { ...(fromGemini ? { id: tc.id } : {}), name: tc.name, args: tc.args || {} } };
      const signature = tc.meta?.thoughtSignature || (i === 0 ? NO_SIGNATURE : null);
      if (signature) part.thoughtSignature = signature;
      parts.push(part);
    });
    return { role: 'model', parts };
  });
}

export function fromGeminiResponse(data) {
  const parts = data?.candidates?.[0]?.content?.parts || [];
  const text = parts
    .filter((p) => typeof p.text === 'string' && !p.thought)
    .map((p) => p.text)
    .join('')
    .trim();
  const toolCalls = parts
    .filter((p) => p.functionCall)
    .map((p) => ({
      id: p.functionCall.id || callId(),
      name: p.functionCall.name,
      args: p.functionCall.args || {},
      meta: {
        ...(p.thoughtSignature ? { thoughtSignature: p.thoughtSignature } : {}),
        ...(p.functionCall.id ? { geminiId: true } : {}),
      },
    }));
  if (!text && !toolCalls.length) {
    const reason = data?.candidates?.[0]?.finishReason || data?.promptFeedback?.blockReason || 'empty';
    throw new ModelError(`Gemini returned no content (${reason})`, { retryable: reason === 'empty' });
  }
  return { text, toolCalls };
}

export class GeminiModel {
  constructor({ apiKey, model, backupModels = [], fetchImpl = fetch }) {
    if (!apiKey) throw new Error('GEMINI_API_KEY is not set');
    this.name = 'gemini';
    this.apiKey = apiKey;
    this.models = [model, ...backupModels.filter((m) => m !== model)];
    this.fetch = fetchImpl;
  }

  async complete({ system, messages, tools }) {
    const body = {
      systemInstruction: { parts: [{ text: system }] },
      contents: toGeminiContents(messages),
      tools: [{ functionDeclarations: tools.map((t) => ({ name: t.name, description: t.description, parameters: t.parameters })) }],
    };
    let lastError;
    for (const model of this.models) {
      const url = `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent`;
      try {
        return fromGeminiResponse(await postJson(this.fetch, url, { 'x-goog-api-key': this.apiKey }, body));
      } catch (err) {
        lastError = err;
        if (!err.retryable) throw err; // a bad key or bad request won't improve on another model
      }
    }
    throw lastError;
  }
}
