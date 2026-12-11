from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Header, HTTPException, status

from app.schemas.session import AnswerRequest, TopicRequest
from app.services.session_service import (
    SessionNotFoundError,
    SessionService,
)


router = APIRouter(prefix="/api", tags=["HealthBot"])
sessions = SessionService()


def public_state(state: dict) -> dict:
    response = {
        "session_id": state["session_id"],
        "topic": state["patient_topic"],
        "status": "active",
        "search_results": state.get("search_results", []),
        "medical_summary": state.get("medical_summary", ""),
        "quiz_question": state.get("quiz_question", ""),
        "patient_answer": state.get("patient_answer", ""),
        "quiz_grade": state.get("quiz_grade", ""),
        "grading_feedback": state.get("grading_feedback", ""),
        "correct_points": state.get("correct_points", []),
        "missing_points": state.get("missing_points", []),
        "citations": state.get("citations", []),
        "error": state.get("error", ""),
        "stage": state.get("stage", "start"),
    }
    if state.get("quiz_grade"):
        response["expected_answer"] = state.get("expected_answer", "")
    return response


def session_response(state: dict, access_token: str | None = None) -> dict:
    response = public_state(state)
    if access_token:
        response["access_token"] = access_token
    return response


def session_operation(operation: Callable[..., Any], *args: Any) -> Any:
    try:
        return operation(*args)
    except SessionNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found.",
        ) from exc


def get_session(session_id: str, authorization: str | None) -> dict:
    state = session_operation(sessions._get, session_id)
    scheme, separator, access_token = (authorization or "").partition(" ")
    if not separator or scheme.lower() != "bearer":
        access_token = ""
    is_valid = (
        session_operation(
            sessions.has_valid_access_token,
            session_id,
            access_token,
        )
        if access_token
        else False
    )
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found.",
        )
    return state


@router.post("/session/start", status_code=status.HTTP_201_CREATED)
def start_session(request: TopicRequest) -> dict:
    state, access_token = session_operation(
        sessions.start_with_token,
        request.topic.strip(),
    )
    return session_response(state, access_token)


@router.post("/session/{session_id}/search")
def search_session(
    session_id: str,
    authorization: str | None = Header(default=None),
) -> dict:
    get_session(session_id, authorization)
    try:
        state = session_operation(sessions.search, session_id)
        if state.get("error", "").startswith("Medical search could not be completed:"):
            raise HTTPException(status_code=502, detail=state["error"])
        return public_state(state)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="The medical search service is temporarily unavailable.",
        ) from exc


@router.post("/session/{session_id}/summary")
def summarize_session(
    session_id: str,
    authorization: str | None = Header(default=None),
) -> dict:
    get_session(session_id, authorization)
    state = session_operation(sessions.summarize, session_id)
    if state.get("error"):
        if not state.get("search_results"):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=state["error"])
        raise HTTPException(status_code=502, detail=state["error"])
    return public_state(state)


@router.post("/session/{session_id}/quiz")
def generate_quiz(
    session_id: str,
    authorization: str | None = Header(default=None),
) -> dict:
    current_state = get_session(session_id, authorization)
    if not current_state.get("medical_summary"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A summary is required before generating the quiz.",
        )
    state = session_operation(sessions.quiz, session_id)
    if state.get("error"):
        raise HTTPException(status_code=502, detail=state["error"])
    return public_state(state)


@router.post("/session/{session_id}/evaluate")
def evaluate_answer(
    session_id: str,
    request: AnswerRequest,
    authorization: str | None = Header(default=None),
) -> dict:
    current_state = get_session(session_id, authorization)
    if not current_state.get("medical_summary") or not current_state.get("quiz_question"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A quiz question is required before evaluating an answer.",
        )
    state = session_operation(sessions.evaluate, session_id, request.answer.strip())
    if state.get("error"):
        raise HTTPException(status_code=502, detail=state["error"])
    return public_state(state)


@router.post("/session/{session_id}/restart")
def restart_session(
    session_id: str,
    request: TopicRequest,
    authorization: str | None = Header(default=None),
) -> dict:
    get_session(session_id, authorization)
    state, access_token = session_operation(
        sessions.restart_existing_with_token,
        session_id,
        request.topic.strip(),
    )
    return session_response(state, access_token)


@router.delete("/session/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(
    session_id: str,
    authorization: str | None = Header(default=None),
) -> None:
    get_session(session_id, authorization)
    session_operation(sessions.delete, session_id)
