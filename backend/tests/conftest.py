from unittest.mock import MagicMock
from types import SimpleNamespace

import pytest

from app.agents import graph as graph_module
from app.agents import nodes as nodes_module
from app.services import gemini_service as gemini_module
from app.services import session_service as session_module
from app.services import tavily_service as tavily_module


@pytest.fixture
def gemini_client(monkeypatch):
    """Return a Gemini service backed by a mock LangChain client."""
    monkeypatch.setenv("GEMINI_API_KEY", "unit-test-gemini-key")
    monkeypatch.setenv("GEMINI_MODEL", "test-gemini-model")
    client = MagicMock()
    factory = MagicMock(return_value=client)
    monkeypatch.setattr(gemini_module, "ChatGoogleGenerativeAI", factory)
    service = gemini_module.GeminiService()
    return service, client, factory


@pytest.fixture
def tavily_client(monkeypatch):
    """Return a Tavily service backed by a mock search tool."""
    monkeypatch.setenv("TAVILY_API_KEY", "unit-test-tavily-key")
    tool = MagicMock()
    factory = MagicMock(return_value=tool)
    monkeypatch.setattr(tavily_module, "TavilySearchResults", factory)
    service = tavily_module.TavilyService()
    return service, tool, factory


@pytest.fixture
def session_service(monkeypatch):
    """Return an isolated session service with a graph that never calls providers."""
    graph = MagicMock()
    graph.invoke.side_effect = lambda state: dict(state)
    monkeypatch.setattr(session_module, "healthbot_graph", graph)
    return session_module.SessionService(), graph


@pytest.fixture
def compiled_graph():
    """Build the real LangGraph graph; service nodes are not invoked by routing tests."""
    return graph_module.build_graph()


@pytest.fixture
def workflow_services(monkeypatch):
    """Replace node-level service factories so workflow tests stay offline."""
    gemini = MagicMock(name="mock_gemini_service")
    tavily = MagicMock(name="mock_tavily_service")
    monkeypatch.setattr(nodes_module, "gemini_service", lambda: gemini)
    monkeypatch.setattr(nodes_module, "tavily_service", lambda: tavily)
    return SimpleNamespace(gemini=gemini, tavily=tavily)
