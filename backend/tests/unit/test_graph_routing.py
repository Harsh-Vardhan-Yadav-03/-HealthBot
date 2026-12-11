import pytest

from app.agents.graph import stage_route


@pytest.mark.parametrize(
    ("stage", "expected_node"),
    [
        ("start", "patient_input"),
        ("search", "tavily_search"),
        ("summary", "summarization"),
        ("quiz", "quiz_generation"),
        ("evaluate", "answer_capture"),
        ("restart", "reset_state"),
    ],
)
def test_stage_route_selects_expected_node(stage, expected_node):
    assert stage_route({"stage": stage}) == expected_node


@pytest.mark.parametrize("stage", ["exit", "invalid", "", None])
def test_invalid_or_unmapped_stage_falls_back_to_patient_input(stage):
    assert stage_route({"stage": stage}) == "patient_input"


def test_stage_route_defaults_missing_stage_to_patient_input():
    assert stage_route({}) == "patient_input"


def test_compiled_graph_runs_start_input_then_search(compiled_graph, workflow_services):
    results = [
        {
            "title": "Source",
            "content": "Evidence",
            "url": "https://example.test/source",
        }
    ]
    workflow_services.tavily.search.return_value = results

    state = compiled_graph.invoke({
        "session_id": "start-session",
        "patient_topic": "Diabetes",
        "messages": [],
        "stage": "start",
    })

    assert state["patient_topic"] == "Diabetes"
    assert state["search_results"] == results
    assert state["stage"] == "search"
    assert state["error"] == ""
    workflow_services.tavily.search.assert_called_once_with("Diabetes")
    workflow_services.gemini.summarize.assert_not_called()


def test_compiled_graph_preserves_state_between_api_stages(
    compiled_graph, workflow_services
):
    search_results = [
        {
            "title": "Source",
            "content": "Retrieved evidence",
            "url": "https://example.test/source",
        }
    ]
    workflow_services.tavily.search.return_value = search_results
    workflow_services.gemini.summarize.return_value = "Grounded summary."
    workflow_services.gemini.generate_quiz.return_value = (
        "Quiz question?",
        "Expected answer.",
    )
    workflow_services.gemini.grade_answer.return_value = {
        "grade": "A",
        "explanation": "Correct.",
        "correct_points": ["Key point"],
        "missing_points": [],
        "citations": [],
    }

    state = compiled_graph.invoke({
        "session_id": "flow-session",
        "patient_topic": "Diabetes",
        "messages": [],
        "stage": "search",
    })
    assert state["search_results"] == search_results

    state = compiled_graph.invoke({**state, "stage": "summary"})
    assert state["medical_summary"] == "Grounded summary."
    assert state["citations"] == [
        {"title": "Source", "url": "https://example.test/source"}
    ]

    state = compiled_graph.invoke({
        **state,
        "continue_session": True,
        "stage": "quiz",
    })
    assert state["quiz_question"] == "Quiz question?"
    assert state["expected_answer"] == "Expected answer."

    state = compiled_graph.invoke({
        **state,
        "patient_answer": "Expected answer.",
        "stage": "evaluate",
    })
    assert state["quiz_grade"] == "A"
    assert state["grading_feedback"] == "Correct."
    assert state["search_results"] == search_results
    assert state["medical_summary"] == "Grounded summary."
    assert state["citations"] == [
        {"title": "Source", "url": "https://example.test/source"}
    ]


def test_compiled_graph_reachability_reports_unconnected_declared_nodes(
    compiled_graph,
):
    graph_view = compiled_graph.get_graph()
    declared = set(graph_view.nodes) - {"__start__", "__end__"}
    outgoing = {node: set() for node in graph_view.nodes}
    for edge in graph_view.edges:
        outgoing[edge.source].add(edge.target)

    pending = ["__start__"]
    reached = set()
    while pending:
        current = pending.pop()
        if current in reached:
            continue
        reached.add(current)
        pending.extend(outgoing[current] - reached)

    unreachable = declared - reached
    assert unreachable == {
        "comprehension_check",
        "quiz_response",
        "results_response",
        "session_decision",
        "summary_response",
    }
