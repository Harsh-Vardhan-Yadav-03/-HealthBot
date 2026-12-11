from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import Event

import pytest

from app.services.session_service import SessionService


def test_start_creates_complete_independent_session_states(session_service):
    service, _ = session_service

    first = service.start("Diabetes")
    second = service.start("Asthma")

    assert first["session_id"] != second["session_id"]
    assert first["patient_topic"] == "Diabetes"
    assert second["patient_topic"] == "Asthma"
    assert first["search_results"] == []
    assert first["medical_summary"] == ""
    assert first["patient_answer"] == ""
    assert first["stage"] == "start"
    assert service.get_access_token(first["session_id"]) != service.get_access_token(
        second["session_id"]
    )


def test_get_returns_a_deep_copy_of_stored_session(session_service):
    service, _ = session_service
    created = service.start("Nutrition")

    returned = service._get(created["session_id"])
    returned["search_results"].append({"url": "https://example.test"})

    assert service._get(created["session_id"])["search_results"] == []


def test_get_missing_session_raises_key_error(session_service):
    service, _ = session_service

    with pytest.raises(KeyError):
        service._get("missing-session")


@pytest.mark.parametrize(
    ("method_name", "stage", "extra"),
    [
        ("search", "search", {}),
        ("summarize", "summary", {}),
        ("quiz", "quiz", {}),
        ("evaluate", "evaluate", {"answer": "A patient answer"}),
    ],
)
def test_workflow_methods_invoke_graph_with_expected_stage(
    session_service, method_name, stage, extra
):
    service, graph = session_service
    created = service.start("Heart health")
    method = getattr(service, method_name)

    if extra:
        result = method(created["session_id"], **extra)
    else:
        result = method(created["session_id"])

    invoked_state = graph.invoke.call_args.args[0]
    assert invoked_state["stage"] == stage
    assert result["stage"] == stage
    if extra:
        assert result["patient_answer"] == extra["answer"]


def test_search_passes_current_topic_and_session_to_graph(session_service):
    service, graph = session_service
    created = service.start("Blood pressure")

    service.search(created["session_id"])

    state = graph.invoke.call_args.args[0]
    assert state["session_id"] == created["session_id"]
    assert state["patient_topic"] == "Blood pressure"


def test_restart_existing_replaces_session_and_discards_previous_state(session_service):
    service, _ = session_service
    old = service.start("Diabetes")
    service._save(old["session_id"], {"medical_summary": "old summary"})

    restarted = service.restart_existing(old["session_id"], "Nutrition")

    assert restarted["session_id"] != old["session_id"]
    assert restarted["patient_topic"] == "Nutrition"
    assert restarted["medical_summary"] == ""
    assert not service.has_valid_access_token(
        old["session_id"], service.get_access_token(restarted["session_id"])
    )
    with pytest.raises(KeyError):
        service._get(old["session_id"])


def test_restart_creates_a_fresh_session(session_service):
    service, _ = session_service
    previous = service.start("Asthma")

    restarted = service.restart("Diabetes")

    assert restarted["session_id"] != previous["session_id"]
    assert restarted["patient_topic"] == "Diabetes"
    assert restarted["search_results"] == []


def test_delete_removes_session_and_repeat_delete_raises(session_service):
    service, _ = session_service
    created = service.start("Nutrition")

    service.delete(created["session_id"])

    with pytest.raises(KeyError):
        service._get(created["session_id"])
    with pytest.raises(KeyError):
        service.delete(created["session_id"])
    assert not service.has_valid_access_token(
        created["session_id"], "deleted-session-token"
    )


@pytest.mark.parametrize("lifecycle_operation", ["restart", "delete"])
def test_lifecycle_operation_waits_for_inflight_summary(
    session_service, lifecycle_operation
):
    service, graph = session_service
    created = service.start("Diabetes")
    summary_started = Event()
    release_summary = Event()
    lifecycle_started = Event()
    lifecycle_finished = Event()

    def invoke(state):
        if state["stage"] == "summary":
            summary_started.set()
            if not release_summary.wait(timeout=5):
                raise TimeoutError("summary test gate was not released")
        return dict(state)

    graph.invoke.side_effect = invoke

    def run_lifecycle_operation():
        lifecycle_started.set()
        if lifecycle_operation == "restart":
            result = service.restart_existing(created["session_id"], "Nutrition")
        else:
            service.delete(created["session_id"])
            result = None
        lifecycle_finished.set()
        return result

    with ThreadPoolExecutor(max_workers=2) as executor:
        summary_future = executor.submit(service.summarize, created["session_id"])
        assert summary_started.wait(timeout=1)
        lifecycle_future = executor.submit(run_lifecycle_operation)
        assert lifecycle_started.wait(timeout=1)
        try:
            assert not lifecycle_finished.wait(timeout=0.05)
        finally:
            release_summary.set()

        summary_result = summary_future.result(timeout=2)
        lifecycle_result = lifecycle_future.result(timeout=2)

    assert summary_result["session_id"] == created["session_id"]
    if lifecycle_operation == "restart":
        assert lifecycle_result["session_id"] != created["session_id"]
        assert lifecycle_result["patient_topic"] == "Nutrition"
    else:
        assert lifecycle_result is None
        with pytest.raises(KeyError):
            service._get(created["session_id"])


def test_session_service_works_without_redis_settings(monkeypatch):
    monkeypatch.setenv("SESSION_STORE", "redis")
    monkeypatch.delenv("REDIS_URL", raising=False)
    service = SessionService()

    created = service.start("Nutrition")

    assert service._get(created["session_id"])["patient_topic"] == "Nutrition"
    assert service.has_valid_access_token(
        created["session_id"],
        service.get_access_token(created["session_id"]),
    )


def test_session_access_token_is_not_stored_as_plaintext(session_service):
    service, _ = session_service
    created, access_token = service.start_with_token("Nutrition")

    assert service._session_tokens[created["session_id"]] != access_token
