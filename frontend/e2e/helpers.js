import { expect } from "@playwright/test";

export const backendOrigin = "http://127.0.0.1:8000";

export async function resetBackend(request) {
  const response = await request.post(`${backendOrigin}/_e2e/reset`);
  expect(response.status()).toBe(200);
}

export async function readBackendState(request) {
  const response = await request.get(`${backendOrigin}/_e2e/state`);
  expect(response.status()).toBe(200);
  return response.json();
}

export function watchBrowser(page) {
  const errors = {
    console: [],
    page: [],
    apiRequests: [],
  };

  page.on("console", (message) => {
    if (message.type() === "error") {
      errors.console.push(message.text());
    }
  });
  page.on("pageerror", (error) => errors.page.push(error.message));
  page.on("requestfailed", (request) => {
    if (request.url().includes(":8000/")) {
      errors.apiRequests.push(
        `${request.method()} ${request.url()}: ${request.failure()?.errorText}`,
      );
    }
  });
  return errors;
}

export function expectCleanBrowser(errors) {
  expect(errors.console).toEqual([]);
  expect(errors.page).toEqual([]);
  expect(errors.apiRequests).toEqual([]);
}

export async function startTopic(page, topic) {
  const started = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname === "/api/session/start",
  );
  await page.getByRole("textbox", {
    name: "What would you like to learn about?",
  }).fill(topic);
  await page.getByRole("button", { name: /Start Learning/i }).click();
  const response = await started;
  expect(response.status()).toBe(201);
  const session = await response.json();
  expect(session.session_id).toBeTruthy();
  return session;
}

export async function reachQuiz(page, topic = "Blood pressure") {
  await page.goto("/");
  await startTopic(page, topic);
  await expect(page.locator(".summary-card")).toBeVisible();
  await page.getByRole("button", {
    name: /Continue to comprehension quiz/i,
  }).click();
  await expect(page.getByText("Preparing one comprehension question..."))
    .toBeVisible();
  await expect(page.getByText(
    "Which two values are used in a blood pressure reading?",
  )).toBeVisible();
}

export async function submitAnswer(page, answer) {
  const evaluated = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname.endsWith("/evaluate"),
  );
  await page.getByRole("textbox", { name: "Your answer" }).fill(answer);
  await page.getByRole("button", { name: /Submit Answer/i }).click();
  await expect(page.getByText("Evaluating your answer...")).toBeVisible();
  const response = await evaluated;
  expect(response.status()).toBe(200);
  await expect(page.getByRole("heading", { name: "Learning check" }))
    .toBeVisible();
}
