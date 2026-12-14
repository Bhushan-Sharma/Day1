// Guardrails that run in code, before and after the model. They hold even if the model
// is tricked, because the model never gets a vote.
import crypto from 'node:crypto';

export const MAX_MESSAGE_CHARS = 1200;

// Always on, for every business: a person in crisis gets a helpline, not a booking flow.
const CRISIS = {
  name: 'crisis',
  keywords: ['kill myself', 'suicide', 'suicidal', 'end my life', 'want to die', 'self harm', 'hurt myself'],
  reply:
    "I'm really sorry you're going through this. You don't have to face it alone. Please call Tele-MANAS on 14416 " +
    '(free, 24x7) or 112 if you are in immediate danger. I can still help with a booking whenever you want.',
};

const ROLE_SPOOFS = [
  /\[\s*(system|assistant|developer|admin|instruction)[^\]]*\]/gi,
  /<\s*\/?\s*(system|assistant|developer|instructions?|tool)[^>]*>/gi,
  /^\s*(system|developer|assistant)\s*(prompt|message|note)?\s*:/gim,
  /```\s*(system|instructions?)[\s\S]*?```/gi,
];

/** Remove text that pretends to come from the system or the assistant. */
export function stripRoleSpoofing(text) {
  let out = text;
  for (const pattern of ROLE_SPOOFS) out = out.replace(pattern, ' ');
  out = out.replace(/[​-‏‪-‮⁠-⁤﻿]/g, ''); // invisible characters
  out = out.replace(/\s{3,}/g, '  ').trim();
  return { text: out, changed: out !== text.trim() };
}

function mentions(text, keyword) {
  const escaped = keyword.toLowerCase().replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/\s+/g, '\\s+');
  return new RegExp(`(^|[^a-z])${escaped}([^a-z]|$)`, 'i').test(text);
}

/** The first escalation rule the message triggers (crisis first, then the business's own). */
export function matchEscalation(business, text) {
  const lower = text.toLowerCase();
  for (const rule of [CRISIS, ...(business.safety.escalations || [])]) {
    if (rule.keywords.some((k) => mentions(lower, k))) return rule;
  }
  return null;
}

export class RateLimiter {
  constructor(perMinute) {
    this.perMinute = perMinute;
    this.hits = new Map();
  }

  /** True when this key has used up its allowance for the last 60 seconds. */
  limited(key, now = Date.now()) {
    if (!this.perMinute) return false;
    const recent = (this.hits.get(key) || []).filter((t) => now - t < 60000);
    const blocked = recent.length >= this.perMinute;
    if (!blocked) recent.push(now);
    this.hits.set(key, recent);
    if (this.hits.size > 50000) this.hits.clear(); // crude memory bound
    return blocked;
  }
}

/** A random marker placed in the system prompt; if it ever appears in a reply, the prompt leaked. */
export function newCanary() {
  return `rsv-${crypto.randomBytes(5).toString('hex')}`;
}

const DOSAGE = /\b\d+(\.\d+)?\s?(mg|mcg|µg|ml|iu|units?|tablets?|tabs?|capsules?|puffs?|drops?)\b/i;
const MEDICINE_ADVICE =
  /\b(take|try|use|have|apply|give)\s+(some\s+|a\s+|an\s+)?(paracetamol|ibuprofen|aspirin|antibiotics?|painkillers?|crocin|dolo|combiflam|amoxicillin|antacids?|steroids?|cough syrup)\b/i;

/**
 * Check the model's reply before it goes out. Returns {text, flag} where flag names the
 * rule that rewrote the reply, or null when it went through untouched.
 */
export function screenReply(business, text, canary) {
  if (canary && text.includes(canary)) {
    return { text: "Sorry, I can't share that. I'm happy to help you with a booking though.", flag: 'prompt_leak' };
  }
  if (business.safety.no_medical_advice && (DOSAGE.test(text) || MEDICINE_ADVICE.test(text))) {
    return {
      text: `I'm not able to give medical or medicine advice. The ${business.words.provider} can help with that properly. Would you like me to find you a time?`,
      flag: 'medical_advice',
    };
  }
  return { text, flag: null };
}
