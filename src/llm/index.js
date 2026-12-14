import { settings } from '../config.js';
import { AnthropicModel } from './anthropic.js';
import { GeminiModel } from './gemini.js';
import { OpenAIModel } from './openai.js';

/** Build the model chosen by LLM_PROVIDER. */
export function createModel(cfg = settings) {
  switch (cfg.llmProvider) {
    case 'gemini':
      return new GeminiModel(cfg.gemini);
    case 'anthropic':
    case 'claude':
      return new AnthropicModel(cfg.anthropic);
    case 'openai':
      return new OpenAIModel(cfg.openai);
    default:
      throw new Error(`LLM_PROVIDER "${cfg.llmProvider}" is not one of gemini, openai, anthropic`);
  }
}

/** A stand-in model that plays back scripted turns. Used by the tests. */
export class ScriptedModel {
  constructor(turns) {
    this.name = 'scripted';
    this.turns = [...turns];
    this.calls = [];
  }

  async complete(request) {
    this.calls.push(structuredClone(request));
    const next = this.turns.shift();
    if (!next) throw new Error('ScriptedModel ran out of turns');
    const turn = typeof next === 'function' ? await next(request) : next;
    return { text: '', toolCalls: [], ...turn };
  }
}
