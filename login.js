// One-time Google sign-in. Run: npm run login
// Prints a link; open it, sign in with your Gmail, allow access.
// A token.json is saved so the server can use your calendar from then on.
import "dotenv/config";
import fs from "node:fs/promises";
import http from "node:http";
import { exec } from "node:child_process";
import { google } from "googleapis";

const CREDENTIALS_PATH = process.env.GOOGLE_OAUTH_CLIENT_FILE || "./oauth-client.json";
const TOKEN_PATH = process.env.GOOGLE_TOKEN_FILE || "./token.json";
const PORT = 53682;
const REDIRECT = `http://localhost:${PORT}/oauth2callback`;

const keys = JSON.parse(await fs.readFile(CREDENTIALS_PATH, "utf8"));
const key = keys.installed || keys.web;
const oauth = new google.auth.OAuth2(key.client_id, key.client_secret, REDIRECT);

const url = oauth.generateAuthUrl({
  access_type: "offline",
  prompt: "consent", // always return a refresh token
  scope: ["https://www.googleapis.com/auth/calendar"],
});

const server = http.createServer(async (req, res) => {
  const u = new URL(req.url, REDIRECT);
  if (u.pathname !== "/oauth2callback") return res.end();
  const err = u.searchParams.get("error");
  if (err) {
    res.end(`Sign-in failed: ${err}. You can close this tab.`);
    console.error("Sign-in failed:", err);
    process.exit(1);
  }
  try {
    const { tokens } = await oauth.getToken(u.searchParams.get("code"));
    await fs.writeFile(
      TOKEN_PATH,
      JSON.stringify({
        type: "authorized_user",
        client_id: key.client_id,
        client_secret: key.client_secret,
        refresh_token: tokens.refresh_token,
      }),
      { mode: 0o600 }
    );
    res.end("Signed in! You can close this tab and go back to the chat.");
    console.log(`Signed in. Saved ${TOKEN_PATH}. You can now run: npm start`);
    process.exit(0);
  } catch (e) {
    res.end("Sign-in failed: " + e.message);
    console.error("Token exchange failed:", e.message);
    process.exit(1);
  }
});

server.listen(PORT, () => {
  console.log("\nOpen this link in the browser where your Gmail is signed in:\n");
  console.log(url + "\n");
  exec(`open "${url}"`); // try to open it automatically (macOS)
});
