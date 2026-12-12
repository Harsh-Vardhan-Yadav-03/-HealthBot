import pytest


def test_search_creates_tavily_tool_with_configured_options(tavily_client):
    service, tool, factory = tavily_client
    tool.invoke.return_value = [
        {"title": "Source", "content": "Text", "url": "https://www.cdc.gov"}
    ]

    service.search("Diabetes")

    factory.assert_called_once_with(
        max_results=10,
        search_depth="advanced",
        include_answer=False,
        include_raw_content=False,
    )
    assert tool.invoke.call_count == 1
    query = tool.invoke.call_args.args[0]["query"]
    assert "Diabetes" in query
    assert all(source in query for source in ["CDC", "NIH", "Mayo Clinic"])


def test_search_normalizes_valid_results_and_filters_malformed_records(
    tavily_client,
):
    service, tool, _ = tavily_client
    tool.invoke.return_value = [
        {
            "title": "Nutrition source",
            "content": "Evidence about balanced nutrition.",
            "url": "https://www.cdc.gov/a",
        },
        {
            "content": "Nutrition evidence without title",
            "url": "https://health.nhs.uk/b",
        },
        {
            "title": "Unrelated health source",
            "content": "Information about HIV and AIDS.",
            "url": "https://www.nih.gov/hiv",
        },
        {"title": "Missing URL", "content": "Nutrition source without URL"},
        {"title": "Untrusted host", "content": "Nutrition", "url": "https://cdc.gov.attacker.example"},
        {"title": "Insecure URL", "content": "Nutrition", "url": "http://www.cdc.gov"},
        "unexpected result",
        None,
    ]

    results = service.search("Nutrition")

    assert results == [
        {
            "title": "Nutrition source",
            "content": "Evidence about balanced nutrition.",
            "url": "https://www.cdc.gov/a",
        },
        {
            "title": "Medical reference",
            "content": "Nutrition evidence without title",
            "url": "https://health.nhs.uk/b",
        },
    ]


def test_search_filters_trusted_sources_unrelated_to_topic(tavily_client):
    service, tool, _ = tavily_client
    tool.invoke.return_value = [
        {
            "title": "HIV and AIDS",
            "content": "Information about HIV symptoms and treatment.",
            "url": "https://www.nih.gov/hiv",
        }
    ]

    assert service.search("zqvx blorp") == []


def test_search_keeps_results_matching_multiword_health_topic(tavily_client):
    service, tool, _ = tavily_client
    tool.invoke.return_value = [
        {
            "title": "High blood pressure",
            "content": "Blood pressure is measured using systolic and diastolic values.",
            "url": "https://www.cdc.gov/blood-pressure",
        }
    ]

    assert len(service.search("high blood pressure")) == 1


@pytest.mark.parametrize("provider_response", [None, {}, "not a list"])
def test_search_returns_empty_list_for_non_list_provider_response(
    tavily_client, provider_response
):
    service, tool, _ = tavily_client
    tool.invoke.return_value = provider_response

    assert service.search("Heart health") == []


def test_search_returns_empty_list_for_no_results(tavily_client):
    service, tool, _ = tavily_client
    tool.invoke.return_value = []

    assert service.search("No matching topic") == []


def test_search_rejects_missing_tavily_api_key(tavily_client, monkeypatch):
    service, _, factory = tavily_client
    monkeypatch.delenv("TAVILY_API_KEY")

    with pytest.raises(RuntimeError, match="TAVILY_API_KEY is not configured"):
        service.search("Diabetes")

    factory.assert_not_called()


@pytest.mark.parametrize(
    "provider_error",
    [
        TimeoutError("Tavily request timed out"),
        RuntimeError("Tavily API unavailable"),
    ],
)
def test_search_propagates_timeout_and_api_failures(tavily_client, provider_error):
    service, tool, _ = tavily_client
    tool.invoke.side_effect = provider_error

    with pytest.raises(type(provider_error)):
        service.search("Diabetes")


def test_search_reuses_tool_instance_for_repeated_queries(tavily_client):
    service, tool, factory = tavily_client
    tool.invoke.return_value = []

    service.search("Diabetes")
    service.search("Nutrition")

    factory.assert_called_once()
    assert tool.invoke.call_count == 2
    assert "Diabetes" in tool.invoke.call_args_list[0].args[0]["query"]
    assert "Nutrition" in tool.invoke.call_args_list[1].args[0]["query"]
