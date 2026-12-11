from contextlib import contextmanager
from copy import deepcopy
import hashlib
import hmac
import secrets
from threading import Lock, RLock
from typing import Any, Iterator
from uuid import uuid4

from app.agents.graph import healthbot_graph
from app.agents.state import HealthBotState


class SessionNotFoundError(KeyError):
    """Raised when an operation targets a session that no longer exists."""


class SessionService:
    def __init__(self) -> None:
        self._sessions: dict[str, HealthBotState] = {}
        self._session_locks: dict[str, RLock] = {}
        self._session_tokens: dict[str, str] = {}
        self._issued_tokens: dict[str, str] = {}
        self._lock = Lock()

    def start(self, topic: str) -> HealthBotState:
        state, _ = self.start_with_token(topic)
        return state

    def start_with_token(self, topic: str) -> tuple[HealthBotState, str]:
        session_id = str(uuid4())
        state: HealthBotState = {
            "session_id": session_id,
            "messages": [],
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
            "continue_session": True,
            "error": "",
            "stage": "start",
        }
        access_token = secrets.token_urlsafe(32)
        with self._lock:
            self._sessions[session_id] = deepcopy(state)
            self._session_tokens[session_id] = self._token_digest(access_token)
            self._issued_tokens[session_id] = access_token
            self._session_locks[session_id] = RLock()
        return deepcopy(state), access_token

    def get_access_token(self, session_id: str) -> str:
        with self._lock:
            access_token = self._issued_tokens.get(session_id)
        if access_token is None:
            raise SessionNotFoundError(session_id)
        return access_token

    def has_valid_access_token(self, session_id: str, access_token: str) -> bool:
        with self._lock:
            token_digest = self._session_tokens.get(session_id)
        return token_digest is not None and hmac.compare_digest(
            token_digest,
            self._token_digest(access_token),
        )

    @staticmethod
    def _token_digest(access_token: str) -> str:
        return hashlib.sha256(access_token.encode("utf-8")).hexdigest()

    @contextmanager
    def _lock_for(self, session_id: str) -> Iterator[None]:
        with self._lock:
            session_lock = self._session_locks.get(session_id)
        if session_lock is None:
            raise SessionNotFoundError(session_id)
        with session_lock:
            with self._lock:
                if session_id not in self._sessions:
                    raise SessionNotFoundError(session_id)
            yield

    def _get(self, session_id: str) -> HealthBotState:
        with self._lock:
            state = self._sessions.get(session_id)
            if state is None:
                raise SessionNotFoundError(session_id)
            return deepcopy(state)

    def _save(self, session_id: str, state: dict[str, Any]) -> HealthBotState:
        with self._lock_for(session_id):
            return self._save_locked(session_id, state)

    def _save_locked(
        self,
        session_id: str,
        state: dict[str, Any],
    ) -> HealthBotState:
        with self._lock:
            current_state = self._sessions.get(session_id)
            token_digest = self._session_tokens.get(session_id)
            if current_state is None or token_digest is None:
                raise SessionNotFoundError(session_id)
            merged = dict(current_state)
            merged.update(state)
            self._sessions[session_id] = deepcopy(merged)
            return deepcopy(merged)

    def search(self, session_id: str) -> HealthBotState:
        with self._lock_for(session_id):
            state = self._get(session_id)
            state["stage"] = "search"
            result = healthbot_graph.invoke(state)
            return self._save_locked(session_id, result)

    def summarize(self, session_id: str) -> HealthBotState:
        with self._lock_for(session_id):
            state = self._get(session_id)
            state["stage"] = "summary"
            result = healthbot_graph.invoke(state)
            return self._save_locked(session_id, result)

    def quiz(self, session_id: str) -> HealthBotState:
        with self._lock_for(session_id):
            state = self._get(session_id)
            state["continue_session"] = True
            state["stage"] = "quiz"
            result = healthbot_graph.invoke(state)
            return self._save_locked(session_id, result)

    def evaluate(self, session_id: str, answer: str) -> HealthBotState:
        with self._lock_for(session_id):
            state = self._get(session_id)
            state["patient_answer"] = answer
            state["stage"] = "evaluate"
            result = healthbot_graph.invoke(state)
            return self._save_locked(session_id, result)

    def restart(self, topic: str) -> HealthBotState:
        return self.start(topic)

    def restart_existing(self, session_id: str, topic: str) -> HealthBotState:
        state, _ = self.restart_existing_with_token(session_id, topic)
        return state

    def restart_existing_with_token(
        self,
        session_id: str,
        topic: str,
    ) -> tuple[HealthBotState, str]:
        with self._lock_for(session_id):
            self._delete_locked(session_id)
            return self.start_with_token(topic)

    def delete(self, session_id: str) -> None:
        with self._lock_for(session_id):
            self._delete_locked(session_id)

    def _delete_locked(self, session_id: str) -> None:
        with self._lock:
            if session_id not in self._sessions:
                raise SessionNotFoundError(session_id)
            del self._sessions[session_id]
            del self._session_locks[session_id]
            del self._session_tokens[session_id]
            self._issued_tokens.pop(session_id, None)
