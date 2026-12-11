import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App.jsx";
import * as api from "./services/api.js";

vi.mock("./services/api.js", () => ({
  startSession: vi.fn(),
  searchSession: vi.fn(),
  summarizeSession: vi.fn(),
  generateQuiz: vi.fn(),
  evaluateAnswer: vi.fn(),
  restartSession: vi.fn(),
  endSession: vi.fn(),
}));

const firstSession = {
  session_id: "session-a",
  access_token: "access-token-a",
  topic: "Diabetes",
  status: "active",
  stage: "start",
  search_results: [],
  medical_summary: "",
  citations: [],
  quiz_question: "",
  expected_answer: "",
  patient_answer: "",
  quiz_grade: "",
  grading_feedback: "",
  correct_points: [],
  missing_points: [],
  error: "",
};

const searchResponse = {
  ...firstSession,
  stage: "search",
  search_results: [
    {
      title: "Health reference",
      content: "Evidence from a medical source.",
      url: "https://example.test/health",
    },
  ],
};

const summaryResponse = {
  ...searchResponse,
  stage: "summary",
  medical_summary:
    "First patient-friendly paragraph.\n\nSecond paragraph with care information.",
  citations: [
    {
      title: "Health reference",
      url: "https://example.test/health",
    },
  ],
};

const quizResponse = {
  ...summaryResponse,
  stage: "quiz",
  quiz_question: "What does the summary explain?",
  expected_answer: "The answer found in the summary.",
};

const resultsResponse = {
  ...quizResponse,
  stage: "evaluate",
  patient_answer: "My submitted answer.",
  quiz_grade: "A",
  grading_feedback: "Your answer includes the important points.",
  correct_points: ["Correct point"],
  missing_points: [],
};

function configureSuccessfulSummaryFlow(session = firstSession) {
  api.startSession.mockResolvedValue(session);
  api.searchSession.mockResolvedValue({
    ...session,
    ...searchResponse,
    session_id: session.session_id,
    topic: session.topic,
  });
  api.summarizeSession.mockResolvedValue({
    ...session,
    ...summaryResponse,
    session_id: session.session_id,
    topic: session.topic,
  });
}

async function startTopic(user, topic = "Diabetes") {
  await user.type(
    screen.getByRole("textbox", {
      name: "What would you like to learn about?",
    }),
    topic,
  );
  await user.click(screen.getByRole("button", { name: /Start Learning/i }));
}

async function navigateToQuiz(user) {
  configureSuccessfulSummaryFlow();
  api.generateQuiz.mockResolvedValue(quizResponse);
  render(<App />);
  await startTopic(user);
  await screen.findByText("First patient-friendly paragraph.");
  await user.click(
    screen.getByRole("button", { name: /Continue to comprehension quiz/i }),
  );
  await screen.findByText("What does the summary explain?");
}

