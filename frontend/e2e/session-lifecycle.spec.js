import { expect, test } from "@playwright/test";

import {
  readBackendState,
  reachQuiz,
  resetBackend,
  startTopic,
  submitAnswer,
} from "./helpers.js";

test.beforeEach(async ({ request }) => {
  await resetBackend(request);
});

test.afterEach(async ({ request }) => {
  await resetBackend(request);
});

async function completeQuiz(page) {
  const continueButton = page.getByRole("button", {
    name: /Continue to comprehension quiz/i,
  });
  if (await continueButton.isVisible()) {
    await continueButton.click();
  }
  await expect(page.getByText(
    "Which two values are used in a blood pressure reading?",
  )).toBeVisible();
  await submitAnswer(page, "Systolic and diastolic values.");
}

async function restartFromResults(page, topic) {
  await page.getByRole("button", { name: /Learn Another Topic/i }).click();
  const restarted = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname.endsWith("/restart"),
  );
  await page.getByRole("textbox", {
    name: "What would you like to learn about?",
  }).fill(topic);
  await page.getByRole("button", { name: /Start Learning/i }).click();
  const response = await restarted;
  expect(response.status()).toBe(200);
  await expect(page.locator(".summary-card")).toBeVisible();
  return response.json();
}

test("restarts repeatedly with new IDs and exits to the initial state", async ({
  page,
  request,
}) => {
  await reachQuiz(page);
  const initialState = await readBackendState(request);
  const initialId = initialState.sessions[0].session_id;
  await completeQuiz(page);

  const firstRestart = await restartFromResults(page, "Nutrition");
  expect(firstRestart.session_id).not.toBe(initialId);
  await expect(page.getByRole("heading", {
    name: "Nutrition",
    level: 1,
  })).toBeVisible();
  await completeQuiz(page);

  const secondRestart = await restartFromResults(page, "Diabetes");
  expect(secondRestart.session_id).not.toBe(firstRestart.session_id);
  await expect(page.getByRole("heading", {
    name: "Diabetes",
    level: 1,
  })).toBeVisible();

  const deleteResponse = page.waitForResponse(
    (response) =>
      response.request().method() === "DELETE" &&
      new URL(response.url()).pathname.endsWith(
        `/session/${secondRestart.session_id}`,
      ),
  );
  await page.getByRole("button", { name: /^Exit$/i }).click();
  expect((await deleteResponse).status()).toBe(204);
  await expect(page.getByRole("textbox", {
    name: "What would you like to learn about?",
  })).toBeVisible();

  await page.getByRole("button", { name: "Go to HealthBot home" }).click();
  await page.getByRole("button", { name: "Go to HealthBot home" }).click();
  await expect(page.getByRole("heading", {
    name: /Understand health topics/,
  })).toBeVisible();

  const finalState = await readBackendState(request);
  expect(finalState.sessions).toEqual([]);
  expect(finalState.calls.session_restart).toBe(2);
  expect(finalState.calls.session_delete).toBe(1);
});

test("does not let a late restart response replace a newer session", async ({
  page,
  request,
}) => {
  await reachQuiz(page);
  const initialState = await readBackendState(request);
  const initialId = initialState.sessions[0].session_id;
  await completeQuiz(page);
  await page.getByRole("button", { name: /Learn Another Topic/i }).click();

  const restartResponse = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname.endsWith("/restart"),
  );
  const staleCleanup = page.waitForResponse(
    (response) =>
      response.request().method() === "DELETE" &&
      new URL(response.url()).pathname.startsWith("/api/session/"),
  );
  await page.getByRole("textbox", {
    name: "What would you like to learn about?",
  }).fill("Nutrition");
  const pendingStart = page.getByRole("button", { name: /Start Learning/i });
  await pendingStart.click();
  await expect(pendingStart).toBeDisabled();

  await page.getByRole("button", { name: "Go to HealthBot home" }).click();
  const newerSession = await startTopic(page, "Asthma");
  await expect(page.locator(".summary-card"))
    .toContainText("Asthma: This educational summary");

  const lateRestart = await restartResponse;
  expect(lateRestart.status()).toBe(200);
  const restartedSession = await lateRestart.json();
  expect(restartedSession.session_id).not.toBe(initialId);
  expect(restartedSession.session_id).not.toBe(newerSession.session_id);
  expect((await staleCleanup).status()).toBe(204);

  await expect(page.getByRole("heading", {
    name: "Asthma",
    level: 1,
  })).toBeVisible();
  await expect(page.getByRole("heading", {
    name: "Nutrition",
    level: 1,
  })).toHaveCount(0);

  const finalState = await readBackendState(request);
  expect(finalState.sessions).toEqual([
    expect.objectContaining({
      session_id: newerSession.session_id,
      topic: "Asthma",
    }),
  ]);
});
