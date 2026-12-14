import { expect, test, type Page } from "@playwright/test";

// Every test runs in a fresh browser context: a brand-new anonymous visitor.

async function sendMessage(page: Page, text: string) {
  const box = page.getByRole("textbox", { name: "Message" });
  await box.fill(text);
  await box.press("Enter");
}

test("a new visitor chats without an account and the chat is saved", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "What can I help you with?" })).toBeVisible();

  await sendMessage(page, "Hello from the browser");
  await expect(page.getByText("Scripted reply: Hello from the browser")).toBeVisible();
  await expect(page).toHaveURL(/\/c\/[0-9a-f-]{36}$/);

  const conversations = page.getByRole("navigation", { name: "Conversations" });
  await expect(conversations.getByRole("link", { name: "Scripted: Hello from the browser" })).toBeVisible();

  // Saved on the server: still there after a reload.
  await page.reload();
  await expect(page.getByText("Scripted reply: Hello from the browser")).toBeVisible();
  await expect(page.getByText("Hello from the browser", { exact: true })).toBeVisible();
});

test("the agent uses a tool and shows its activity", async ({ page }) => {
  await page.goto("/");
  await sendMessage(page, "calculate 6*7");
  await expect(page.getByText("The result is 42.")).toBeVisible();
  await expect(page.getByText("Calculating")).toBeVisible();
});

test("conversations can be renamed and deleted", async ({ page }) => {
  await page.goto("/");
  await sendMessage(page, "rename me");
  const conversations = page.getByRole("navigation", { name: "Conversations" });
  await expect(conversations.getByRole("link", { name: "Scripted: rename me" })).toBeVisible();

  page.once("dialog", (d) => d.accept("Trip ideas"));
  await conversations.getByRole("button", { name: "Rename Scripted: rename me" }).click();
  await expect(conversations.getByRole("link", { name: "Trip ideas" })).toBeVisible();

  page.once("dialog", (d) => d.accept());
  await conversations.getByRole("button", { name: "Delete Trip ideas" }).click();
  await expect(conversations.getByRole("link", { name: "Trip ideas" })).toHaveCount(0);
});

test("visitors cannot see each other's chats", async ({ page, browser }) => {
  await page.goto("/");
  await sendMessage(page, "my private note");
  await expect(page.getByText("Scripted reply: my private note")).toBeVisible();
  const url = page.url();

  const stranger = await (await browser.newContext()).newPage();
  await stranger.goto(url);
  await expect(stranger.getByText("my private note")).toHaveCount(0);
  await expect(
    stranger.getByRole("navigation", { name: "Conversations" }).getByRole("link", { name: /private note/ }),
  ).toHaveCount(0);
});

test("chat keeps working when the database is down", async ({ page }) => {
  // Simulate the outage at the session endpoint; the stateless chat endpoint is real.
  await page.route("**/api/v1/session", (route) =>
    route.fulfill({
      status: 503,
      contentType: "application/problem+json",
      body: JSON.stringify({ status: 503, title: "Service Unavailable", code: "database_unavailable" }),
    }),
  );
  await page.goto("/");
  await expect(page.getByRole("status")).toContainText("Saved chats are unavailable right now");

  await sendMessage(page, "are you still there");
  await expect(page.getByText("Scripted reply: are you still there")).toBeVisible();
});
