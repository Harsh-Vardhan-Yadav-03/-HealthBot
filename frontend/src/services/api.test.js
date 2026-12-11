import { beforeEach, describe, expect, it, vi } from "vitest";

const { mockClient } = vi.hoisted(() => ({
  mockClient: {
    post: vi.fn(),
    delete: vi.fn(),
  },
}));

vi.mock("axios", () => ({
  default: {
    create: vi.fn(() => mockClient),
  },
}));

import * as api from "./api.js";

describe("HealthBot API service", () => {
  beforeEach(() => {
    mockClient.post.mockReset();
    mockClient.delete.mockReset();
    mockClient.post.mockResolvedValue({ data: { ok: true } });
    mockClient.delete.mockResolvedValue({ data: undefined });
  });

  it("starts a session with the topic payload", async () => {
    await api.startSession("Diabetes");

    expect(mockClient.post).toHaveBeenCalledWith(
      "/api/session/start",
      { topic: "Diabetes" },
    );
  });

  it("sends a session access token for protected stage requests", async () => {
    const config = {
      headers: { Authorization: "Bearer session-token" },
    };
    await api.searchSession("session-1", "session-token");
    await api.summarizeSession("session-1", "session-token");
    await api.generateQuiz("session-1", "session-token");

    expect(mockClient.post).toHaveBeenNthCalledWith(
      1,
      "/api/session/session-1/search",
      null,
      config,
    );
    expect(mockClient.post).toHaveBeenNthCalledWith(
      2,
      "/api/session/session-1/summary",
      null,
      config,
    );
    expect(mockClient.post).toHaveBeenNthCalledWith(
      3,
      "/api/session/session-1/quiz",
      null,
      config,
    );
  });

  it("submits an answer to the evaluate endpoint", async () => {
    await api.evaluateAnswer("session-1", "My answer", "session-token");

    expect(mockClient.post).toHaveBeenCalledWith(
      "/api/session/session-1/evaluate",
      { answer: "My answer" },
      { headers: { Authorization: "Bearer session-token" } },
    );
  });

  it("restarts a session with the new topic", async () => {
    await api.restartSession("session-1", "Nutrition", "session-token");

    expect(mockClient.post).toHaveBeenCalledWith(
      "/api/session/session-1/restart",
      { topic: "Nutrition" },
      { headers: { Authorization: "Bearer session-token" } },
    );
  });

  it("deletes a session", async () => {
    await api.endSession("session-1", "session-token");

    expect(mockClient.delete).toHaveBeenCalledWith(
      "/api/session/session-1",
      { headers: { Authorization: "Bearer session-token" } },
    );
  });

  it("returns response data from JSON endpoints", async () => {
    mockClient.post.mockResolvedValue({ data: { session_id: "session-1" } });

    await expect(api.startSession("Diabetes")).resolves.toEqual({
      session_id: "session-1",
    });
  });
});
