from typing import Any

from langchain_core.messages import AIMessage, HumanMessage

from app.agents.state import HealthBotState
from app.services.gemini_service import GeminiService
from app.services.tavily_service import TavilyService


gemini_service = GeminiService
tavily_service = TavilyService


def _gemini_error_message(error: Exception, fallback: str) -> str:
    provider_error = str(error).casefold()
    if any(
        marker in provider_error
        for marker in ("resource_exhausted", "quota", "429", "too many requests")
    ):
        return (
            "Gemini's request quota has been reached. Check the configured "
            "Gemini plan or try again after the quota resets."
        )
    return fallback


def patient_input_node(state: HealthBotState) -> dict[str, Any]:
    topic = str(state.get("patient_topic", "")).strip()
    return {
        "session_id": state["session_id"],
        "messages": [HumanMessage(content=topic)],
        "patient_topic": topic,
        "search_results": [],
        "medical_summary": "",
        "quiz_question": "",
        "expected_answer": "",
        "patient_answer": "",
        "quiz_grade": "",
        "grading_feedback": "",
        "correct_points": [],
        "missing_points": [],
        "citations": [],
        "error": "",
        "stage": "start",
    }


def tavily_search_node(state: HealthBotState) -> dict[str, Any]:
    try:
        results = tavily_service().search(state["patient_topic"])
        if not results:
            return {
                "search_results": [],
                "error": (
                    "No trustworthy health sources matched this topic. "
                    "Please try a health-related topic."
                ),
                "stage": "search",
            }
        return {"search_results": results, "error": "", "stage": "search"}
    except Exception:
        return {
            "search_results": [],
            "error": (
                "Medical search could not be completed: "
                "The medical search service is temporarily unavailable."
            ),
            "stage": "search",
        }


def summarization_node(state: HealthBotState) -> dict[str, Any]:
    if state.get("error") or not state.get("search_results"):
        return {"stage": "summary", "error": state.get("error") or "No search evidence is available."}
    try:
        summary = gemini_service().summarize(state["patient_topic"], state["search_results"])
        citations = [
            {"title": str(item.get("title", "Medical reference")), "url": str(item.get("url", ""))}
            for item in state["search_results"]
            if item.get("url")
        ]
        return {
            "medical_summary": summary,
            "citations": citations,
            "messages": [AIMessage(content=summary)],
            "error": "",
            "stage": "summary",
        }
    except Exception as error:
        return {
            "stage": "summary",
            "error": _gemini_error_message(
                error,
                "Summary generation could not be completed. Please try again.",
            ),
        }


def summary_response_node(state: HealthBotState) -> dict[str, Any]:
    return {"stage": "summary"}


def comprehension_check_node(state: HealthBotState) -> dict[str, Any]:
    return {"continue_session": bool(state.get("medical_summary")) and not bool(state.get("error")), "stage": "quiz"}


def quiz_generation_node(state: HealthBotState) -> dict[str, Any]:
    if not state.get("continue_session") or not state.get("medical_summary"):
        return {"stage": "quiz", "error": "A summary is required before generating the quiz."}
    try:
        question, answer = gemini_service().generate_quiz(state["medical_summary"])
        return {"quiz_question": question, "expected_answer": answer, "error": "", "stage": "quiz"}
    except Exception as error:
        return {
            "stage": "quiz",
            "error": _gemini_error_message(
                error,
                "Quiz generation could not be completed. Please try again.",
            ),
        }


def quiz_response_node(state: HealthBotState) -> dict[str, Any]:
    return {"stage": "quiz"}


def patient_answer_node(state: HealthBotState) -> dict[str, Any]:
    return {"patient_answer": str(state.get("patient_answer", "")).strip(), "stage": "evaluate"}


def grading_node(state: HealthBotState) -> dict[str, Any]:
    if not state.get("patient_answer"):
        return {"stage": "evaluate", "error": "A patient answer is required."}
    try:
        result = gemini_service().grade_answer(
            state["medical_summary"],
            state["expected_answer"],
            state["patient_answer"],
            state.get("citations", []),
        )
        return {
            "quiz_grade": result["grade"],
            "grading_feedback": result["explanation"],
            "correct_points": result["correct_points"],
            "missing_points": result["missing_points"],
            "citations": state.get("citations", []),
            "error": "",
            "stage": "evaluate",
        }
    except Exception as error:
        return {
            "stage": "evaluate",
            "error": _gemini_error_message(
                error,
                "Answer evaluation could not be completed. Please try again.",
            ),
        }


def results_response_node(state: HealthBotState) -> dict[str, Any]:
    return {"stage": "evaluate"}


def session_decision_node(state: HealthBotState) -> dict[str, Any]:
    return {"continue_session": bool(state.get("continue_session")), "stage": "evaluate"}


def reset_state_node(state: HealthBotState) -> dict[str, Any]:
    return patient_input_node(state)
