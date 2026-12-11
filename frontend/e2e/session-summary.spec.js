import { expect, test } from "@playwright/test";

import {
  expectCleanBrowser,
  readBackendState,
  resetBackend,
  startTopic,
  watchBrowser,
} from "./helpers.js";

test.beforeEach(async ({ request }) => {
  await resetBackend(request);
});

test.afterEach(async ({ request }) => {
  await resetBackend(request);
});

test("loads the home page and completes a session through evidence and summary", async ({
  page,
  request,
}) => {
  const browserErrors = watchBrowser(page);
  await page.goto("/");

  await expect(page).toHaveTitle("HealthBot | Patient Education");
  await expect(page.getByRole("heading", {
    name: /Understand health topics/,
  })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Popular topics" }))
    .toBeVisible();
  await expect(page.locator(".disclaimer"))
    .toContainText("For education only.");
  await expect(page.locator(".privacy-note"))
    .toContainText("sent to Google Gemini and Tavily");

  const searchResponse = page.waitForResponse(
    (response) => new URL(response.url()).pathname.endsWith("/search"),
  );
  const summaryResponse = page.waitForResponse(
    (response) => new URL(response.url()).pathname.endsWith("/summary"),
  );
  const startButton = page.getByRole("button", { name: /Start Learning/i });
  const started = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname === "/api/session/start",
  );
  await page.getByRole("textbox", {
    name: "What would you like to learn about?",
  }).fill("Blood pressure");
  await startButton.click();
  await expect(startButton).toBeDisabled();
  const startResponse = await started;
  expect(startResponse.status()).toBe(201);
  const session = await startResponse.json();
  expect(session.session_id).toBeTruthy();
  expect(session.access_token).toBeTruthy();

  await expect(page.getByText("Searching trusted medical information..."))
    .toBeVisible();
  const search = await searchResponse;
  expect(search.status()).toBe(200);
  expect(search.request().headers().authorization)
    .toBe(`Bearer ${session.access_token}`);
  await expect(page.getByText("Creating a patient-friendly explanation..."))
    .toBeVisible();
  const summary = await summaryResponse;
  expect(summary.status()).toBe(200);
  expect(summary.request().headers().authorization)
    .toBe(`Bearer ${session.access_token}`);

  await expect(page.locator(".summary-card"))
    .toContainText("systolic and diastolic values");
  const source = page.getByRole("link", {
    name: /Deterministic medical test evidence/,
  });
  await expect(source).toHaveAttribute(
    "href",
    "https://www.cdc.gov/healthbot-e2e-evidence",
  );

  const state = await readBackendState(request);
  expect(state.sessions).toEqual([
    expect.objectContaining({
      session_id: session.session_id,
      topic: "Blood pressure",
      stage: "summary",
    }),
  ]);
  expect(state.calls).toMatchObject({
    session_start: 1,
    tavily_search: 1,
    gemini_summary: 1,
  });
  expectCleanBrowser(browserErrors);
});
