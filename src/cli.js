// Chat with a business in the terminal: npm run chat -- <business-key>
import readline from 'node:readline/promises';
import { Receptionist } from './agent.js';
import { BusinessRegistry } from './business.js';
import { settings } from './config.js';
import { Store } from './db.js';
import { createModel } from './llm/index.js';

const registry = new BusinessRegistry(settings.businessDir);
const key = process.argv[2];
const business = key ? registry.get(key) : registry.all()[0];
if (!business) {
  console.error(`No business "${key}". Available: ${registry.all().map((b) => b.key).join(', ')}`);
  process.exit(1);
}

const receptionist = new Receptionist({ store: new Store(settings.dbFile), model: createModel(), holdMinutes: settings.holdMinutes, messagesPerMinute: 0 });
const conversation = `cli:${Date.now()}`;
const rl = readline.createInterface({ input: process.stdin, output: process.stdout });
console.log(`Chatting with ${business.assistant_name} at ${business.name}. Type "exit" to quit.\n`);

while (true) {
  const text = await rl.question('you > ');
  if (['exit', 'quit'].includes(text.trim().toLowerCase())) break;
  const out = await receptionist.handle({ business, conversation, text, channel: 'cli' });
  console.log(`\n${business.assistant_name} > ${out.reply}${out.flags.length ? `\n  [${out.flags.join(', ')}]` : ''}\n`);
}
rl.close();
