// WhatsApp Business Cloud API: webhook verification, signature check, parsing and sending.
// One webhook URL serves every business; the receiving phone_number_id picks the business
// (set "channels": {"whatsapp_phone_id": "..."} in each business profile).
import crypto from 'node:crypto';

export function verifySubscription(query, verifyToken) {
  if (verifyToken && query.get('hub.mode') === 'subscribe' && query.get('hub.verify_token') === verifyToken) {
    return query.get('hub.challenge') || '';
  }
  return null;
}

export function signatureIsValid(rawBody, header, appSecret) {
  if (!appSecret || !header || !header.startsWith('sha256=')) return false;
  const expected = Buffer.from(`sha256=${crypto.createHmac('sha256', appSecret).update(rawBody).digest('hex')}`);
  const given = Buffer.from(header);
  return expected.length === given.length && crypto.timingSafeEqual(expected, given);
}

/** Flatten a webhook payload into the customer messages it carries. */
export function incomingMessages(payload) {
  const out = [];
  for (const entry of payload?.entry || []) {
    for (const change of entry.changes || []) {
      const value = change.value || {};
      const phoneNumberId = value.metadata?.phone_number_id;
      for (const m of value.messages || []) {
        let text = null;
        if (m.type === 'text') text = m.text?.body;
        else if (m.type === 'button') text = m.button?.text;
        else if (m.type === 'interactive') text = m.interactive?.button_reply?.title || m.interactive?.list_reply?.title;
        out.push({ id: m.id, from: m.from, phoneNumberId, type: m.type, text });
      }
    }
  }
  return out;
}

export async function sendText({ accessToken, graphVersion, phoneNumberId, to, text, fetchImpl = fetch }) {
  const res = await fetchImpl(`https://graph.facebook.com/${graphVersion}/${phoneNumberId}/messages`, {
    method: 'POST',
    headers: { authorization: `Bearer ${accessToken}`, 'content-type': 'application/json' },
    body: JSON.stringify({ messaging_product: 'whatsapp', to, type: 'text', text: { body: text.slice(0, 4000), preview_url: false } }),
    signal: AbortSignal.timeout(15000),
  });
  if (!res.ok) throw new Error(`WhatsApp send failed: HTTP ${res.status} ${(await res.text()).slice(0, 200)}`);
}
