from typing import Annotated, Any, Literal, TypedDict

from langgraph.graph.message import add_messages


class HealthBotState(TypedDict, total=False):
    session_id: str
    messages: Annotated[list[Any], add_messages]
    patient_topic: str
    search_results: list[dict[str, Any]]
    medical_summary: str
    quiz_question: str
    expected_answer: str
    patient_answer: str
    quiz_grade: str
    grading_feedback: str
    correct_points: list[str]
    missing_points: list[str]
    citations: list[dict[str, str]]
    continue_session: bool
    error: str
    stage: Literal["start", "search", "summary", "quiz", "evaluate", "restart", "exit"]
