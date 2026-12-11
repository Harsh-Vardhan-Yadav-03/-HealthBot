import asyncio
import os
import threading
import time
from typing import Any

import dotenv


dotenv.load_dotenv = lambda *args, **kwargs: None
os.environ["GEMINI_API_KEY"] = ""
os.environ["TAVILY_API_KEY"] = ""
os.environ["FRONTEND_ORIGIN"] = "http://127.0.0.1:5173"

from app.agents import nodes
from app.main import app
from app.routes import healthbot as healthbot_routes
from app.services.session_service import SessionNotFoundError


_calls_lock = threading.Lock()
_calls = {
    "session_start": 0,
    "session_restart": 0,
    "session_delete": 0,
    "tavily_search": 0,
    "gemini_summary": 0,
    "gemini_quiz": 0,
    "gemini_grade": 0,
}


def _increment(name: str) -> None:
    with _calls_lock:
        _calls[name] += 1


class MockTavilyService:
    def search(self, topic: str) -> list[dict[str, str]]:
        _increment("tavily_search")
        if topic == "E2E Tavily failure":
            raise RuntimeError("deterministic Tavily failure")
        time.sleep(0.15)
        return [
            {
                "title": "Deterministic medical test evidence",
                "content": (
                    "Blood pressure readings use systolic and diastolic values."
                ),
                "url": "https://www.cdc.gov/healthbot-e2e-evidence",
            }
        ]


class MockGeminiService:
    def summarize(
        self,
        topic: str,
        search_results: list[dict[str, Any]],
    ) -> str:
        _increment("gemini_summary")
        if topic == "E2E Gemini failure":
            raise RuntimeError("deterministic Gemini failure")
        if topic == "E2E Slow summary":
            time.sleep(1.8)
        else:
            time.sleep(0.15)
        return (
            f"{topic}: This educational summary is based on the test evidence.\n\n"
            "Blood pressure readings use systolic and diastolic values.\n\n"
            "A healthcare professional can help interpret personal readings.\n\n"
            "This information is for education and is not a diagnosis or prescription."
        )

    def generate_quiz(self, summary: str) -> tuple[str, str]:
        _increment("gemini_quiz")
        time.sleep(0.15)
        return (
            "Which two values are used in a blood pressure reading?",
            "Systolic and diastolic values.",
        )

    def grade_answer(
        self,
        summary: str,
        expected_answer: str,
        patient_answer: str,
        citations: list[dict[str, str]],
    ) -> dict[str, Any]:
        _increment("gemini_grade")
        time.sleep(0.15)
        answer = patient_answer.lower()
        is_correct = "systolic" in answer and "diastolic" in answer
        return {
            "grade": "A" if is_correct else "F",
            "explanation": (
                "Your answer includes both values."
                if is_correct
                else "Your answer is missing the two values."
            ),
            "correct_points": (
                ["Identified systolic and diastolic values."]
                if is_correct
                else []
            ),
            "missing_points": (
                [] if is_correct else ["Systolic and diastolic values."]
            ),
            "citations": citations,
        }


nodes.tavily_service = MockTavilyService
nodes.gemini_service = MockGeminiService


@app.middleware("http")
async def track_e2e_requests(request, call_next):
    path = request.url.path
    method = request.method
    counter = None

    if path == "/api/session/start" and method == "POST":
        counter = "session_start"
        await asyncio.sleep(0.2)
    elif path.endswith("/restart") and method == "POST":
        counter = "session_restart"
        await asyncio.sleep(1.2)
    elif path.startswith("/api/session/") and method == "DELETE":
        counter = "session_delete"

    if counter:
        _increment(counter)

    return await call_next(request)


@app.post("/_e2e/reset")
def reset_e2e_state() -> dict[str, bool]:
    sessions = healthbot_routes.sessions
    with sessions._lock:
        session_ids = list(sessions._sessions)
    for session_id in session_ids:
        try:
            sessions.delete(session_id)
        except SessionNotFoundError:
            pass

    with _calls_lock:
        for name in _calls:
            _calls[name] = 0
    return {"reset": True}


@app.get("/_e2e/state")
def get_e2e_state() -> dict[str, Any]:
    sessions = healthbot_routes.sessions
    with sessions._lock:
        session_ids = list(sessions._sessions)

    active_sessions = []
    for session_id in session_ids:
        try:
            state = sessions._get(session_id)
        except SessionNotFoundError:
            continue
        active_sessions.append(
            {
                "session_id": session_id,
                "topic": state["patient_topic"],
                "stage": state["stage"],
            }
        )

    with _calls_lock:
        calls = dict(_calls)
    return {"calls": calls, "sessions": active_sessions}
