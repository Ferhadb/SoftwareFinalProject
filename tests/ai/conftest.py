import httpx
import pytest

from app.ai import llm


@pytest.fixture(autouse=True)
def llm_requests(monkeypatch):
    """No test reaches a real LLM, even with LLM_API_KEY in a developer's .env.

    Every adapter built without its own transport gets this one: it answers
    503 and records the request, so a test can also check that none was made.
    """
    seen: list[httpx.Request] = []

    def refuse(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(503)

    monkeypatch.setattr(llm, "DEFAULT_TRANSPORT", httpx.MockTransport(refuse))
    return seen
