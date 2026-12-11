import pytest
from pydantic import ValidationError

from app.schemas.session import AnswerRequest, TopicRequest


@pytest.mark.parametrize("topic", ["flu", "x" * 200])
def test_topic_request_accepts_minimum_and_maximum_lengths(topic):
    assert TopicRequest(topic=topic).topic == topic


def test_topic_request_strips_leading_and_trailing_whitespace():
    assert TopicRequest(topic="  Blood pressure  ").topic == "Blood pressure"


def test_topic_request_checks_length_after_stripping():
    topic = " " + ("x" * 200) + " "
    assert TopicRequest(topic=topic).topic == "x" * 200


@pytest.mark.parametrize("topic", ["", "x", "x" * 201])
def test_topic_request_rejects_empty_or_out_of_range_lengths(topic):
    with pytest.raises(ValidationError):
        TopicRequest(topic=topic)


def test_topic_request_rejects_missing_topic():
    with pytest.raises(ValidationError):
        TopicRequest()


def test_topic_request_rejects_whitespace_only_topic():
    with pytest.raises(ValidationError):
        TopicRequest(topic="   ")


def test_topic_request_rejects_non_string_topic():
    with pytest.raises(ValidationError):
        TopicRequest(topic=123)


@pytest.mark.parametrize("answer", ["a", "a" * 3000])
def test_answer_request_accepts_minimum_and_maximum_lengths(answer):
    assert AnswerRequest(answer=answer).answer == answer


def test_answer_request_strips_leading_and_trailing_whitespace():
    assert AnswerRequest(answer="  My answer  ").answer == "My answer"


def test_answer_request_checks_length_after_stripping():
    answer = " " + ("a" * 3000) + " "
    assert AnswerRequest(answer=answer).answer == "a" * 3000


@pytest.mark.parametrize("answer", ["", "a" * 3001])
def test_answer_request_rejects_empty_or_oversized_answer(answer):
    with pytest.raises(ValidationError):
        AnswerRequest(answer=answer)


def test_answer_request_rejects_missing_answer():
    with pytest.raises(ValidationError):
        AnswerRequest()


def test_answer_request_rejects_whitespace_only_answer():
    with pytest.raises(ValidationError):
        AnswerRequest(answer="   ")


def test_answer_request_rejects_non_string_answer():
    with pytest.raises(ValidationError):
        AnswerRequest(answer=42)
