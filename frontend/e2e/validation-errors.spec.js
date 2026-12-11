import { expect, test } from "@playwright/test";

import {
  backendOrigin,
  expectCleanBrowser,
  readBackendState,
  resetBackend,
  watchBrowser,
} from "./helpers.js";

test.beforeEach(async ({ request }) => {
  await resetBackend(request);
});

test.afterEach(async ({ request }) => {
  await resetBackend(request);
});

test("rejects empty, whitespace-only, and too-short topics before sending requests", async ({
  page,
  request,
}) => {
  const browserErrors = watchBrowser(page);
  await page.goto("/");
  const topic = page.getByRole("textbox", {
    name: "What would you like to learn about?",
  });
  const start = page.getByRole("button", { name: /Start Learning/i });

  await start.click();
  await expect(page.getByText("Please enter a health topic.")).toBeVisible();
  await topic.fill("   ");
  await start.click();
  await expect(page.getByText("Please enter a health topic.")).toBeVisible();
  await topic.fill("x");
  await start.click();
  await expect(page.getByText("Please enter a health topic.")).toBeVisible();

  const state = await readBackendState(request);
  expect(state.calls.session_start).toBe(0);
  expectCleanBrowser(browserErrors);
});

test("backend rejects invalid topic payloads with HTTP 422", async ({
  request,
}) => {
  const response = await request.post(
    `${backendOrigin}/api/session/start`,
    { data: { topic: "   " } },
  );
  expect(response.status()).toBe(422);
  expect((await response.json()).detail).toBeTruthy();
});

test("displays backend 4xx details and handles network failures", async ({
  page,
}) => {
  await page.goto("/");
  await page.route("http://localhost:8000/api/session/start", (route) =>
    route.fulfill({
      status: 422,
      contentType: "application/json",
      body: JSON.stringify({ detail: "Backend rejected this topic." }),
    }),
  );
  await page.getByRole("textbox", {
    name: "What would you like to learn about?",
  }).fill("Blood pressure");
  await page.getByRole("button", { name: /Start Learning/i }).click();
  await expect(page.getByText("Backend rejected this topic.")).toBeVisible();
  await page.unrouteAll();

  await page.route("http://localhost:8000/api/session/start", (route) =>
    route.abort("failed"),
  );
  await page.getByRole("textbox", {
    name: "What would you like to learn about?",
  }).fill("Nutrition");
  await page.getByRole("button", { name: /Start Learning/i }).click();
  await expect(page.getByText(
    "We could not complete this request. Please try again.",
  )).toBeVisible();
});

test("displays a deterministic 5xx Tavily provider failure", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("textbox", {
    name: "What would you like to learn about?",
  }).fill("E2E Tavily failure");
  await page.getByRole("button", { name: /Start Learning/i }).click();

  await expect(page.getByText(
    "Medical search could not be completed: The medical search service is temporarily unavailable.",
  )).toBeVisible();
});

test("displays a deterministic 5xx Gemini provider failure", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("textbox", {
    name: "What would you like to learn about?",
  }).fill("E2E Gemini failure");
  await page.getByRole("button", { name: /Start Learning/i }).click();

  await expect(page.getByText(
    "Summary generation could not be completed. Please try again.",
  )).toBeVisible();
  await expect(page.getByText("deterministic Gemini failure"))
    .not.toBeVisible();
});
