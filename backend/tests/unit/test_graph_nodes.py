from langchain_core.messages import AIMessage
import pytest

from app.agents.nodes import (
    grading_node,
    patient_answer_node,
    patient_input_node,
    quiz_generation_node,
    reset_state_node,
    summarization_node,
    tavily_search_node,
)


def valid_search_results():
    return [
        {
            "title": "Health reference",
            "content": "Evidence about the selected topic.",
            "url": "https://example.test/health",
        }
    ]


def base_state(**overrides):
    state = {
        "session_id": "test-session",
        "patient_topic": "Blood pressure",
        "search_results": valid_search_results(),
        "medical_summary": "A patient-friendly summary.",
        "quiz_question": "What does the summary explain?",
        "expected_answer": "The expected answer from the summary.",
        "patient_answer": "The expected answer from the summary.",
        "citations": [{"title": "Health reference", "url": "https://example.test/health"}],
        "continue_session": True,
        "error": "",
        "stage": "evaluate",
    }
    state.update(overrides)
    return state


def test_patient_input_node_initializes_clean_state():
    state = patient_input_node({
        "session_id": "test-session",
        "patient_topic": "  Blood pressure  ",
    })

    assert state["session_id"] == "test-session"
    assert state["patient_topic"] == "Blood pressure"
    assert state["messages"][0].content == "Blood pressure"
    assert state["search_results"] == []
    assert state["medical_summary"] == ""
    assert state["quiz_question"] == ""
    assert state["expected_answer"] == ""
    assert state["patient_answer"] == ""
    assert state["quiz_grade"] == ""
    assert state["error"] == ""
    assert state["stage"] == "start"


def test_patient_input_node_requires_session_id():
    with pytest.raises(KeyError, match="session_id"):
        patient_input_node({"patient_topic": "Diabetes"})


def test_tavily_search_node_returns_search_results(workflow_services):
    results = valid_search_results()
    workflow_services.tavily.search.return_value = results

    output = tavily_search_node({"patient_topic": "Blood pressure"})

    assert output == {"search_results": results, "error": "", "stage": "search"}
    workflow_services.tavily.search.assert_called_once_with("Blood pressure")


def test_tavily_search_node_reports_empty_results(workflow_services):
    workflow_services.tavily.search.return_value = []

    output = tavily_search_node({"patient_topic": "Unknown topic"})

    assert output["search_results"] == []
    assert output["error"] == (
        "No trustworthy health sources matched this topic. "
        "Please try a health-related topic."
    )
    assert output["stage"] == "search"


@pytest.mark.parametrize(
    "provider_error",
    [
        TimeoutError("request timed out"),
        RuntimeError("Tavily service unavailable"),
        RuntimeError("TAVILY_API_KEY is not configured."),
    ],
)
def test_tavily_search_node_converts_provider_failures_to_state_error(
    workflow_services, provider_error
):
    workflow_services.tavily.search.side_effect = provider_error

    output = tavily_search_node({"patient_topic": "Blood pressure"})

    assert output["search_results"] == []
    assert output["stage"] == "search"
    assert "Medical search could not be completed:" in output["error"]
    assert "request timed out" not in output["error"]
    assert "Tavily service unavailable" not in output["error"]
    assert "TAVILY_API_KEY" not in output["error"]


def test_tavily_search_node_handles_missing_topic_as_state_error(workflow_services):
    output = tavily_search_node({})

    assert output["search_results"] == []
    assert output["stage"] == "search"
    assert output["error"].startswith("Medical search could not be completed:")
    workflow_services.tavily.search.assert_not_called()


def test_summarization_node_returns_summary_messages_and_citations(workflow_services):
    summary = "A patient-friendly medical summary."
    workflow_services.gemini.summarize.return_value = summary
    results = valid_search_results()

    output = summarization_node(base_state(search_results=results))

    assert output["medical_summary"] == summary
    assert output["messages"] == [AIMessage(content=summary)]
    assert output["citations"] == [
        {"title": "Health reference", "url": "https://example.test/health"}
    ]
    assert output["error"] == ""
    assert output["stage"] == "summary"
    workflow_services.gemini.summarize.assert_called_once_with(
        "Blood pressure", results
    )


def test_summarization_node_converts_gemini_quota_error_to_state_error(
    workflow_services,
):
    workflow_services.gemini.summarize.side_effect = RuntimeError(
        "429 RESOURCE_EXHAUSTED: quota exceeded"
    )

    output = summarization_node(base_state())

    assert output["stage"] == "summary"
    assert output["error"] == (
        "Gemini's request quota has been reached. Check the configured "
        "Gemini plan or try again after the quota resets."
    )
    assert "medical_summary" not in output


def test_summarization_node_does_not_call_gemini_without_evidence(
    workflow_services,
):
    output = summarization_node(base_state(search_results=[]))

    assert output["stage"] == "summary"
    assert output["error"] == "No search evidence is available."
    workflow_services.gemini.summarize.assert_not_called()


def test_summarization_node_preserves_prior_search_error(workflow_services):
    output = summarization_node(base_state(error="Search failed"))

    assert output["error"] == "Search failed"
    assert output["stage"] == "summary"
    workflow_services.gemini.summarize.assert_not_called()


