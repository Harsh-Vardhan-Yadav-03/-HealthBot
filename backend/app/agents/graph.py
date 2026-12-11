from typing import Any

from langgraph.graph import END, StateGraph

from app.agents.nodes import (
    comprehension_check_node,
    grading_node,
    patient_answer_node,
    patient_input_node,
    quiz_generation_node,
    quiz_response_node,
    reset_state_node,
    results_response_node,
    session_decision_node,
    summarization_node,
    summary_response_node,
    tavily_search_node,
)
from app.agents.state import HealthBotState


def readiness_route(state: HealthBotState) -> str:
    return "quiz_generation" if state.get("continue_session") else "summary_response"


def session_route(state: HealthBotState) -> str:
    return "reset_state" if state.get("continue_session") else "end"


def stage_route(state: HealthBotState) -> str:
    stage = state.get("stage", "start")
    routes = {
        "start": "patient_input",
        "search": "tavily_search",
        "summary": "summarization",
        "quiz": "quiz_generation",
        "evaluate": "answer_capture",
        "restart": "reset_state",
    }
    return routes.get(stage, "patient_input")


def build_graph():
    graph = StateGraph(HealthBotState)
    graph.add_node("patient_input", patient_input_node)
    graph.add_node("tavily_search", tavily_search_node)
    graph.add_node("summarization", summarization_node)
    graph.add_node("summary_response", summary_response_node)
    graph.add_node("comprehension_check", comprehension_check_node)
    graph.add_node("quiz_generation", quiz_generation_node)
    graph.add_node("quiz_response", quiz_response_node)
    graph.add_node("answer_capture", patient_answer_node)
    graph.add_node("grading", grading_node)
    graph.add_node("results_response", results_response_node)
    graph.add_node("session_decision", session_decision_node)
    graph.add_node("reset_state", reset_state_node)

    graph.set_conditional_entry_point(
        stage_route,
        {
            "patient_input": "patient_input",
            "tavily_search": "tavily_search",
            "summarization": "summarization",
            "quiz_generation": "quiz_generation",
            "answer_capture": "answer_capture",
            "reset_state": "reset_state",
        },
    )
    graph.add_edge("patient_input", "tavily_search")
    graph.add_edge("tavily_search", END)
    graph.add_edge("summarization", END)
    graph.add_edge("quiz_generation", END)
    graph.add_edge("answer_capture", "grading")
    graph.add_edge("grading", END)
    graph.add_edge("reset_state", END)
    return graph.compile()


healthbot_graph = build_graph()