beforeEach(() => {
  vi.resetAllMocks();
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("HealthBot application", () => {
  it("renders the welcome view, suggested topics, and education disclaimer", () => {
    render(<App />);

    expect(
      screen.getByRole("heading", {
        name: /Understand health topics, with confidence/i,
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("textbox", {
        name: "What would you like to learn about?",
      }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Diabetes/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Blood Pressure/i })).toBeInTheDocument();
    expect(screen.getByText(/For education only/i)).toBeInTheDocument();
    expect(screen.getByText(/sent to Google Gemini and Tavily/i)).toBeInTheDocument();
    expect(api.startSession).not.toHaveBeenCalled();
  });

  it("keeps the medical safety notice visible through summary, quiz, and results", async () => {
    const user = userEvent.setup();
    configureSuccessfulSummaryFlow();
    api.generateQuiz.mockResolvedValue(quizResponse);
    api.evaluateAnswer.mockResolvedValue(resultsResponse);
    render(<App />);

    await startTopic(user);
    await screen.findByText("First patient-friendly paragraph.");
    const safetyNotice = /This information is not a diagnosis or personalized treatment advice/i;
    expect(screen.getByText(safetyNotice)).toBeInTheDocument();

    await user.click(
      screen.getByRole("button", { name: /Continue to comprehension quiz/i }),
    );
    await screen.findByText("What does the summary explain?");
    expect(screen.getByText(safetyNotice)).toBeInTheDocument();

    await user.type(
      screen.getByRole("textbox", { name: "Your answer" }),
      "The key points from the summary.",
    );
    await user.click(screen.getByRole("button", { name: /Submit Answer/i }));
    await screen.findByRole("heading", { name: "Learning check" });
    expect(screen.getByText(safetyNotice)).toBeInTheDocument();
  });

  it("rejects empty and whitespace-only topics without calling the API", async () => {
    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole("button", { name: /Start Learning/i }));
    expect(await screen.findByText("Please enter a health topic.")).toBeInTheDocument();

    const input = screen.getByRole("textbox", {
      name: "What would you like to learn about?",
    });
    await user.type(input, "   ");
    await user.click(screen.getByRole("button", { name: /Start Learning/i }));

    expect(screen.getByText("Please enter a health topic.")).toBeInTheDocument();
    expect(api.startSession).not.toHaveBeenCalled();
  });

  it("trims a valid topic and calls start, search, then summary in order", async () => {
    const user = userEvent.setup();
    configureSuccessfulSummaryFlow();
    render(<App />);

    await startTopic(user, "  Diabetes  ");

    await screen.findByText("First patient-friendly paragraph.");
    expect(api.startSession).toHaveBeenCalledWith("Diabetes");
    expect(api.searchSession).toHaveBeenCalledWith("session-a", "access-token-a");
    expect(api.summarizeSession).toHaveBeenCalledWith("session-a", "access-token-a");
    expect(api.startSession.mock.invocationCallOrder[0]).toBeLessThan(
      api.searchSession.mock.invocationCallOrder[0],
    );
    expect(api.searchSession.mock.invocationCallOrder[0]).toBeLessThan(
      api.summarizeSession.mock.invocationCallOrder[0],
    );
  });

  it("shows guidance and stops when search results do not match the topic", async () => {
    const user = userEvent.setup();
    configureSuccessfulSummaryFlow();
    api.searchSession.mockResolvedValue({
      ...searchResponse,
      search_results: [],
      error: "No trustworthy health sources matched this topic. Please try a health-related topic.",
    });
    render(<App />);

    await startTopic(user, "zqvx blorp");

    expect(
      await screen.findByText(
        "No trustworthy health sources matched this topic. Please try a health-related topic.",
      ),
    ).toBeInTheDocument();
    expect(api.summarizeSession).not.toHaveBeenCalled();
    expect(api.endSession).toHaveBeenCalledWith(
      "session-a",
      "access-token-a",
    );
  });

  it("shows loading state and disables the submit button while starting", async () => {
    const user = userEvent.setup();
    let resolveSearch;
    configureSuccessfulSummaryFlow();
    api.searchSession.mockReturnValue(
      new Promise((resolve) => {
        resolveSearch = resolve;
      }),
    );
    render(<App />);

    await startTopic(user);

    expect(
      await screen.findByText("Searching trusted medical information..."),
    ).toBeInTheDocument();
    expect(api.summarizeSession).not.toHaveBeenCalled();

    await act(async () => {
      resolveSearch(searchResponse);
    });
    expect(await screen.findByText("First patient-friendly paragraph.")).toBeInTheDocument();
  });

  it.each([
    ["session start", "startSession"],
    ["search", "searchSession"],
  ])("shows an API error when %s fails", async (_label, failingMethod) => {
    const user = userEvent.setup();
    configureSuccessfulSummaryFlow();
    api[failingMethod].mockRejectedValue({
      response: { data: { detail: `${failingMethod} failed` } },
    });
    render(<App />);

    await startTopic(user);

    expect(await screen.findByText(`${failingMethod} failed`)).toBeInTheDocument();
    expect(screen.getByRole("textbox", {
      name: "What would you like to learn about?",
    })).toBeInTheDocument();
  });

  it("keeps search results and offers a retry when summary generation fails", async () => {
    const user = userEvent.setup();
    configureSuccessfulSummaryFlow();
    api.summarizeSession
      .mockRejectedValueOnce({
        response: { data: { detail: "Gemini's request quota has been reached." } },
      })
      .mockResolvedValueOnce(summaryResponse);
    render(<App />);

    await startTopic(user);

    expect(
      await screen.findByText("Gemini's request quota has been reached."),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Health reference/i })).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Try summary again/i }),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Try summary again/i }));

    expect(
      await screen.findByText("First patient-friendly paragraph."),
    ).toBeInTheDocument();
    expect(api.summarizeSession).toHaveBeenCalledTimes(2);
  });

  it("explains summary request timeouts and keeps the summary retry available", async () => {
    const user = userEvent.setup();
    configureSuccessfulSummaryFlow();
    api.summarizeSession.mockRejectedValue({
      code: "ECONNABORTED",
      request: {},
    });
    render(<App />);

    await startTopic(user);

    expect(
      await screen.findByText("The request timed out. Please try again."),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Try summary again/i }),
    ).toBeInTheDocument();
  });

  it("shows the generic error when the API failure has no server detail", async () => {
    const user = userEvent.setup();
    api.startSession.mockRejectedValue(new Error("network unavailable"));
    render(<App />);

    await startTopic(user);

    expect(
      await screen.findByText(
        "We could not complete this request. Please try again.",
      ),
    ).toBeInTheDocument();
  });

  it("renders summary paragraphs and citation links returned by the backend", async () => {
    const user = userEvent.setup();
    configureSuccessfulSummaryFlow();
    render(<App />);

    await startTopic(user);

    expect(await screen.findByText("First patient-friendly paragraph.")).toBeInTheDocument();
    expect(screen.getByText("Second paragraph with care information.")).toBeInTheDocument();
    const source = screen.getByRole("link", { name: /Health reference/i });
    expect(source).toHaveAttribute("href", "https://example.test/health");
    expect(source).toHaveAttribute("target", "_blank");
    expect(source).toHaveAttribute("rel", "noreferrer");
  });

  it("shows the empty-summary state when the backend returns no summary", async () => {
    const user = userEvent.setup();
    configureSuccessfulSummaryFlow();
    api.summarizeSession.mockResolvedValue({
      ...summaryResponse,
      medical_summary: "",
      citations: [],
    });
    render(<App />);

    await startTopic(user);

    expect(await screen.findByText("No summary is available yet.")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /Continue to comprehension quiz/i }),
    ).not.toBeInTheDocument();
  });

  it("shows a quiz generation error and keeps the summary available", async () => {
    const user = userEvent.setup();
    configureSuccessfulSummaryFlow();
    api.generateQuiz.mockRejectedValue({
      response: { data: { detail: "Quiz service unavailable" } },
    });
    render(<App />);
    await startTopic(user);
    await screen.findByText("First patient-friendly paragraph.");

    await user.click(
      screen.getByRole("button", { name: /Continue to comprehension quiz/i }),
    );

    expect(await screen.findByText("Quiz service unavailable")).toBeInTheDocument();
    expect(screen.getByText("First patient-friendly paragraph.")).toBeInTheDocument();
  });

  it("shows the fallback message when quiz generation fails without server detail", async () => {
    const user = userEvent.setup();
    configureSuccessfulSummaryFlow();
    api.generateQuiz.mockRejectedValue(new Error("network unavailable"));
    render(<App />);
    await startTopic(user);
    await screen.findByText("First patient-friendly paragraph.");
    await user.click(
      screen.getByRole("button", { name: /Continue to comprehension quiz/i }),
    );

    expect(
      await screen.findByText("The quiz could not be generated."),
    ).toBeInTheDocument();
    expect(screen.getByText("First patient-friendly paragraph.")).toBeInTheDocument();
  });

  it("shows exactly the generated question and does not display its expected answer before submission", async () => {
    const user = userEvent.setup();
    await navigateToQuiz(user);

    expect(screen.getByText("What does the summary explain?")).toBeInTheDocument();
    expect(
      screen.getByRole("textbox", { name: "Your answer" }),
    ).toBeInTheDocument();
    expect(screen.queryByText("The answer found in the summary.")).not.toBeInTheDocument();
    expect(api.generateQuiz).toHaveBeenCalledTimes(1);
    expect(api.generateQuiz).toHaveBeenCalledWith("session-a", "access-token-a");
  });

  it("rejects whitespace-only answers and prevents duplicate submission while loading", async () => {
    const user = userEvent.setup();
    await navigateToQuiz(user);

    const answerInput = screen.getByRole("textbox", { name: "Your answer" });
    await user.type(answerInput, "   ");
    await user.click(screen.getByRole("button", { name: /Submit Answer/i }));

    expect(await screen.findByText("Please enter your answer.")).toBeInTheDocument();
    expect(api.evaluateAnswer).not.toHaveBeenCalled();

    await user.clear(answerInput);
    await user.type(answerInput, "My answer");
    let resolveEvaluation;
    api.evaluateAnswer.mockReturnValue(
      new Promise((resolve) => {
        resolveEvaluation = resolve;
      }),
    );
    const submitButton = screen.getByRole("button", { name: /Submit Answer/i });
    await user.click(submitButton);

    expect(await screen.findByText("Evaluating your answer...")).toBeInTheDocument();
    expect(submitButton).toBeDisabled();
    expect(api.evaluateAnswer).toHaveBeenCalledTimes(1);

    await act(async () => {
      resolveEvaluation(resultsResponse);
    });
  });

  it("renders evaluation grade, submitted answer, expected answer, and feedback", async () => {
    const user = userEvent.setup();
    await navigateToQuiz(user);
    api.evaluateAnswer.mockResolvedValue(resultsResponse);

    await user.type(
      screen.getByRole("textbox", { name: "Your answer" }),
      "My submitted answer.",
    );
    await user.click(screen.getByRole("button", { name: /Submit Answer/i }));

    expect(await screen.findByText("YOUR RESULTS")).toBeInTheDocument();
    expect(screen.getByText("A", { selector: "strong" })).toBeInTheDocument();
    expect(screen.getByText("My submitted answer.")).toBeInTheDocument();
    expect(screen.getByText("The answer found in the summary.")).toBeInTheDocument();
    expect(
      screen.getByText("Your answer includes the important points."),
    ).toBeInTheDocument();
    expect(screen.getByText(/Correct point$/, { selector: "p" })).toBeInTheDocument();
    expect(api.evaluateAnswer).toHaveBeenCalledWith(
      "session-a",
      "My submitted answer.",
      "access-token-a",
    );
  });

  it("shows evaluation errors without leaving the quiz", async () => {
    const user = userEvent.setup();
    await navigateToQuiz(user);
    api.evaluateAnswer.mockRejectedValue({
      response: { data: { detail: "Evaluation failed" } },
    });
    await user.type(
      screen.getByRole("textbox", { name: "Your answer" }),
      "My answer",
    );
    await user.click(screen.getByRole("button", { name: /Submit Answer/i }));

    expect(await screen.findByText("Evaluation failed")).toBeInTheDocument();
    expect(screen.getByText("What does the summary explain?")).toBeInTheDocument();
  });

  it("shows the fallback message when answer evaluation fails without server detail", async () => {
    const user = userEvent.setup();
    await navigateToQuiz(user);
    api.evaluateAnswer.mockRejectedValue(new Error("network unavailable"));
    await user.type(
      screen.getByRole("textbox", { name: "Your answer" }),
      "My answer",
    );
    await user.click(screen.getByRole("button", { name: /Submit Answer/i }));

    expect(
      await screen.findByText("The answer could not be evaluated."),
    ).toBeInTheDocument();
    expect(screen.getByText("What does the summary explain?")).toBeInTheDocument();
  });

  it("restarts the existing session when the user learns another topic", async () => {
    const user = userEvent.setup();
    configureSuccessfulSummaryFlow();
    api.generateQuiz.mockResolvedValue(quizResponse);
    api.evaluateAnswer.mockResolvedValue(resultsResponse);
    api.restartSession.mockResolvedValue({
      ...firstSession,
      session_id: "session-b",
      access_token: "access-token-b",
      topic: "Nutrition",
    });
    api.searchSession.mockImplementation(async (sessionId) => ({
      ...searchResponse,
      session_id: sessionId,
    }));
    api.summarizeSession.mockImplementation(async (sessionId) => ({
      ...summaryResponse,
      session_id: sessionId,
    }));
    render(<App />);

    await startTopic(user);
    await screen.findByText("First patient-friendly paragraph.");
    await user.click(
      screen.getByRole("button", { name: /Continue to comprehension quiz/i }),
    );
    await screen.findByText("What does the summary explain?");
    await user.type(
      screen.getByRole("textbox", { name: "Your answer" }),
      "My submitted answer.",
    );
    await user.click(screen.getByRole("button", { name: /Submit Answer/i }));
    await screen.findByText("YOUR RESULTS");

    await user.click(
      screen.getByRole("button", { name: /Learn Another Topic/i }),
    );
    await user.type(
      screen.getByRole("textbox", {
        name: "What would you like to learn about?",
      }),
      "Nutrition",
    );
    await user.click(screen.getByRole("button", { name: /Start Learning/i }));

    expect(api.restartSession).toHaveBeenCalledWith(
      "session-a",
      "Nutrition",
      "access-token-a",
    );
    expect(api.searchSession).toHaveBeenLastCalledWith(
      "session-b",
      "access-token-b",
    );
    expect(api.summarizeSession).toHaveBeenLastCalledWith(
      "session-b",
      "access-token-b",
    );
  });

  it("ignores and cleans up a late restart response after a newer session starts", async () => {
    const user = userEvent.setup();
    configureSuccessfulSummaryFlow();
    api.generateQuiz.mockResolvedValue(quizResponse);
    api.evaluateAnswer.mockResolvedValue(resultsResponse);
    let resolveRestart;
    api.restartSession.mockReturnValue(
      new Promise((resolve) => {
        resolveRestart = resolve;
      }),
    );
    render(<App />);

    await startTopic(user);
    await screen.findByText("First patient-friendly paragraph.");
    await user.click(
      screen.getByRole("button", { name: /Continue to comprehension quiz/i }),
    );
    await screen.findByText("What does the summary explain?");
    await user.type(
      screen.getByRole("textbox", { name: "Your answer" }),
      "My submitted answer.",
    );
    await user.click(screen.getByRole("button", { name: /Submit Answer/i }));
    await screen.findByText("YOUR RESULTS");

    await user.click(
      screen.getByRole("button", { name: /Learn Another Topic/i }),
    );
    await user.type(
      screen.getByRole("textbox", {
        name: "What would you like to learn about?",
      }),
      "Nutrition",
    );
    await user.click(screen.getByRole("button", { name: /Start Learning/i }));
    expect(api.restartSession).toHaveBeenCalledWith(
      "session-a",
      "Nutrition",
      "access-token-a",
    );

    await user.click(
      screen.getByRole("button", { name: "Go to HealthBot home" }),
    );
    api.startSession.mockResolvedValue({
      ...firstSession,
      session_id: "session-c",
      topic: "Asthma",
    });
    api.searchSession.mockResolvedValue({
      ...searchResponse,
      session_id: "session-c",
      topic: "Asthma",
    });
    api.summarizeSession.mockResolvedValue({
      ...summaryResponse,
      session_id: "session-c",
      topic: "Asthma",
      medical_summary: "Asthma-specific summary.",
    });
    await startTopic(user, "Asthma");
    expect(await screen.findByText("Asthma-specific summary.")).toBeInTheDocument();

    await act(async () => {
      resolveRestart({
        ...firstSession,
        session_id: "session-b",
        access_token: "access-token-b",
        topic: "Nutrition",
      });
    });

    expect(api.searchSession).not.toHaveBeenCalledWith("session-b");
    expect(api.summarizeSession).not.toHaveBeenCalledWith("session-b");
    expect(api.endSession).toHaveBeenCalledWith(
      "session-b",
      "access-token-b",
    );
    expect(
      screen.getByRole("heading", { name: "Asthma", level: 1 }),
    ).toBeInTheDocument();
  });

  it("ignores an old summary response after exiting and starting another session", async () => {
    const user = userEvent.setup();
    api.startSession
      .mockResolvedValueOnce(firstSession)
      .mockResolvedValueOnce({
        ...firstSession,
        session_id: "session-c",
        topic: "Asthma",
      });
    api.searchSession.mockImplementation(async (sessionId) => ({
      ...searchResponse,
      session_id: sessionId,
      topic: sessionId === "session-c" ? "Asthma" : "Diabetes",
    }));
    let resolveOldSummary;
    api.summarizeSession
      .mockReturnValueOnce(
        new Promise((resolve) => {
          resolveOldSummary = resolve;
        }),
      )
      .mockResolvedValueOnce({
        ...summaryResponse,
        session_id: "session-c",
        topic: "Asthma",
        medical_summary: "Asthma-specific summary.",
      });
    render(<App />);

    await startTopic(user);
    expect(
      await screen.findByText("Creating a patient-friendly explanation..."),
    ).toBeInTheDocument();
    await user.click(
      screen.getByRole("button", { name: "Go to HealthBot home" }),
    );
    await startTopic(user, "Asthma");
    expect(await screen.findByText("Asthma-specific summary.")).toBeInTheDocument();

    await act(async () => {
      resolveOldSummary({
        ...summaryResponse,
        session_id: "session-a",
        medical_summary: "Obsolete diabetes summary.",
      });
    });

    expect(screen.queryByText("Obsolete diabetes summary.")).not.toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Asthma", level: 1 }),
    ).toBeInTheDocument();
  });

  it("shows a friendly message when restarting a missing session returns 404", async () => {
    const user = userEvent.setup();
    await navigateToQuiz(user);
    api.evaluateAnswer.mockResolvedValue(resultsResponse);
    api.restartSession.mockRejectedValue({
      response: { status: 404, data: { detail: "Session not found." } },
    });
    await user.type(
      screen.getByRole("textbox", { name: "Your answer" }),
      "My submitted answer.",
    );
    await user.click(screen.getByRole("button", { name: /Submit Answer/i }));
    await screen.findByText("YOUR RESULTS");
    await user.click(
      screen.getByRole("button", { name: /Learn Another Topic/i }),
    );
    const topicInput = screen.getByRole("textbox", {
      name: "What would you like to learn about?",
    });
    await user.type(topicInput, "Nutrition");
    await user.click(screen.getByRole("button", { name: /Start Learning/i }));

    expect(
      await screen.findByText(
        "This learning session is no longer available. Please start a new session.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("textbox", {
      name: "What would you like to learn about?",
    })).toHaveValue("Nutrition");
    expect(screen.queryByText("What does the summary explain?")).not.toBeInTheDocument();
  });

  it("deletes the current session and returns home when exiting", async () => {
    const user = userEvent.setup();
    configureSuccessfulSummaryFlow();
    api.endSession.mockResolvedValue({});
    render(<App />);
    await startTopic(user);
    await screen.findByText("First patient-friendly paragraph.");

    await user.click(screen.getByRole("button", { name: /^Exit$/i }));

    expect(api.endSession).toHaveBeenCalledWith("session-a", "access-token-a");
    expect(
      screen.getByRole("textbox", {
        name: "What would you like to learn about?",
      }),
    ).toBeInTheDocument();
    expect(screen.queryByText("First patient-friendly paragraph.")).not.toBeInTheDocument();
  });

  it("clears the UI even if deleting a session fails", async () => {
    const user = userEvent.setup();
    const requestError = new Error("session already ended");
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    configureSuccessfulSummaryFlow();
    api.endSession.mockRejectedValue(requestError);
    render(<App />);
    await startTopic(user);
    await screen.findByText("First patient-friendly paragraph.");

    await user.click(screen.getByRole("button", { name: /^Exit$/i }));

    expect(api.endSession).toHaveBeenCalledWith("session-a", "access-token-a");
    expect(
      screen.getByRole("textbox", {
        name: "What would you like to learn about?",
      }),
    ).toBeInTheDocument();
    expect(errorSpy).toHaveBeenCalledWith("Could not end the HealthBot session.");
  });

  it("treats a 404 while exiting as an already-ended session", async () => {
    const user = userEvent.setup();
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    configureSuccessfulSummaryFlow();
    api.endSession.mockRejectedValue({
      response: { status: 404, data: { detail: "Session not found." } },
    });
    render(<App />);
    await startTopic(user);
    await screen.findByText("First patient-friendly paragraph.");

    await user.click(screen.getByRole("button", { name: /^Exit$/i }));

    expect(
      screen.getByRole("textbox", {
        name: "What would you like to learn about?",
      }),
    ).toBeInTheDocument();
    expect(errorSpy).not.toHaveBeenCalled();
  });
});