def test_summarization_node_handles_malformed_search_result(workflow_services):
    workflow_services.gemini.summarize.return_value = "Summary text"

    output = summarization_node(base_state(search_results=[None]))

    assert output["stage"] == "summary"
    assert output["error"] == (
        "Summary generation could not be completed. Please try again."
    )


def test_quiz_generation_node_returns_question_and_expected_answer(
    workflow_services,
):
    workflow_services.gemini.generate_quiz.return_value = (
        "What two values are measured?",
        "Systolic and diastolic.",
    )

    output = quiz_generation_node(base_state())

    assert output == {
        "quiz_question": "What two values are measured?",
        "expected_answer": "Systolic and diastolic.",
        "error": "",
        "stage": "quiz",
    }
    workflow_services.gemini.generate_quiz.assert_called_once_with(
        "A patient-friendly summary."
    )


def test_quiz_generation_node_converts_gemini_exception_to_state_error(
    workflow_services,
):
    workflow_services.gemini.generate_quiz.side_effect = RuntimeError(
        "429 RESOURCE_EXHAUSTED: quota exceeded"
    )

    output = quiz_generation_node(base_state())

    assert output["stage"] == "quiz"
    assert output["error"] == (
        "Gemini's request quota has been reached. Check the configured "
        "Gemini plan or try again after the quota resets."
    )


@pytest.mark.parametrize(
    "state",
    [
        base_state(continue_session=False),
        base_state(medical_summary=""),
        {},
    ],
)
def test_quiz_generation_node_rejects_unready_or_missing_state(
    workflow_services, state
):
    output = quiz_generation_node(state)

    assert output["stage"] == "quiz"
    assert output["error"] == "A summary is required before generating the quiz."
    workflow_services.gemini.generate_quiz.assert_not_called()


@pytest.mark.parametrize(
    ("patient_answer", "grade", "correct_points", "missing_points"),
    [
        (
            "Systolic and diastolic.",
            "A",
            ["Named both values."],
            [],
        ),
        (
            "Only one value.",
            "F",
            [],
            ["Name both values."],
        ),
    ],
)
def test_grading_node_evaluates_correct_and_incorrect_answers(
    workflow_services,
    patient_answer,
    grade,
    correct_points,
    missing_points,
):
    citations = base_state()["citations"]
    workflow_services.gemini.grade_answer.return_value = {
        "grade": grade,
        "explanation": "Evaluation feedback.",
        "correct_points": correct_points,
        "missing_points": missing_points,
        "citations": [{"title": "Forged", "url": "https://untrusted.example"}],
    }

    output = grading_node(base_state(patient_answer=patient_answer))

    assert output["quiz_grade"] == grade
    assert output["grading_feedback"] == "Evaluation feedback."
    assert output["correct_points"] == correct_points
    assert output["missing_points"] == missing_points
    assert output["citations"] == citations
    assert output["error"] == ""
    workflow_services.gemini.grade_answer.assert_called_once_with(
        "A patient-friendly summary.",
        "The expected answer from the summary.",
        patient_answer,
        citations,
    )


def test_grading_node_requires_patient_answer(workflow_services):
    output = grading_node(base_state(patient_answer=""))

    assert output["error"] == "A patient answer is required."
    assert output["stage"] == "evaluate"
    workflow_services.gemini.grade_answer.assert_not_called()


def test_grading_node_handles_gemini_exception_without_raising(workflow_services):
    workflow_services.gemini.grade_answer.side_effect = RuntimeError(
        "429 RESOURCE_EXHAUSTED: quota exceeded"
    )

    output = grading_node(base_state())

    assert output["stage"] == "evaluate"
    assert output["error"] == (
        "Gemini's request quota has been reached. Check the configured "
        "Gemini plan or try again after the quota resets."
    )


def test_grading_node_handles_malformed_gemini_result(workflow_services):
    workflow_services.gemini.grade_answer.return_value = {
        "explanation": "Missing grade and point fields."
    }

    output = grading_node(base_state())

    assert output["stage"] == "evaluate"
    assert output["error"] == (
        "Answer evaluation could not be completed. Please try again."
    )


def test_patient_answer_node_strips_answer_and_sets_evaluation_stage():
    output = patient_answer_node({"patient_answer": "  My answer  "})

    assert output == {"patient_answer": "My answer", "stage": "evaluate"}


def test_patient_answer_node_handles_missing_answer_as_empty():
    output = patient_answer_node({})

    assert output == {"patient_answer": "", "stage": "evaluate"}


def test_reset_state_node_clears_previous_learning_fields():
    output = reset_state_node(base_state(
        patient_topic="  New topic  ",
        search_results=valid_search_results(),
        medical_summary="Old summary",
        quiz_question="Old question",
        expected_answer="Old answer",
        patient_answer="Old patient answer",
        citations=[{"title": "Old", "url": "https://old.test"}],
        error="Old error",
    ))

    assert output["patient_topic"] == "New topic"
    assert output["search_results"] == []
    assert output["medical_summary"] == ""
    assert output["quiz_question"] == ""
    assert output["expected_answer"] == ""
    assert output["patient_answer"] == ""
    assert output["citations"] == []
    assert output["error"] == ""
    assert output["stage"] == "start"
