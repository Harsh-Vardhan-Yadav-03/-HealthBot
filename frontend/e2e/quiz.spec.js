import { expect, test } from "@playwright/test";

import {
  expectCleanBrowser,
  readBackendState,
  reachQuiz,
  resetBackend,
  submitAnswer,
  watchBrowser,
} from "./helpers.js";

test.beforeEach(async ({ request }) => {
  await resetBackend(request);
});

test.afterEach(async ({ request }) => {
  await resetBackend(request);
});

test("generates a quiz and grades a correct patient answer", async ({
  page,
  request,
}) => {
  const browserErrors = watchBrowser(page);
  await reachQuiz(page);

  await expect(page.getByText(
    "Which two values are used in a blood pressure reading?",
  )).toBeVisible();
  await submitAnswer(page, "The values are systolic and diastolic.");

  await expect(page.locator(".grade strong")).toHaveText("A");
  await expect(page.locator(".feedback-card"))
    .toContainText("Your answer includes both values.");
  await expect(page.locator(".points-grid"))
    .toContainText("Identified systolic and diastolic values.");

  const state = await readBackendState(request);
  expect(state.calls).toMatchObject({
    tavily_search: 1,
    gemini_summary: 1,
    gemini_quiz: 1,
    gemini_grade: 1,
  });
  expectCleanBrowser(browserErrors);
});

test("grades an incorrect answer and identifies missing information", async ({
  page,
  request,
}) => {
  const browserErrors = watchBrowser(page);
  await reachQuiz(page);
  await submitAnswer(page, "I would take medicine.");

  await expect(page.locator(".grade strong")).toHaveText("F");
  await expect(page.locator(".feedback-card"))
    .toContainText("Your answer is missing the two values.");
  await expect(page.locator(".points-grid"))
    .toContainText("Systolic and diastolic values.");

  const state = await readBackendState(request);
  expect(state.calls.gemini_grade).toBe(1);
  expectCleanBrowser(browserErrors);
});
