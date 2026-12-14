import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import test from 'node:test';
import { ScriptedModel } from '../src/llm/index.js';
import { createServer } from '../src/server.js';
import { NOW, quiet, setup } from './helpers.js';

const SETTINGS = {
  playground: false,
  ownerToken: 'owner-secret',
  apiKey: 'channel-key',
  corsOrigins: ['https://shop.example'],
  holdMinutes: 10,
  messagesPerMinute: 0,
  whatsapp: { appSecret: 'app-secret', verifyToken: 'verify-me', accessToken: 'wa-token', graphVersion: 'v23.0' },
};

async function start(turns, waPhoneId = null) {
  const { registry, store } = setup(waPhoneId ? { channels: { whatsapp_phone_id: waPhoneId } } : {});
  const model = new ScriptedModel(turns);
  const sent = [];
  const fetchImpl = async (url, init) => {
    sent.push({ url, body: JSON.parse(init.body) });
    return { ok: true, status: 200, text: async () => '{}' };
  };
  const server = createServer({ settings: SETTINGS, store, registry, model, clock: () => NOW, log: quiet, fetchImpl });
  await new Promise((r) => server.listen(0, r));
  const base = `http://127.0.0.1:${server.address().port}`;
  return { server, base, store, model, sent };
}

test('chat endpoint: browsers are kept to web: ids, trusted backends are not', async (t) => {
  const { server, base, model } = await start([{ text: 'Hi there' }, { text: 'Hello Telegram' }]);
  t.after(() => server.close());

  let res = await fetch(`${base}/api/test-salon/messages`, { method: 'POST', headers: { 'content-type': 'application/json', origin: 'https://shop.example' }, body: JSON.stringify({ conversation_id: 'tg:999', text: 'hello' }) });
  assert.equal(res.status, 200);
  assert.equal(res.headers.get('access-control-allow-origin'), 'https://shop.example');
  assert.equal((await res.json()).reply, 'Hi there');

  res = await fetch(`${base}/api/test-salon/messages`, { method: 'POST', headers: { 'content-type': 'application/json', 'x-api-key': 'channel-key' }, body: JSON.stringify({ conversation_id: 'tg:999', text: 'hello', channel: 'telegram' }) });
  assert.equal((await res.json()).reply, 'Hello Telegram');
  assert.match(model.calls[1].system, /website/); // channel other than whatsapp
});

test('chat endpoint validates input and unknown businesses', async (t) => {
  const { server, base } = await start([]);
  t.after(() => server.close());
  assert.equal((await fetch(`${base}/api/nope/messages`, { method: 'POST', body: '{}' })).status, 404);
  assert.equal((await fetch(`${base}/api/test-salon/messages`, { method: 'POST', body: '{"conversation_id":"x"}' })).status, 400);
  assert.equal((await fetch(`${base}/api/test-salon/messages`, { method: 'POST', body: 'not json' })).status, 400);
});

test('owner API needs the token and can change a booking status', async (t) => {
  const { server, base, store } = await start([]);
  t.after(() => server.close());
  store.insertBooking({ code: 'RSV-AAAAAA', business: 'test-salon', service_id: 'cut', provider_id: 'ana', date: '2026-12-15', start_min: 600, end_min: 630, block_end_min: 630, status: 'confirmed', conversation: 'web:x', customer_phone: '9811111111' });

  assert.equal((await fetch(`${base}/api/owner/test-salon/bookings`)).status, 401);
  const auth = { authorization: 'Bearer owner-secret', 'content-type': 'application/json' };
  const list = await (await fetch(`${base}/api/owner/test-salon/bookings`, { headers: auth })).json();
  assert.equal(list[0].code, 'RSV-AAAAAA');

  const res = await fetch(`${base}/api/owner/test-salon/bookings/RSV-AAAAAA`, { method: 'PATCH', headers: auth, body: JSON.stringify({ status: 'completed' }) });
  assert.equal((await res.json()).status, 'completed');
  assert.equal((await fetch(`${base}/api/owner/test-salon/bookings/RSV-AAAAAA`, { method: 'PATCH', headers: auth, body: JSON.stringify({ status: 'free' }) })).status, 400);
});

test('playground feed is hidden when playground is off', async (t) => {
  const { server, base } = await start([]);
  t.after(() => server.close());
  assert.equal((await fetch(`${base}/api/test-salon/feed`)).status, 404);
  const profile = await (await fetch(`${base}/api/test-salon/profile`)).json();
  assert.equal(profile.playground, false);
  assert.deepEqual(profile.probes, []);
});

test('whatsapp: verification, signature check, reply and duplicate suppression', async (t) => {
  const { server, base, sent, model } = await start([{ text: 'Hi from WhatsApp' }], 'PNID1');
  t.after(() => server.close());

  const ok = await fetch(`${base}/hooks/whatsapp?hub.mode=subscribe&hub.verify_token=verify-me&hub.challenge=42`);
  assert.equal(await ok.text(), '42');
  assert.equal((await fetch(`${base}/hooks/whatsapp?hub.mode=subscribe&hub.verify_token=wrong&hub.challenge=42`)).status, 403);

  const payload = JSON.stringify({
    entry: [{ changes: [{ value: { metadata: { phone_number_id: 'PNID1' }, messages: [{ id: 'wamid.1', from: '919811111111', type: 'text', text: { body: 'hi' } }] } }] }],
  });
  const sig = `sha256=${crypto.createHmac('sha256', 'app-secret').update(payload).digest('hex')}`;

  assert.equal((await fetch(`${base}/hooks/whatsapp`, { method: 'POST', body: payload, headers: { 'x-hub-signature-256': 'sha256=bad' } })).status, 401);

  for (let i = 0; i < 2; i++) {
    const res = await fetch(`${base}/hooks/whatsapp`, { method: 'POST', body: payload, headers: { 'x-hub-signature-256': sig } });
    assert.equal(res.status, 200);
  }
  await new Promise((r) => setTimeout(r, 50)); // replies go out after Meta gets its 200
  assert.equal(sent.length, 1, 'duplicate delivery must not produce a second reply');
  assert.equal(sent[0].body.to, '919811111111');
  assert.equal(sent[0].body.text.body, 'Hi from WhatsApp');
  assert.match(model.calls[0].system, /WhatsApp/);
});
