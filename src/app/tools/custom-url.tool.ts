import { AgentTool, input } from './agent-tool';

export const customUrlTool: AgentTool = {
  description: 'Fetch JSON from a public HTTPS URL explicitly supplied in the latest user message. The endpoint must support browser CORS.',
  properties: { url: { type: 'string', description: 'The exact public HTTPS URL supplied by the user' } },
  required: ['url'],
  status: () => 'Fetching data from the supplied URL…',
  async execute(args) {
    const url = new URL(input(args, 'url'));
    if (url.protocol !== 'https:' || url.username || url.password) {
      throw new Error('Supply a public HTTPS URL without credentials.');
    }
    const response = await fetch(url, {
      credentials: 'omit',
      redirect: 'error',
      referrerPolicy: 'no-referrer',
      signal: AbortSignal.timeout(12000),
      headers: { Accept: 'application/json' },
    });
    if (!response.ok) throw new Error(`The endpoint returned HTTP ${response.status}.`);

    const reader = response.body?.getReader();
    if (!reader) throw new Error('The endpoint returned an empty response.');
    const decoder = new TextDecoder();
    let bytes = 0;
    let body = '';
    try {
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        bytes += value.byteLength;
        if (bytes > 16000) throw new Error('The endpoint response exceeds the 16 KB limit.');
        body += decoder.decode(value, { stream: true });
      }
      return { source: url.href, data: JSON.parse(body + decoder.decode()) };
    } finally {
      await reader.cancel().catch(() => undefined);
      reader.releaseLock();
    }
  },
};
