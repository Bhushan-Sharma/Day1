# Agent

Agent is an Angular 19 browser app for live Indian weather, appointment booking, schedule queries, and public JSON lookups. It uses standalone components, Signals, Angular HttpClient, and browser localStorage. The Angular development server serves the frontend files during development. The built app can be served by a static host.

## Run locally

1. Install Node.js 22, or use Node.js 20.11.1 or later in the 20.x series. Check your active version with `node --version`. [Angular version compatibility](https://angular.dev/reference/versions)
2. From this directory, run `npm ci`.
3. Open `src/environments/environment.ts`. If the file is missing after cloning, copy `src/environments/environment.example.ts` to that path.
4. Run `npx ng serve` or `npm start`, then open `http://localhost:4200` in an up-to-date desktop Chrome browser. In PowerShell, use `npx.cmd ng serve` if script execution is restricted.
5. Send a message. With `claudeApiKey` empty, the app uses Chrome's on-device Prompt API. Chrome may download the model on first use. Availability depends on browser support and device requirements. [Chrome built-in AI requirements](https://developer.chrome.com/docs/ai/get-started)

Claude remains optional. Setting `claudeApiKey` selects the hosted Claude model and sends chat history and tool results to Claude. Keep that configured copy private because the key is embedded in browser code. The Anthropic organization must allow direct browser access and have API credits. [Claude API authentication](https://platform.claude.com/docs/en/manage-claude/authentication)

## Try it

- Send “What’s the current weather in Nagpur?” The agent reports temperature, humidity, and condition for the matched point. For a district or state, this is one geocoded point. If Open-Meteo has no match, try a nearby city or a different spelling. [Open-Meteo geocoding](https://open-meteo.com/en/docs/geocoding-api) · [Open-Meteo forecast](https://open-meteo.com/en/docs)
- Send “Book a demo for Priya tomorrow at 2:30 PM IST, with a note to bring the slides.” Try another appointment at the same date and start time to see the conflict handling.
- Send “Show my appointments for tomorrow.” Reload and ask again to verify persistence.
- Send “Summarize the JSON at https://jsonplaceholder.typicode.com/todos/1”. The custom tool reads the exact HTTPS URL you provide. The endpoint must permit browser CORS and return at most 16 KB of JSON. URL lookups and bookings use separate chat turns.

Appointments and chat history are stored per browser profile and origin. Times and relative dates use Asia/Kolkata. Serve the app on localhost or HTTPS so browser APIs such as UUID generation and Web Locks are available.

## Add a tool

Create a TypeScript file in `src/app/tools/` that exports an `AgentTool` or a factory returning one. Define its input schema, live status text, and async executor. Add it to the map in `tool-registry.ts`. The agent exposes the schema to the selected model, dispatches the call, and returns its result.

Run `npm run build` for the static build in `dist/india-agent/browser`.
