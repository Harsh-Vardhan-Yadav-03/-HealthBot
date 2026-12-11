import pytest

from app.services.session_service import SessionNotFoundError


def create_session(api_context, topic="Blood pressure"):
    response = api_context.client.post(
        "/api/session/start",
        json={"topic": topic},
    )
    assert response.status_code == 201
    return response.json()


def session_headers(api_context, session_id):
    token = api_context.sessions.get_access_token(session_id)
    return {"Authorization": f"Bearer {token}"}


def search_session(api_context, session_id, access_token=None):
    token = access_token or api_context.sessions.get_access_token(session_id)
    return api_context.client.post(
        f"/api/session/{session_id}/search",
        headers={"Authorization": f"Bearer {token}"},
    )


def prepare_summary(api_context, topic="Blood pressure"):
    session = create_session(api_context, topic)
    search_response = search_session(api_context, session["session_id"])
    assert search_response.status_code == 200
    summary_response = api_context.client.post(
        f"/api/session/{session['session_id']}/summary",
        headers=session_headers(api_context, session["session_id"]),
    )
    return session, summary_response


def prepare_quiz(api_context, topic="Blood pressure"):
    session, summary_response = prepare_summary(api_context, topic)
    assert summary_response.status_code == 200
    quiz_response = api_context.client.post(
        f"/api/session/{session['session_id']}/quiz",
        headers=session_headers(api_context, session["session_id"]),
    )
    return session, summary_response, quiz_response


def test_health_endpoint_returns_service_status(api_context):
    response = api_context.client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "HealthBot"}


def test_readiness_endpoint_checks_provider_configuration(api_context):
    response = api_context.client.get("/api/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "service": "HealthBot"}


def test_readiness_endpoint_fails_without_provider_configuration(
    api_context, monkeypatch
):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)

    response = api_context.client.get("/api/ready")

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "Required provider configuration is unavailable."
    )


def test_api_responses_include_security_headers(api_context):
    response = api_context.client.get("/api/health")

    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == (
        "strict-origin-when-cross-origin"
    )


def test_start_session_returns_expected_initial_state(api_context):
    response = api_context.client.post(
        "/api/session/start",
        json={"topic": "Blood pressure"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["session_id"]
    assert body["access_token"]
    assert len(body["access_token"]) >= 40
    assert response.headers["cache-control"] == "no-store"
    assert body["topic"] == "Blood pressure"
    assert body["status"] == "active"
    assert body["stage"] == "start"
    assert body["search_results"] == []
    assert body["medical_summary"] == ""
    assert body["citations"] == []
    assert api_context.tavily_tool.invoke.call_count == 0
    assert api_context.gemini_llm.invoke.call_count == 0


def test_api_keeps_session_state_in_memory(api_context):
    session = create_session(api_context)
    search_response = api_context.client.post(
        f"/api/session/{session['session_id']}/search",
        headers={"Authorization": f"Bearer {session['access_token']}"},
    )

    assert search_response.status_code == 200
    assert search_response.json()["search_results"][0]["title"] == (
        "Trusted health source"
    )
    assert api_context.sessions._get(session["session_id"])["search_results"]


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"topic": ""},
        {"topic": "   "},
        {"topic": "x"},
        {"topic": "x" * 201},
        {"topic": 42},
    ],
)
def test_start_session_rejects_missing_or_invalid_topic(api_context, payload):
    response = api_context.client.post("/api/session/start", json=payload)

    assert response.status_code == 422
    assert len(api_context.sessions._sessions) == 0
    assert api_context.tavily_tool.invoke.call_count == 0
    assert api_context.gemini_llm.invoke.call_count == 0


def test_start_session_accepts_maximum_topic_length(api_context):
    topic = "x" * 200

    response = api_context.client.post(
        "/api/session/start",
        json={"topic": topic},
    )

    assert response.status_code == 201
    assert response.json()["topic"] == topic


def test_session_endpoints_require_the_matching_access_token(api_context):
    first = create_session(api_context, "Blood pressure")
    second = create_session(api_context, "Nutrition")
    path = f"/api/session/{first['session_id']}/search"

    missing_token = api_context.client.post(path)
    wrong_token = api_context.client.post(
        path,
        headers={"Authorization": f"Bearer {second['access_token']}"},
    )
    wrong_restart = api_context.client.post(
        f"/api/session/{first['session_id']}/restart",
        json={"topic": "Nutrition"},
        headers={"Authorization": f"Bearer {second['access_token']}"},
    )
    wrong_delete = api_context.client.delete(
        f"/api/session/{first['session_id']}",
        headers={"Authorization": f"Bearer {second['access_token']}"},
    )
    correct_token = api_context.client.post(
        path,
        headers={"Authorization": f"Bearer {first['access_token']}"},
    )

    assert missing_token.status_code == 404
    assert wrong_token.status_code == 404
    assert wrong_restart.status_code == 404
    assert wrong_delete.status_code == 404
    assert api_context.sessions._get(first["session_id"])["patient_topic"] == (
        "Blood pressure"
    )
    assert correct_token.status_code == 200
    assert api_context.tavily_tool.invoke.call_count == 1


