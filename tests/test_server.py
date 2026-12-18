"""Tests run through a real in-memory MCP client; the blog API is always simulated."""

import httpx
import pytest
from mcp import Client

import server

SUMMARY = {
    "title": "How a Battery Makes Money",
    "slug": "how-a-battery-makes-money",
    "url": "https://www.opus-symmetry.fr/post/how-a-battery-makes-money/",
    "category": "Battery Storage",
    "published": "2026-12-18T16:29:52+00:00",
    "updated": "2026-12-18T18:35:40+00:00",
    "excerpt": "A battery produces nothing.",
    "image": None,
}
ARTICLE = {**SUMMARY, "takeaway": "Three\r\nrevenues.", "content": "Intro\r\n\r\n## BESS\r\nText"}

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def api(monkeypatch):
    """Simulate the API: set api.handler, then read api.requests."""

    class FakeApi:
        requests: list[httpx.Request] = []
        timeout = None

        def handler(self, request):
            return httpx.Response(200, json={"posts": [SUMMARY]})

    fake = FakeApi()
    fake.requests = []
    real_client = httpx.AsyncClient

    def handle(request):
        fake.requests.append(request)
        return fake.handler(request)

    def client(**kwargs):
        fake.timeout = kwargs.get("timeout")
        return real_client(transport=httpx.MockTransport(handle), **kwargs)

    monkeypatch.setattr(server.httpx, "AsyncClient", client)
    monkeypatch.delenv("BLOG_API_URL", raising=False)
    monkeypatch.delenv("MCP_API_KEY", raising=False)
    return fake


async def call(tool, **arguments):
    async with Client(server.mcp) as client:
        return await client.call_tool(tool, arguments)


def error_text(result):
    assert result.is_error
    return result.content[0].text


async def test_exposes_three_documented_read_only_tools():
    async with Client(server.mcp) as client:
        tools = (await client.list_tools()).tools
    assert {t.name for t in tools} == {"list_articles", "search_articles", "get_article"}
    for tool in tools:
        assert tool.description
        assert tool.annotations.read_only_hint is True


async def test_list_articles(api):
    result = await call("list_articles")
    assert not result.is_error
    assert result.structured_content == {"count": 1, "articles": [SUMMARY]}
    assert str(api.requests[0].url) == "https://www.opus-symmetry.fr/api/posts/"
    assert api.timeout == 10


async def test_search_articles_encodes_query(api):
    result = await call("search_articles", query=" prix & négatifs ")
    assert result.structured_content["articles"][0]["url"] == SUMMARY["url"]
    assert dict(api.requests[0].url.params) == {"q": "prix & négatifs"}


async def test_search_without_match(api):
    api.handler = lambda request: httpx.Response(200, json={"posts": []})
    result = await call("search_articles", query="nothing")
    assert not result.is_error
    assert result.structured_content == {"count": 0, "articles": []}


async def test_search_rejects_empty_query(api):
    assert "empty" in error_text(await call("search_articles", query="  "))
    assert api.requests == []


async def test_get_article_normalizes_line_endings(api):
    api.handler = lambda request: httpx.Response(200, json=ARTICLE)
    result = await call("get_article", slug=ARTICLE["slug"])
    article = result.structured_content
    assert article["content"] == "Intro\n\n## BESS\nText"
    assert article["takeaway"] == "Three\nrevenues."
    assert article["url"] == SUMMARY["url"]
    assert api.requests[0].url.path == f"/api/posts/{ARTICLE['slug']}/"


async def test_get_article_not_found(api):
    api.handler = lambda request: httpx.Response(404, json={"error": "Not found"})
    assert "No article with the slug 'missing'" in error_text(
        await call("get_article", slug="missing")
    )


@pytest.mark.parametrize("slug", ["", "..", "../admin", "a/b", "a?q=b"])
async def test_get_article_refuses_unsafe_slug(api, slug):
    assert "No article with the slug" in error_text(await call("get_article", slug=slug))
    assert api.requests == []


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [("list_articles", {}), ("search_articles", {"query": "x"}), ("get_article", {"slug": "x"})],
)
@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (httpx.ReadTimeout("slow"), "did not respond within 10 seconds"),
        (httpx.ConnectError("down"), "Could not reach"),
        (httpx.Response(500), "HTTP 500"),
        (httpx.Response(200, text="<html>"), "invalid response"),
        (httpx.Response(200, json={"foo": 1}), "unexpected response"),
    ],
)
async def test_api_failures_give_clear_errors(api, tool, arguments, failure, message):
    def handler(request):
        if isinstance(failure, Exception):
            raise failure
        return failure

    api.handler = handler
    assert message in error_text(await call(tool, **arguments))


async def test_api_url_comes_from_environment(api, monkeypatch):
    monkeypatch.setenv("BLOG_API_URL", "http://localhost:9999/api/")
    await call("list_articles")
    assert str(api.requests[0].url) == "http://localhost:9999/api/posts/"


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [("list_articles", {}), ("search_articles", {"query": "x"}), ("get_article", {"slug": "x"})],
)
@pytest.mark.parametrize(("key", "expected"), [("test-key", "test-key"), ("", None), (None, None)])
async def test_api_key_is_sent_only_when_defined(
    api, monkeypatch, tool, arguments, key, expected
):
    if key is not None:
        monkeypatch.setenv("MCP_API_KEY", key)
    await call(tool, **arguments)
    assert len(api.requests) == 1
    assert api.requests[0].headers.get("X-Api-Key") == expected


async def test_redirects_are_not_followed(api, monkeypatch):
    monkeypatch.setenv("MCP_API_KEY", "test-key")
    api.handler = lambda request: httpx.Response(
        302, headers={"Location": "https://example.com/posts/"}
    )
    assert "HTTP 302" in error_text(await call("list_articles"))
    assert [request.url.host for request in api.requests] == ["www.opus-symmetry.fr"]


@pytest.mark.parametrize(("env_port", "expected"), [("4321", 4321), (None, 8000)])
async def test_main_listens_on_port_variable(monkeypatch, env_port, expected):
    if env_port:
        monkeypatch.setenv("PORT", env_port)
    else:
        monkeypatch.delenv("PORT", raising=False)
    options = {}
    monkeypatch.setattr(server.mcp, "run", lambda **kwargs: options.update(kwargs))
    server.main()
    assert options["transport"] == "streamable-http"
    assert options["host"] == "0.0.0.0"
    assert options["port"] == expected
