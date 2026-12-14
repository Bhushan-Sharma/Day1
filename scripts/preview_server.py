"""No-API-key preview of the mobile app.

    .venv/bin/python scripts/preview_server.py        # then open http://127.0.0.1:8777/preview?env=auto&n=7

The LLM's decisions are scripted (the conversations from booking_agent/app/demo.py),
but the tools, guards and mock backends are real. The page plays the script by itself:
    /preview?env=auto&n=7       clinic conversation (shared portal), all 7 messages
    /preview?env=flourish&n=4   Flourish conversation, all 4 messages
    n=<k> stops after k messages, so you can tap the buttons yourself at that step.
Only scripted messages get scripted replies; anything else returns the agent's error reply.
"""
import json
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import uvicorn  # noqa: E402
from fastapi.responses import HTMLResponse  # noqa: E402

from booking_agent.app.demo import clinic_script, flourish_script  # noqa: E402
from booking_agent.app.server import STATIC, create_app  # noqa: E402
from booking_agent.config import Settings  # noqa: E402
from booking_agent.core.runtime import Clock  # noqa: E402
from booking_agent.factory import build_container  # noqa: E402

clock = Clock()
today = clock.now().date()
weekday = today + timedelta(days=1)
while weekday.weekday() > 4:  # Dr. Smith works Mon-Fri
    weekday += timedelta(days=1)
SCRIPTS = {
    "auto": clinic_script(None, weekday.isoformat()),
    "flourish": flourish_script(None, (today + timedelta(days=1)).isoformat(), (today + timedelta(days=8)).isoformat()),
}
STEPS = {text: steps for script in SCRIPTS.values() for text, steps in script}


class Puppet:
    """Replies by looking up the latest user message in the scripts (stateless, so pages can be reloaded)."""

    name = "puppet"

    async def complete(self, system, messages, tools):
        last_user = max(i for i, m in enumerate(messages) if m.role == "user")
        k = sum(1 for m in messages[last_user + 1:] if m.role == "assistant")
        steps = STEPS.get(messages[last_user].text)
        if not steps or k >= len(steps):
            raise RuntimeError("No scripted reply for this message (preview mode).")
        step = steps[k]
        return step(system, messages, tools) if callable(step) else step


container = build_container(Settings(llm_provider="puppet"), llm=Puppet(), clock=clock)
app = create_app(container)

AUTOPLAY = """
<script>
(async () => {
  const p = new URLSearchParams(location.search);
  const msgs = %s[p.get("env")] || [];
  const n = Number(p.get("n") || 0);
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const idle = async () => { await sleep(500); while (document.querySelector(".typing")) await sleep(50); };
  while (!document.querySelector(".row.agent")) await sleep(50);
  for (const m of msgs.slice(0, n)) {
    await idle(); await sleep(900);
    const input = document.getElementById("input");
    input.value = m; input.dispatchEvent(new Event("input"));
    document.getElementById("composer").requestSubmit();
  }
})();
</script>
""" % json.dumps({k: [t for t, _ in v] for k, v in SCRIPTS.items()})


@app.get("/preview")
async def preview():
    html = (STATIC / "mobile.html").read_text()
    return HTMLResponse(html.replace("</body>", AUTOPLAY + "</body>"))


if __name__ == "__main__":
    print("Preview: http://127.0.0.1:8777/preview?env=auto&n=7  |  http://127.0.0.1:8777/preview?env=flourish&n=4")
    uvicorn.run(app, host="127.0.0.1", port=8777, log_level="warning")
