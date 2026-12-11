import React, { useEffect, useRef, useState } from "react";
import {
  Activity,
  ArrowRight,
  Brain,
  CheckCircle2,
  HeartPulse,
  LoaderCircle,
  LogOut,
  RefreshCcw,
  ShieldCheck,
  Stethoscope,
} from "lucide-react";
import * as api from "./services/api";

const topics = [
  { name: "Diabetes", icon: Activity },
  { name: "Blood Pressure", icon: HeartPulse },
  { name: "Heart Health", icon: Activity },
  { name: "Nutrition", icon: ShieldCheck },
  { name: "Mental Wellness", icon: Brain },
  { name: "Common Infections", icon: Stethoscope },
];

const initialView = "welcome";

function getRequestErrorMessage(requestError, fallback) {
  if (requestError.response?.data?.detail) {
    return requestError.response.data.detail;
  }
  if (requestError.code === "ECONNABORTED" || requestError.code === "ETIMEDOUT") {
    return "The request timed out. Please try again.";
  }
  if (requestError.request) {
    return "Could not reach the HealthBot server. Check that it is running and try again.";
  }
  return fallback;
}

export default function App() {
  const [view, setView] = useState(initialView);
  const [topic, setTopic] = useState("");
  const [session, setSession] = useState(null);
  const [answer, setAnswer] = useState("");
  const [loading, setLoading] = useState("");
  const [error, setError] = useState("");
  const summaryRef = useRef(null);
  const requestIdentityRef = useRef(0);

  function isCurrentRequest(identity) {
    return requestIdentityRef.current === identity;
  }

  function handleMissingSession(requestError) {
    if (requestError.response?.status !== 404) {
      return false;
    }
    setSession(null);
    setAnswer("");
    setView("welcome");
    setError("This learning session is no longer available. Please start a new session.");
    return true;
  }

  async function discardStaleSession(sessionId, accessToken) {
    try {
      await api.endSession(sessionId, accessToken);
    } catch (requestError) {
      if (requestError.response?.status !== 404) {
        console.error("Could not clean up an inactive HealthBot session.");
      }
    }
  }

  async function generateSummary(activeSession, requestIdentity) {
    const { session_id: sessionId, access_token: accessToken } = activeSession;
    setError("");
    setLoading("Creating a patient-friendly explanation...");
    try {
      const summary = await api.summarizeSession(sessionId, accessToken);
      if (!isCurrentRequest(requestIdentity)) {
        return;
      }
      if (summary.session_id !== sessionId) {
        throw new Error("The learning session changed while loading.");
      }
      setSession({ ...summary, access_token: accessToken });
      setView("summary");
    } catch (requestError) {
      if (isCurrentRequest(requestIdentity)) {
        if (!handleMissingSession(requestError)) {
          setSession(activeSession);
          setError(
            getRequestErrorMessage(
              requestError,
              "We could not complete this request. Please try again.",
            ),
          );
          setView("summary");
        }
      }
    } finally {
      if (isCurrentRequest(requestIdentity)) {
        setLoading("");
      }
    }
  }

  useEffect(() => {
    if (view === "summary" && summaryRef.current) {
      summaryRef.current.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [view]);

  async function beginLearning(selectedTopic = topic) {
    const cleanTopic = selectedTopic.trim();
    if (cleanTopic.length < 2) {
      setError("Please enter a health topic.");
      return;
    }
    const previousSessionId = session?.session_id;
    const previousAccessToken = session?.access_token;
    const requestIdentity = ++requestIdentityRef.current;
    setError("");
    setSession(null);
    setAnswer("");
    setView("welcome");
    setLoading("Starting your learning session...");
    try {
      const created = previousSessionId
        ? await api.restartSession(
          previousSessionId,
          cleanTopic,
          previousAccessToken,
        )
        : await api.startSession(cleanTopic);
      if (!isCurrentRequest(requestIdentity)) {
        if (created.session_id && created.access_token) {
          await discardStaleSession(created.session_id, created.access_token);
        }
        return;
      }
      const activeSessionId = created.session_id;
      const activeAccessToken = created.access_token;
      setSession(created);
      setView("summary");
      setLoading("Searching trusted medical information...");
      const searched = await api.searchSession(
        activeSessionId,
        activeAccessToken,
      );
      if (!isCurrentRequest(requestIdentity)) {
        return;
      }
      if (searched.session_id !== activeSessionId) {
        throw new Error("The learning session changed while loading.");
      }
      if (searched.error) {
        setSession(null);
        setError(searched.error);
        setView("welcome");
        setLoading("");
        await discardStaleSession(activeSessionId, activeAccessToken);
        return;
      }
      const searchableSession = {
        ...searched,
        access_token: activeAccessToken,
      };
      setSession(searchableSession);
      await generateSummary(searchableSession, requestIdentity);
    } catch (err) {
      if (isCurrentRequest(requestIdentity)) {
        if (!handleMissingSession(err)) {
          setSession(null);
          setError(
            getRequestErrorMessage(
              err,
              "We could not complete this request. Please try again.",
            ),
          );
          setView("welcome");
        }
      }
    } finally {
      if (isCurrentRequest(requestIdentity)) {
        setLoading("");
      }
    }
  }

  async function retrySummary() {
    if (!session?.session_id || !session?.access_token) {
      return;
    }
    await generateSummary(session, requestIdentityRef.current);
  }

  async function startQuiz() {
    const sessionId = session?.session_id;
    const accessToken = session?.access_token;
    const requestIdentity = requestIdentityRef.current;
    if (!sessionId) {
      return;
    }
    setError("");
    setLoading("Preparing one comprehension question...");
    try {
      const updated = await api.generateQuiz(sessionId, accessToken);
      if (!isCurrentRequest(requestIdentity) || session?.session_id !== sessionId) {
        return;
      }
      if (updated.session_id !== sessionId) {
        throw new Error("The learning session changed while loading.");
      }
      setSession({ ...updated, access_token: accessToken });
      setView("quiz");
    } catch (err) {
      if (isCurrentRequest(requestIdentity) && session?.session_id === sessionId) {
        if (!handleMissingSession(err)) {
          setError(getRequestErrorMessage(err, "The quiz could not be generated."));
        }
      }
    } finally {
      if (isCurrentRequest(requestIdentity)) {
        setLoading("");
      }
    }
  }

  async function submitAnswer(event) {
    event.preventDefault();
    if (!answer.trim()) {
      setError("Please enter your answer.");
      return;
    }
    const sessionId = session?.session_id;
    const accessToken = session?.access_token;
    const requestIdentity = requestIdentityRef.current;
    if (!sessionId) {
      return;
    }
    setError("");
    setLoading("Evaluating your answer...");
    try {
      const updated = await api.evaluateAnswer(sessionId, answer, accessToken);
      if (!isCurrentRequest(requestIdentity) || session?.session_id !== sessionId) {
        return;
      }
      if (updated.session_id !== sessionId) {
        throw new Error("The learning session changed while loading.");
      }
      setSession({ ...updated, access_token: accessToken });
      setView("results");
    } catch (err) {
      if (isCurrentRequest(requestIdentity) && session?.session_id === sessionId) {
        if (!handleMissingSession(err)) {
          setError(getRequestErrorMessage(err, "The answer could not be evaluated."));
        }
      }
    } finally {
      if (isCurrentRequest(requestIdentity)) {
        setLoading("");
      }
    }
  }

  async function exitSession() {
    const sessionId = session?.session_id;
    const accessToken = session?.access_token;
    requestIdentityRef.current += 1;
    setSession(null);
    setTopic("");
    setAnswer("");
    setError("");
    setLoading("");
    setView("welcome");
    if (sessionId) {
      try {
        await api.endSession(sessionId, accessToken);
      } catch (requestError) {
        if (requestError.response?.status !== 404) {
          console.error("Could not end the HealthBot session.");
        }
      }
    }
  }

  function learnAnother() {
    requestIdentityRef.current += 1;
    setTopic("");
    setAnswer("");
    setError("");
    setLoading("");
    setView("welcome");
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <button className="brand" onClick={exitSession} aria-label="Go to HealthBot home">
          <span className="brand-mark"><HeartPulse size={24} /></span>
          <span>Health<span>Bot</span></span>
        </button>
        {session && (
          <button className="exit-button" onClick={exitSession}>
            <LogOut size={16} /> Exit
          </button>
        )}
      </header>

      <main>
        {view === "welcome" && (
          <section className="welcome">
            <div className="hero-copy">
              <div className="eyebrow"><ShieldCheck size={16} /> Trusted health learning</div>
              <h1>Understand health topics,<br /><em>with confidence.</em></h1>
              <p>Get clear, source-backed medical education designed for patients and families.</p>
              <form className="topic-form" onSubmit={(event) => { event.preventDefault(); beginLearning(); }}>
                <label htmlFor="topic">What would you like to learn about?</label>
                <div className="topic-input">
                  <input
                    id="topic"
                    value={topic}
                    onChange={(event) => setTopic(event.target.value)}
                    placeholder="Try “Blood pressure”"
                  />
                  <button type="submit" disabled={Boolean(loading)}>
                    {loading ? <LoaderCircle className="spin" size={20} /> : <ArrowRight size={20} />}
                    Start Learning
                  </button>
                </div>
              </form>
              {error && <div className="error-banner">{error}</div>}
            </div>

            <div className="topics-panel">
              <h2>Popular topics</h2>
              <div className="topic-grid">
                {topics.map(({ name, icon: Icon }) => (
                  <button key={name} onClick={() => beginLearning(name)} disabled={Boolean(loading)}>
                    <Icon size={20} />
                    <span>{name}</span>
                    <ArrowRight size={16} />
                  </button>
                ))}
              </div>
            </div>
            <div className="disclaimer">
              <ShieldCheck size={18} />
              <span><strong>For education only.</strong> This is not medical advice or a diagnosis. Seek a qualified professional for personal care. Call emergency services for urgent symptoms.</span>
            </div>
            <p className="privacy-note">
              Your topic and quiz answers are sent to Google Gemini and Tavily to
              provide this learning service. Do not include your name or other
              identifying details.
            </p>
          </section>
        )}

        {(view === "summary" || view === "quiz" || view === "results") && (
          <section className="learning-layout">
            <aside className="session-sidebar">
              <div className="topic-icon"><Stethoscope size={28} /></div>
              <div>
                <span className="sidebar-label">LEARNING ABOUT</span>
                <h2>{session?.topic}</h2>
              </div>
              <div className="steps">
                <div className={view === "summary" ? "step active" : "step done"}><span>1</span> Learn</div>
                <div className={view === "quiz" ? "step active" : view === "results" ? "step done" : "step"}><span>2</span> Quiz</div>
                <div className={view === "results" ? "step active" : "step"}><span>3</span> Results</div>
              </div>
            </aside>

            <div className="content-panel" ref={summaryRef}>
              {loading && (
                <div className="loading-card"><LoaderCircle className="spin" size={22} /> {loading}</div>
              )}
              {error && <div className="error-banner">{error}</div>}

              {view === "summary" && (
                <article>
                  <div className="section-heading">
                    <span>HEALTH GUIDE</span>
                    <h1>{session?.topic}</h1>
                  </div>
                  {session?.medical_summary ? (
                    <>
                      <div className="summary-card">
                        {session.medical_summary.split(/\n\n+/).filter(Boolean).map((paragraph, index) => (
                          <p key={index}>{paragraph}</p>
                        ))}
                      </div>
                      <div className="sources">
                        <h3>Medical references</h3>
                        {session.citations?.map((source, index) => (
                          <a href={source.url} target="_blank" rel="noreferrer" key={`${source.url}-${index}`}>
                            <span>[{index + 1}]</span> {source.title}
                            <ArrowRight size={14} />
                          </a>
                        ))}
                      </div>
                      <button className="primary-button" onClick={startQuiz} disabled={Boolean(loading)}>
                        Continue to comprehension quiz <ArrowRight size={18} />
                      </button>
                    </>
                  ) : !loading && (
                    <div className="empty-state">
                      No summary is available yet.
                      {session?.search_results?.length > 0 && (
                        <>
                          <div className="sources">
                            <h3>Medical references found</h3>
                            {session.search_results.map((source, index) => (
                              <a
                                href={source.url}
                                target="_blank"
                                rel="noreferrer"
                                key={`${source.url}-${index}`}
                              >
                                <span>[{index + 1}]</span> {source.title}
                                <ArrowRight size={14} />
                              </a>
                            ))}
                          </div>
                          <button
                            className="secondary-button"
                            onClick={retrySummary}
                            disabled={Boolean(loading)}
                          >
                            <RefreshCcw size={18} /> Try summary again
                          </button>
                        </>
                      )}
                    </div>
                  )}
                </article>
              )}

              {view === "quiz" && (
                <article className="quiz-card">
                  <div className="section-heading">
                    <span>COMPREHENSION CHECK</span>
                    <h1>One quick question</h1>
                  </div>
                  <p className="question">{session?.quiz_question}</p>
                  <form onSubmit={submitAnswer}>
                    <label htmlFor="answer">Your answer</label>
                    <p className="privacy-note">
                      Your answer is sent to Google Gemini for evaluation. Do not
                      include your name or other identifying details.
                    </p>
                    <textarea
                      id="answer"
                      value={answer}
                      onChange={(event) => setAnswer(event.target.value)}
                      placeholder="Explain what you understand in your own words..."
                      rows={5}
                    />
                    <button className="primary-button" type="submit" disabled={Boolean(loading)}>
                      {loading ? <LoaderCircle className="spin" size={18} /> : <CheckCircle2 size={18} />}
                      Submit Answer
                    </button>
                  </form>
                </article>
              )}

              {view === "results" && (
                <article>
                  <div className="results-heading">
                    <div className="section-heading">
                      <span>YOUR RESULTS</span>
                      <h1>Learning check</h1>
                    </div>
                    <div className={`grade grade-${session?.quiz_grade?.toLowerCase()}`}>
                      <span>GRADE</span>
                      <strong>{session?.quiz_grade}</strong>
                    </div>
                  </div>
                  <div className="answer-grid">
                    <div>
                      <h3>Your answer</h3>
                      <p>{session?.patient_answer}</p>
                    </div>
                    <div>
                      <h3>Expected answer</h3>
                      <p>{session?.expected_answer}</p>
                    </div>
                  </div>
                  <div className="feedback-card">
                    <h3>Feedback</h3>
                    <p>{session?.grading_feedback}</p>
                    <div className="points-grid">
                      <div><h4>Correct points</h4>{session?.correct_points?.map((point, index) => <p key={index}>✓ {point}</p>)}</div>
                      <div><h4>Missing information</h4>{session?.missing_points?.map((point, index) => <p key={index}>• {point}</p>)}</div>
                    </div>
                  </div>
                  <div className="result-actions">
                    <button className="secondary-button" onClick={exitSession}><LogOut size={18} /> Exit Session</button>
                    <button className="primary-button" onClick={learnAnother}><RefreshCcw size={18} /> Learn Another Topic</button>
                  </div>
                </article>
              )}
              <div className="disclaimer session-disclaimer" role="note">
                <ShieldCheck size={18} />
                <span>
                  <strong>For education only.</strong> This information is not a
                  diagnosis or personalized treatment advice. Ask a qualified
                  health professional about personal care. For severe or rapidly
                  worsening symptoms, contact local emergency services.
                </span>
              </div>
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