def test_start_session_rejects_malformed_json(api_context):
    response = api_context.client.post(
        "/api/session/start",
        content='{"topic":',
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422


def test_search_session_returns_normalized_tavily_results(api_context):
    session = create_session(api_context)

    response = search_session(api_context, session["session_id"])

    assert response.status_code == 200
    body = response.json()
    assert body["session_id"] == session["session_id"]
    assert "access_token" not in body
    assert body["topic"] == "Blood pressure"
    assert body["stage"] == "search"
    assert body["error"] == ""
    assert body["search_results"] == [
        {
            "title": "Trusted health source",
            "content": "Blood pressure is measured using systolic and diastolic values.",
            "url": "https://www.cdc.gov/blood-pressure",
        }
    ]
    assert api_context.tavily_tool.invoke.call_count == 1
    assert api_context.gemini_llm.invoke.call_count == 0


def test_search_session_returns_empty_result_without_calling_gemini(api_context):
    api_context.tavily_tool.invoke.return_value = []
    session = create_session(api_context)

    response = search_session(api_context, session["session_id"])

    assert response.status_code == 200
    assert response.json()["search_results"] == []
    assert response.json()["error"] == (
        "No trustworthy health sources matched this topic. "
        "Please try a health-related topic."
    )
    assert api_context.gemini_llm.invoke.call_count == 0


def test_search_rejects_trusted_results_unrelated_to_requested_topic(api_context):
    api_context.tavily_tool.invoke.return_value = [
        {
            "title": "HIV and AIDS",
            "content": "Information about HIV symptoms and treatment.",
            "url": "https://www.nih.gov/hiv",
        }
    ]
    session = create_session(api_context, topic="zqvx blorp")

    response = search_session(api_context, session["session_id"])

    assert response.status_code == 200
    assert response.json()["search_results"] == []
    assert response.json()["error"] == (
        "No trustworthy health sources matched this topic. "
        "Please try a health-related topic."
    )
    assert api_context.gemini_llm.invoke.call_count == 0

    summary_response = api_context.client.post(
        f"/api/session/{session['session_id']}/summary",
        headers=session_headers(api_context, session["session_id"]),
    )
    assert summary_response.status_code == 409
    assert api_context.gemini_llm.invoke.call_count == 0


def test_search_session_maps_tavily_timeout_to_upstream_error(api_context):
    api_context.tavily_tool.invoke.side_effect = TimeoutError("provider timeout")
    session = create_session(api_context)

    response = search_session(api_context, session["session_id"])

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "Medical search could not be completed: "
        "The medical search service is temporarily unavailable."
    )


def test_summary_endpoint_returns_summary_and_citations(api_context):
    session, response = prepare_summary(api_context)

    assert response.status_code == 200
    body = response.json()
    assert body["session_id"] == session["session_id"]
    assert body["stage"] == "summary"
    assert "systolic and diastolic" in body["medical_summary"]
    assert body["citations"] == [
        {
            "title": "Trusted health source",
            "url": "https://www.cdc.gov/blood-pressure",
        }
    ]
    assert api_context.gemini_llm.invoke.call_count == 1


def test_summary_without_search_evidence_returns_conflict(api_context):
    session = create_session(api_context)
    api_context.tavily_tool.invoke.return_value = []
    search_response = search_session(api_context, session["session_id"])
    assert search_response.status_code == 200

    response = api_context.client.post(
        f"/api/session/{session['session_id']}/summary",
        headers=session_headers(api_context, session["session_id"]),
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "No trustworthy health sources matched this topic. "
        "Please try a health-related topic."
    )
    assert api_context.gemini_llm.invoke.call_count == 0


def test_summary_endpoint_returns_upstream_error_when_gemini_fails(api_context):
    session = create_session(api_context)
    search_response = search_session(api_context, session["session_id"])
    assert search_response.status_code == 200
    api_context.gemini_llm.invoke.side_effect = RuntimeError(
        "429 RESOURCE_EXHAUSTED: quota exceeded"
    )

    response = api_context.client.post(
        f"/api/session/{session['session_id']}/summary",
        headers=session_headers(api_context, session["session_id"]),
    )

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "Gemini's request quota has been reached. Check the configured "
        "Gemini plan or try again after the quota resets."
    )


