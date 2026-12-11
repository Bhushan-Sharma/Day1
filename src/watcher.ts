// Background watcher: `npm run watcher`. Checks each active watch on its schedule and,
// when the condition is met, wakes the agent to carry out the action on its own.
import { WATCHER_TICK_SECONDS, PROVIDER, MODEL } from "./config.js";
import { watches, approvals, newId, logActivity, type Watch } from "./store.js";
import { checkCondition } from "./conditions.js";
import { createAgent } from "./agent.js";
import { notify } from "./tools/interaction.js";
import type { RunContext } from "./tools/types.js";

function isDue(w: Watch, now: number): boolean {
  if (!w.last_checked_at) return true;
  return now - Date.parse(w.last_checked_at) >= w.check_every_minutes * 60_000;
}

async function fire(w: Watch, observation: string): Promise<void> {
  logActivity(`FIRED ${w.id} "${w.title}" - ${observation}`);
  console.log(`\n🔥 Watch ${w.id} fired: ${w.title}\n   ${observation}`);

  const ctx: RunContext = {
    interactive: false,
    watchId: w.id,
    ask: async () => "",
    // Nobody is at the keyboard: park the action for approval next time the user opens the CLI.
    async confirm(summary, tool, input) {
      approvals.add({ id: newId(), tool, input, summary, created_at: new Date().toISOString(), watch_id: w.id });
      return false;
    },
  };

  const prompt =
    `[WATCH TRIGGERED]\n` +
    `Watch: ${w.title} (id ${w.id})\n` +
    `Condition is now met: ${observation}\n\n` +
    `ACTION TO CARRY OUT:\n${w.action}\n\n` +
    `CONTEXT AGREED WITH THE USER:\n${w.context}`;
  try {
    const agent = await createAgent({ ctx, verbose: true });
    const result = await agent.send(prompt);
    watches.update(w.id, { result, fired_at: new Date().toISOString() });
  } catch (e) {
    const msg = (e as Error).message;
    watches.update(w.id, { result: `Error: ${msg}`, fired_at: new Date().toISOString() });
    await notify(`Watch "${w.title}" fired but the run failed`, msg);
  }
}

async function tick(): Promise<void> {
  const now = Date.now();
  for (const w of watches.all()) {
    if (w.status !== "active") continue;
    if (w.expires_at && Date.parse(w.expires_at) < now) {
      watches.update(w.id, { status: "expired" });
      await notify("Watch expired", `"${w.title}" ended without its condition being met.`);
      continue;
    }
    if (!isDue(w, now)) continue;

    try {
      const { met, observation } = await checkCondition(w.condition);
      const risingEdge = met && !w.last_met;
      watches.update(w.id, {
        last_checked_at: new Date().toISOString(),
        last_observation: observation,
        last_met: met,
        ...(met && !w.repeat ? { status: "fired" as const } : {}),
      });
      console.log(`${new Date().toLocaleTimeString()}  [${w.id}] ${met ? "MET " : "wait"}  ${observation}`);
      if (met && (!w.repeat || risingEdge)) await fire(w, observation);
    } catch (e) {
      watches.update(w.id, { last_checked_at: new Date().toISOString(), last_observation: `check failed: ${(e as Error).message}` });
      console.error(`[${w.id}] check failed: ${(e as Error).message}`);
    }
  }
}

console.log(`👀 Watcher running (${PROVIDER}: ${MODEL}) - checking every ${WATCHER_TICK_SECONDS}s for due watches. Ctrl+C to stop.`);
for (;;) {
  await tick();
  await new Promise((r) => setTimeout(r, WATCHER_TICK_SECONDS * 1000));
}
