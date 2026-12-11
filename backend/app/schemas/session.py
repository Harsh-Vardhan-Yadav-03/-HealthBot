from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


def _strip_outer_whitespace(value: Any) -> Any:
    return value.strip() if isinstance(value, str) else value


class TopicRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=200)

    @field_validator("topic", mode="before")
    @classmethod
    def strip_topic(cls, value: Any) -> Any:
        return _strip_outer_whitespace(value)


class AnswerRequest(BaseModel):
    answer: str = Field(min_length=1, max_length=3000)

    @field_validator("answer", mode="before")
    @classmethod
    def strip_answer(cls, value: Any) -> Any:
        return _strip_outer_whitespace(value)


class SessionResponse(BaseModel):
    session_id: str
    topic: str
    status: Literal["active", "ended"] = "active"