def test_quiz_endpoint_returns_one_question_after_summary(api_context):
    session, summary_response, quiz_response = prepare_quiz(api_context)

    assert summary_response.status_code == 200
    assert quiz_response.status_code == 200
    body = quiz_response.json()
    assert body["session_id"] == session["session_id"]
    assert body["stage"] == "quiz"
    assert body["quiz_question"] == (
        "What two values are used to measure blood pressure?"
    )
    assert "expected_answer" not in body
    assert api_context.gemini_llm.invoke.call_count == 2


def test_quiz_endpoint_before_summary_returns_conflict(api_context):
    session = create_session(api_context)

    response = api_context.client.post(
        f"/api/session/{session['session_id']}/quiz",
        headers=session_headers(api_context, session["session_id"]),
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "A summary is required before generating the quiz."
    )
    assert api_context.gemini_llm.invoke.call_count == 0


def test_quiz_endpoint_returns_upstream_error_when_gemini_fails(api_context):
    session, summary_response = prepare_summary(api_context)
    assert summary_response.status_code == 200
    api_context.gemini_llm.invoke.side_effect = RuntimeError(
        "429 RESOURCE_EXHAUSTED: quota exceeded"
    )

    response = api_context.client.post(
        f"/api/session/{session['session_id']}/quiz",
        headers=session_headers(api_context, session["session_id"]),
    )

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "Gemini's request quota has been reached. Check the configured "
        "Gemini plan or try again after the quota resets."
    )


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"answer": ""},
        {"answer": "   "},
        {"answer": "a" * 3001},
        {"answer": 123},
    ],
)
def test_evaluate_endpoint_rejects_missing_or_invalid_answer(api_context, payload):
    session, _, quiz_response = prepare_quiz(api_context)
    assert quiz_response.status_code == 200

    response = api_context.client.post(
        f"/api/session/{session['session_id']}/evaluate",
        json=payload,
        headers=session_headers(api_context, session["session_id"]),
    )

    assert response.status_code == 422


def test_evaluate_endpoint_returns_grade_and_feedback(api_context):
    session, _, quiz_response = prepare_quiz(api_context)
    assert quiz_response.status_code == 200

    response = api_context.client.post(
        f"/api/session/{session['session_id']}/evaluate",
        json={"answer": "Systolic and diastolic values."},
        headers=session_headers(api_context, session["session_id"]),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["stage"] == "evaluate"
    assert body["patient_answer"] == "Systolic and diastolic values."
    assert body["quiz_grade"] == "A"
    assert body["grading_feedback"] == "Correct."
    assert body["correct_points"] == ["Named both values."]
    assert body["missing_points"] == []
    assert body["expected_answer"] == "Systolic and diastolic values."


def test_evaluate_endpoint_accepts_maximum_answer_length(api_context):
    session, _, quiz_response = prepare_quiz(api_context)
    assert quiz_response.status_code == 200
    answer = "a" * 3000

    response = api_context.client.post(
        f"/api/session/{session['session_id']}/evaluate",
        json={"answer": answer},
        headers=session_headers(api_context, session["session_id"]),
    )

    assert response.status_code == 200
    assert response.json()["patient_answer"] == answer


def test_evaluate_endpoint_before_quiz_returns_conflict(api_context):
    session, summary_response = prepare_summary(api_context)
    assert summary_response.status_code == 200

    response = api_context.client.post(
        f"/api/session/{session['session_id']}/evaluate",
        json={"answer": "An answer with no quiz question."},
        headers=session_headers(api_context, session["session_id"]),
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "A quiz question is required before evaluating an answer."
    )
    assert api_context.gemini_llm.invoke.call_count == 1


def test_evaluate_endpoint_returns_upstream_error_when_gemini_fails(api_context):
    session, _, quiz_response = prepare_quiz(api_context)
    assert quiz_response.status_code == 200
    api_context.gemini_llm.invoke.side_effect = TimeoutError(
        "Gemini request timed out"
    )

    response = api_context.client.post(
        f"/api/session/{session['session_id']}/evaluate",
        json={"answer": "Systolic and diastolic values."},
        headers=session_headers(api_context, session["session_id"]),
    )

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "Answer evaluation could not be completed. Please try again."
    )


