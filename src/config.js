// Loads settings from the environment, reading a local .env file first if one exists.
// No dependency needed: the .env format here is simple KEY=value lines.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

function loadDotEnv(file) {
  if (!fs.existsSync(file)) return;
  for (const raw of fs.readFileSync(file, 'utf8').split(/\r?\n/)) {
    const line = raw.trim();
    if (!line || line.startsWith('#')) continue;
    const eq = line.indexOf('=');
    if (eq === -1) continue;
    const key = line.slice(0, eq).trim();
    let value = line.slice(eq + 1).trim();
    if ((value.startsWith('"') && value.endsWith('"')) || (value.startsWith("'") && value.endsWith("'"))) {
      value = value.slice(1, -1);
    }
    // Real environment variables win over the file.
    if (process.env[key] === undefined) process.env[key] = value;
  }
}

if (process.env.RESERVA_SKIP_DOTENV !== '1') loadDotEnv(path.join(ROOT, '.env'));

const env = (key, fallback = '') => process.env[key] ?? fallback;
const list = (value) => value.split(',').map((s) => s.trim()).filter(Boolean);

export const settings = {
  port: Number(env('PORT', '3000')),
  llmProvider: env('LLM_PROVIDER', 'gemini').toLowerCase(),
  gemini: {
    apiKey: env('GEMINI_API_KEY'),
    model: env('GEMINI_MODEL', 'gemini-flash-latest'),
    backupModels: list(env('GEMINI_BACKUP_MODELS', 'gemini-flash-lite-latest')),
  },
  openai: {
    apiKey: env('OPENAI_API_KEY'),
    model: env('OPENAI_MODEL'),
    baseUrl: env('OPENAI_BASE_URL', 'https://api.openai.com/v1'),
  },
  anthropic: {
    apiKey: env('ANTHROPIC_API_KEY'),
    model: env('ANTHROPIC_MODEL', 'claude-sonnet-5-5'),
  },
  dbFile: env('RESERVA_DB', path.join(ROOT, 'reserva.sqlite')),
  businessDir: env('RESERVA_BUSINESS_DIR', path.join(ROOT, 'businesses')),
  ownerToken: env('OWNER_TOKEN'),
  apiKey: env('API_KEY'),
  corsOrigins: list(env('CORS_ORIGINS', '*')),
  messagesPerMinute: Number(env('MESSAGES_PER_MINUTE', '15')),
  holdMinutes: Number(env('HOLD_MINUTES', '10')),
  playground: env('PLAYGROUND', '1') === '1',
  whatsapp: {
    accessToken: env('WA_ACCESS_TOKEN'),
    appSecret: env('WA_APP_SECRET'),
    verifyToken: env('WA_VERIFY_TOKEN'),
    graphVersion: env('WA_GRAPH_VERSION', 'v23.0'),
  },
};
