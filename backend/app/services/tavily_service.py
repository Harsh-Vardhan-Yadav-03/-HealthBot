
import os
import re
from typing import Any
from urllib.parse import urlsplit

from langchain_tavily import TavilySearch
# Backwards compatibility with existing tests and integrations.
TavilySearchResults = TavilySearch


_TRUSTED_DOMAINS = (
    "mayoclinic.org",
    "clevelandclinic.org",
    "medlineplus.gov",
    "nih.gov",
    "nhs.uk",
    "who.int",
    "health.harvard.edu",
    "hopkinsmedicine.org",
    "cancer.gov",
    "heart.org",
)

# Domains explicitly requested from Tavily.
_SEARCH_DOMAINS = [
    "mayoclinic.org",
    "clevelandclinic.org",
    "medlineplus.gov",
    "nih.gov",
    "nhs.uk",
    "who.int",
    "health.harvard.edu",
    "hopkinsmedicine.org",
    "cancer.gov",
    "heart.org",
    "cdc.gov",
]

_TOPIC_FILLER_WORDS = frozenset({
    "about", "and", "are", "can", "causes", "could",
    "does", "explain", "facts", "for", "from", "guide",
    "health", "help", "how", "information", "is", "learn",
    "medical", "me", "my", "of", "on", "or", "please",
    "prevention", "search", "should", "symptoms", "tell",
    "the", "to", "topic", "treatment", "what", "when",
    "where", "which", "with", "would",
})


def _topic_terms(topic: str) -> set[str]:
    return {
        term
        for term in re.findall(r"[a-z0-9]+", topic.casefold())
        if len(term) >= 3 and term not in _TOPIC_FILLER_WORDS
    }


def _is_trusted_https_url(url: str) -> bool:
    try:
        parsed = urlsplit(url)
    except ValueError:
        return False

    host = (parsed.hostname or "").lower().rstrip(".")

    if (
        parsed.scheme != "https"
        or not host
        or parsed.username
        or parsed.password
    ):
        return False

    # Accept official government domains.
    if host.endswith(".gov"):
        return True

    return any(
        host == domain or host.endswith(f".{domain}")
        for domain in _TRUSTED_DOMAINS
    )


class TavilyService:
    def __init__(self) -> None:
        self.tool = None

    def search(self, topic: str) -> list[dict[str, Any]]:
        if not os.getenv("TAVILY_API_KEY"):
            raise RuntimeError("TAVILY_API_KEY is not configured.")

        topic = topic.strip()

        if not topic:
            return []

        if self.tool is None:
            self.tool = TavilySearchResults(
                max_results=10,
                search_depth="advanced",
                include_answer=False,
                include_raw_content=False,
            )

        query = (
            f"{topic} medical information overview "
            "causes symptoms risk factors prevention "
            "diagnosis and treatment "
            "Mayo Clinic NIH MedlinePlus NHS WHO CDC"
        )

        
        response = self.tool.invoke({
            "query": query,
            "include_domains": _SEARCH_DOMAINS,
        })

        # Temporary debugging: inspect Tavily's response in Vercel logs.
        print("TAVILY RESPONSE TYPE:", type(response))
        print("TAVILY RESPONSE:", response)

        # The new TavilySearch integration returns a dictionary.
        # Keep list support for compatibility with existing mocks.
        if isinstance(response, dict):
            results = response.get("results", [])
        elif isinstance(response, list):
            results = response
        else:
            return []


        # The new TavilySearch integration returns a dictionary.
        # Keep list support for compatibility with existing mocks.
        if isinstance(response, dict):
            results = response.get("results", [])
        elif isinstance(response, list):
            results = response
        else:
            return []

        if not isinstance(results, list):
            return []

        topic_terms = _topic_terms(topic)

        if not topic_terms:
            return []

        trusted = []

        for item in results:
            if not isinstance(item, dict):
                continue

            url = str(item.get("url", ""))

            if not _is_trusted_https_url(url):
                continue

            title = str(item.get("title", "Medical reference"))
            content = str(item.get("content", ""))

            source_terms = set(
                re.findall(
                    r"[a-z0-9]+",
                    f"{title} {content}".casefold(),
                )
            )

            matching_terms = len(topic_terms & source_terms)

            required_matches = max(
                1,
                (len(topic_terms) + 1) // 2,
            )

            if matching_terms < required_matches:
                continue

            trusted.append({
                "title": title,
                "content": content,
                "url": url,
            })

        return trusted