def test_restart_returns_new_empty_session_and_invalidates_old_id(api_context):
    original, _, _ = prepare_quiz(api_context)

    response = api_context.client.post(
        f"/api/session/{original['session_id']}/restart",
        json={"topic": "Nutrition"},
        headers=session_headers(api_context, original["session_id"]),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["session_id"] != original["session_id"]
    assert body["access_token"]
    assert body["access_token"] != original["access_token"]
    assert body["topic"] == "Nutrition"
    assert body["stage"] == "start"
    assert body["medical_summary"] == ""
    assert body["search_results"] == []

    old_session_response = search_session(
        api_context,
        original["session_id"],
        original["access_token"],
    )
    assert old_session_response.status_code == 404
    new_session_response = search_session(
        api_context,
        body["session_id"],
        body["access_token"],
    )
    assert new_session_response.status_code == 200
    old_summary_response = api_context.client.post(
        f"/api/session/{original['session_id']}/summary",
        headers={"Authorization": f"Bearer {original['access_token']}"},
    )
    assert old_summary_response.status_code == 404


@pytest.mark.parametrize("payload", [{}, {"topic": ""}, {"topic": "   "}])
def test_restart_rejects_missing_or_blank_topic_without_deleting_old_session(
    api_context, payload
):
    session = create_session(api_context)

    response = api_context.client.post(
        f"/api/session/{session['session_id']}/restart",
        json=payload,
        headers=session_headers(api_context, session["session_id"]),
    )

    assert response.status_code == 422
    assert api_context.sessions._get(session["session_id"])["patient_topic"] == (
        "Blood pressure"
    )


def test_delete_session_returns_no_content_and_removes_session(api_context):
    session = create_session(api_context)

    response = api_context.client.delete(
        f"/api/session/{session['session_id']}",
        headers=session_headers(api_context, session["session_id"]),
    )

    assert response.status_code == 204
    assert response.content == b""
    missing_response = search_session(
        api_context, session["session_id"], session["access_token"]
    )
    assert missing_response.status_code == 404
    assert not api_context.sessions.has_valid_access_token(
        session["session_id"], session["access_token"]
    )


@pytest.mark.parametrize(
    ("method", "path_suffix", "payload"),
    [
        ("post", "search", None),
        ("post", "summary", None),
        ("post", "quiz", None),
        ("post", "evaluate", {"answer": "A valid answer"}),
        ("post", "restart", {"topic": "Nutrition"}),
        ("delete", "", None),
    ],
)
@pytest.mark.parametrize("session_id", ["not-a-session", "00000000-0000-0000-0000-000000000000"])
def test_session_endpoints_return_404_for_unknown_ids(
    api_context, method, path_suffix, payload, session_id
):
    path = f"/api/session/{session_id}"
    if path_suffix:
        path = f"{path}/{path_suffix}"
    response = getattr(api_context.client, method)(
        path,
        json=payload,
    ) if payload is not None else getattr(api_context.client, method)(path)

    assert response.status_code == 404
    assert response.json()["detail"] == "Session not found."


@pytest.mark.parametrize(
    ("method", "path_suffix", "payload", "service_method", "required_state"),
    [
        ("post", "search", None, "search", {}),
        ("post", "summary", None, "summarize", {}),
        (
            "post",
            "quiz",
            None,
            "quiz",
            {"medical_summary": "A summary."},
        ),
        (
            "post",
            "evaluate",
            {"answer": "A valid answer"},
            "evaluate",
            {"medical_summary": "A summary.", "quiz_question": "A question?"},
        ),
        (
            "post",
            "restart",
            {"topic": "Nutrition"},
            "restart_existing_with_token",
            {},
        ),
        ("delete", "", None, "delete", {}),
    ],
)
def test_session_routes_return_404_if_session_disappears_after_lookup(
    api_context,
    monkeypatch,
    method,
    path_suffix,
    payload,
    service_method,
    required_state,
):
    session = create_session(api_context)
    if required_state:
        api_context.sessions._save(session["session_id"], required_state)

    def raise_session_not_found(*args, **kwargs):
        raise SessionNotFoundError(session["session_id"])

    monkeypatch.setattr(
        api_context.sessions,
        service_method,
        raise_session_not_found,
    )
    path = f"/api/session/{session['session_id']}"
    if path_suffix:
        path = f"{path}/{path_suffix}"
    response = getattr(api_context.client, method)(
        path,
        json=payload,
        headers=session_headers(api_context, session["session_id"]),
    ) if payload is not None else getattr(api_context.client, method)(
        path,
        headers=session_headers(api_context, session["session_id"]),
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Session not found."


def test_sessions_remain_isolated_through_search_and_summary(api_context):
    first = create_session(api_context, "Blood pressure")
    second = create_session(api_context, "Nutrition")

    first_search = search_session(api_context, first["session_id"])
    second_search = search_session(api_context, second["session_id"])
    first_summary = api_context.client.post(
        f"/api/session/{first['session_id']}/summary",
        headers=session_headers(api_context, first["session_id"]),
    )

    assert first_search.status_code == 200
    assert second_search.status_code == 200
    assert first_summary.status_code == 200
    assert api_context.sessions._get(first["session_id"])["patient_topic"] == (
        "Blood pressure"
    )
    assert api_context.sessions._get(second["session_id"])["patient_topic"] == (
        "Nutrition"
    )
    assert api_context.sessions._get(second["session_id"])["medical_summary"] == ""
    assert api_context.tavily_tool.invoke.call_count == 2
    assert api_context.gemini_llm.invoke.call_count == 1
