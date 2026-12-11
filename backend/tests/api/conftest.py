from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.agents import nodes as nodes_module
from app.main import app
from app.services import session_service as session_module
from app.routes import healthbot as routes_module
from app.services.session_service import SessionService


@pytest.fixture
def api_context(
    monkeypatch,
    gemini_client,
    tavily_client,
    compiled_graph,
):
    """Run the real API and LangGraph with mocked Gemini and Tavily clients."""
    gemini, llm, _ = gemini_client
    tavily, tavily_tool, _ = tavily_client
    tavily_tool.invoke.return_value = [
        {
            "title": "Trusted health source",
            "content": "Blood pressure is measured using systolic and diastolic values.",
            "url": "https://www.cdc.gov/blood-pressure",
        }
    ]

    def fake_gemini_response(messages):
        prompt = str(messages[-1].content)
        if "Create exactly one comprehension question" in prompt:
            content = (
                '{"question":"What two values are used to measure blood pressure?",'
                '"expected_answer":"Systolic and diastolic values."}'
            )
        elif "Evaluate the patient's answer" in prompt:
            content = (
                '{"grade":"A","explanation":"Correct.",'
                '"correct_points":["Named both values."],'
                '"missing_points":[],"citations":[]}'
            )
        else:
            content = (
                "Blood pressure measures blood force in the arteries.\n\n"
                "It is reported as systolic and diastolic values.\n\n"
                "A health professional can help interpret readings.\n\n"
                "This information is educational, not medical advice."
            )
        return SimpleNamespace(content=content)

    llm.invoke.side_effect = fake_gemini_response

    monkeypatch.setattr(nodes_module, "gemini_service", lambda: gemini)
    monkeypatch.setattr(nodes_module, "tavily_service", lambda: tavily)
    monkeypatch.setattr(session_module, "healthbot_graph", compiled_graph)

    sessions = SessionService()
    monkeypatch.setattr(routes_module, "sessions", sessions)

    with TestClient(app) as client:
        yield SimpleNamespace(
            client=client,
            gemini=gemini,
            gemini_llm=llm,
            tavily=tavily,
            tavily_tool=tavily_tool,
            sessions=sessions,
        )
