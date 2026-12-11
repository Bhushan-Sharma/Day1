// Interactive chat: `npm start`.
import readline from "node:readline/promises";
import { stdin, stdout } from "node:process";
import { MODEL, PROVIDER } from "./config.js";
import { createAgent } from "./agent.js";
import { approvals, memory, watches } from "./store.js";
import { toolByName } from "./tools/index.js";
import type { RunContext } from "./tools/types.js";

// A line queue (instead of rl.question) so typed-ahead or piped lines are never lost.
const rl = readline.createInterface({ input: stdin, output: stdout, terminal: stdin.isTTY });
const lines: string[] = [];
let waiting: ((line: string | null) => void) | null = null;
let closed = false;
rl.on("line", (l) => (waiting ? (waiting(l), (waiting = null)) : lines.push(l)));
rl.on("close", () => {
  closed = true;
  waiting?.(null);
});

async function prompt(text: string): Promise<string> {
  stdout.write(text);
  if (lines.length) return lines.shift()!;
  if (closed) process.exit(0);
  const line = await new Promise<string | null>((r) => (waiting = r));
  if (line === null) process.exit(0);
  return line;
}

const yes = (a: string) => /^(y|yes|ok|sure|haan|ha)$/i.test(a.trim());

const ctx: RunContext = {
  interactive: true,
  ask: (q) => prompt(`\n❓ ${q}\n> `),
  async confirm(summary) {
    return yes(await prompt(`\n🛡️  Approve: ${summary}? (y/n) `));
  },
};

/** Actions that background runs couldn't do without you. */
async function reviewApprovals(): Promise<void> {
  const pending = approvals.all();
  if (!pending.length) return console.log("No pending approvals.");
  for (const a of pending) {
    console.log(`\n⏳ [${a.id}] ${a.summary}${a.watch_id ? `  (from watch ${a.watch_id})` : ""}`);
    const ans = (await prompt("   Approve (y), reject (n), or skip for now (Enter)? ")).trim();
    if (!ans) continue;
    approvals.remove(a.id);
    if (!yes(ans)) {
      console.log("   Rejected.");
      continue;
    }
    const tool = toolByName.get(a.tool);
    const parsed = tool?.schema.safeParse(a.input);
    if (!tool || !parsed?.success) {
      console.log("   Can't run this action any more (tool or input changed).");
      continue;
    }
    console.log("   " + (await tool.run(parsed.data, ctx)));
  }
}

/** Friendly message for errors from any provider's SDK (all expose an HTTP status). */
function describeError(e: unknown): string {
  const status = (e as { status?: number }).status;
  const keyHelp = {
    openai: "Set OPENAI_API_KEY in .env.",
    gemini: "Set GEMINI_API_KEY in .env (get one free at aistudio.google.com/apikey).",
    anthropic: "Run `ant auth login`, or set ANTHROPIC_API_KEY in .env.",
  }[PROVIDER];
  if (status === 401 || /authentication|api key/i.test((e as Error).message)) return `No valid ${PROVIDER} credentials. ${keyHelp}`;
  if (status === 429 && PROVIDER === "gemini") {
    return "Gemini free-tier limit reached. Wait a minute (per-minute limit) or until tomorrow (daily limit), or turn on billing in Google AI Studio for higher limits.";
  }
  if (status === 404 && PROVIDER === "gemini") {
    return `Gemini model not found: ${(e as Error).message}\nSet GEMINI_MODEL in .env to a model your key can use (e.g. gemini-flash-latest).`;
  }
  if (status === 429) {
    const code = (e as { code?: string }).code;
    if (code === "insufficient_quota" || /quota|billing|credit/i.test((e as Error).message)) {
      return PROVIDER === "openai"
        ? "Your OpenAI account has no credit left (insufficient_quota). Add a payment method / buy credit at platform.openai.com → Settings → Billing, then try again."
        : "Your Anthropic account is out of credit. Add credit in the Claude Console (Settings → Billing), then try again.";
    }
    return `Rate limited - wait a minute and try again. (${(e as Error).message})`;
  }
  if (status) return `API error ${status}: ${(e as Error).message}`;
  return `Error: ${(e as Error).message}`;
}

function help() {
  console.log(`Commands:
  /watches    list scheduled conditional tasks
  /memory     what I remember about you
  /approvals  review actions waiting for your OK
  /new        start a fresh conversation (memory is kept)
  /exit       quit
Anything else is a request, e.g. "book me a hotel if it gets below 25 degrees".`);
}

console.log(`🤖 Smart Agent (${PROVIDER}: ${MODEL}). Type /help for commands.`);
if (approvals.all().length) {
  console.log(`\nYou have ${approvals.all().length} action(s) waiting for approval.`);
  await reviewApprovals();
}

let agent;
try {
  agent = await createAgent({ ctx, verbose: true });
} catch (e) {
  console.error(`\n${(e as Error).message}`);
  process.exit(1);
}

for (;;) {
  const line = (await prompt("\nyou › ")).trim();
  if (!line) continue;
  if (line === "/exit" || line === "/quit") break;
  if (line === "/help") { help(); continue; }
  if (line === "/new") { agent = await createAgent({ ctx, verbose: true }); console.log("Fresh conversation."); continue; }
  if (line === "/memory") { console.log(JSON.stringify(memory.all(), null, 2)); continue; }
  if (line === "/approvals") { await reviewApprovals(); continue; }
  if (line === "/watches") {
    const list = watches.all();
    if (!list.length) console.log("No watches.");
    for (const w of list) console.log(`[${w.id}] ${w.status.padEnd(9)} ${w.title}\n           last: ${w.last_observation ?? "not checked yet"}`);
    continue;
  }

  process.stdout.write("\nagent › ");
  try {
    await agent.send(line);
  } catch (e) {
    console.error(`\n${describeError(e)}`);
  }
}
rl.close();
