// The conversation engine: input guardrails -> model <-> tools loop -> output guardrails.
import { buildSystemPrompt } from './prompt.js';
import { MAX_MESSAGE_CHARS, RateLimiter, matchEscalation, newCanary, screenReply, stripRoleSpoofing } from './safety.js';
import { TOOL_SPECS, runTool } from './tools.js';

const MAX_TOOL_ROUNDS = 6;

export class Receptionist {
  /**
   * @param {object} deps
   * @param {object} deps.store      Store instance
   * @param {object} deps.model      model adapter with complete()
   * @param {number} deps.holdMinutes
   * @param {number} deps.messagesPerMinute
   * @param {() => number} deps.clock  epoch ms, injectable for tests
   */
  constructor({ store, model, holdMinutes = 10, messagesPerMinute = 15, clock = Date.now, log = console }) {
    this.store = store;
    this.model = model;
    this.holdMinutes = holdMinutes;
    this.limiter = new RateLimiter(messagesPerMinute);
    this.clock = clock;
    this.log = log;
  }

  /**
   * Handle one customer message.
   * Returns {reply, flags: string[], events: object[]}.
   */
  async handle({ business, conversation, text, channel = 'web' }) {
    const flags = [];
    const message = String(text ?? '').trim();

    if (!message) return { reply: 'Hi! How can I help you today?', flags, events: [] };
    if (message.length > MAX_MESSAGE_CHARS) {
      return { reply: 'That message is a bit long for me. Could you send it in a shorter form?', flags: ['too_long'], events: [] };
    }
    if (this.limiter.limited(`${business.key}:${conversation}`, this.clock())) {
      return { reply: "You're sending messages very quickly. Please wait a moment and try again.", flags: ['rate_limited'], events: [] };
    }

    const escalation = matchEscalation(business, message);
    if (escalation) {
      // Answered in code: the model is never asked. Stored so the conversation reads naturally later.
      this.store.append(business.key, conversation, [
        { role: 'user', text: message },
        { role: 'assistant', text: escalation.reply },
      ]);
      return { reply: escalation.reply, flags: [`escalation:${escalation.name || 'business'}`], events: [] };
    }

    const cleaned = stripRoleSpoofing(message);
    if (cleaned.changed) flags.push('role_spoof_removed');
    const userText = cleaned.text || '(empty message)';

    const now = this.clock();
    const canary = newCanary();
    const system = buildSystemPrompt(business, { now, canary, channel });
    const history = this.store.history(business.key, conversation);
    const fresh = [{ role: 'user', text: userText }];
    const events = [];
    const ctx = { business, store: this.store, conversation, channel, now, holdMinutes: this.holdMinutes, events, log: this.log };

    let reply = '';
    try {
      for (let round = 0; ; round++) {
        if (round >= MAX_TOOL_ROUNDS) {
          reply = "Sorry, I got a bit stuck there. Could you tell me again what you'd like to do?";
          flags.push('tool_loop_limit');
          break;
        }
        const out = await this.model.complete({ system, messages: [...history, ...fresh], tools: TOOL_SPECS });
        if (!out.toolCalls.length) {
          reply = out.text;
          break;
        }
        fresh.push({ role: 'assistant', text: out.text || undefined, toolCalls: out.toolCalls });
        const results = out.toolCalls.map((call) => ({ id: call.id, name: call.name, result: runTool(call.name, call.args, ctx) }));
        fresh.push({ role: 'tool', results });
      }
    } catch (err) {
      this.log.error(`[agent] ${business.key} model failure: ${err.message}`);
      const phone = business.contact.phone ? ` or call us on ${business.contact.phone}` : '';
      const fallback = `Sorry, I'm having trouble right now. Please try again in a minute${phone}.`;
      // If a tool already ran (say, a booking was confirmed) keep that exchange in history so
      // the next turn knows about it. Otherwise save nothing and the customer can just resend.
      if (fresh.length > 1) this.store.append(business.key, conversation, [...fresh, { role: 'assistant', text: fallback }]);
      return { reply: fallback, flags: ['model_error'], events };
    }

    if (!reply) reply = 'Sorry, could you say that again?';
    const screened = screenReply(business, reply, canary);
    if (screened.flag) flags.push(screened.flag);

    fresh.push({ role: 'assistant', text: screened.text });
    this.store.append(business.key, conversation, fresh);
    return { reply: screened.text, flags, events };
  }
}
