"""MCP server giving AI assistants read-only access to the Opus Symmetry blog."""

import os
import re
from typing import Any

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field, ValidationError

DEFAULT_API_URL = "https://www.opus-symmetry.fr/api"
TIMEOUT_SECONDS = 10.0
SLUG_PATTERN = re.compile(r"[\w-]+")


class ArticleSummary(BaseModel):
    title: str
    slug: str = Field(description="Identifier to pass to get_article")
    url: str = Field(description="Public URL of the article, to cite as the source")
    category: str | None = None
    published: str | None = Field(default=None, description="ISO 8601 date")
    updated: str | None = Field(default=None, description="ISO 8601 date")
    excerpt: str | None = None
    image: str | None = None


class Article(ArticleSummary):
    takeaway: str | None = Field(default=None, description="Key message of the article")
    content: str = Field(description="Full text in Markdown")


class ArticleList(BaseModel):
    count: int
    articles: list[ArticleSummary]


mcp = MCPServer(
    "Opus Symmetry",
    instructions=(
        "Read-only access to Opus Symmetry (www.opus-symmetry.fr), a blog about "
        "electricity markets and battery storage. When you use an article in an "
        "answer, cite its url as the source."
    ),
)

READ_ONLY = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=True,
)


def create_client() -> httpx.AsyncClient:
    key = os.environ.get("MCP_API_KEY")
    headers = {"X-Api-Key": key} if key else {}
    # httpx would forward X-Api-Key to the target of a redirect, even on another host.
    return httpx.AsyncClient(timeout=TIMEOUT_SECONDS, follow_redirects=False, headers=headers)


async def fetch(path: str, params: dict[str, str] | None = None) -> Any:
    """GET a JSON document from the blog API, turning failures into clear tool errors."""
    base_url = (os.environ.get("BLOG_API_URL") or DEFAULT_API_URL).rstrip("/")
    try:
        async with create_client() as client:
            response = await client.get(f"{base_url}{path}", params=params)
            response.raise_for_status()
            return response.json()
    except httpx.TimeoutException as exc:
        raise ToolError(
            f"The Opus Symmetry API did not respond within {TIMEOUT_SECONDS:g} seconds. "
            "Try again later."
        ) from exc
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        if status == 404:
            raise ToolError("Not found on the Opus Symmetry API (HTTP 404).") from exc
        raise ToolError(f"The Opus Symmetry API returned an error (HTTP {status}).") from exc
    except httpx.RequestError as exc:
        raise ToolError("Could not reach the Opus Symmetry API. Try again later.") from exc
    except ValueError as exc:
        raise ToolError("The Opus Symmetry API returned an invalid response.") from exc


async def fetch_articles(params: dict[str, str] | None = None) -> ArticleList:
    data = await fetch("/posts/", params)
    try:
        posts = data["posts"]
        return ArticleList(count=len(posts), articles=posts)
    except (KeyError, TypeError, ValidationError) as exc:
        raise ToolError("The Opus Symmetry API returned an unexpected response.") from exc


@mcp.tool(
    title="List articles",
    annotations=READ_ONLY,
    description=(
        "List all articles published on the Opus Symmetry blog, which covers electricity "
        "markets and battery storage. Use this to see what the blog has written or to find "
        "its latest articles. Returns metadata and a short excerpt for each article, not the "
        "full text: call get_article with a slug to read one. To look for a specific topic, "
        "use search_articles instead. Cite the url of any article you mention."
    ),
)
async def list_articles() -> ArticleList:
    return await fetch_articles()


@mcp.tool(
    title="Search articles",
    annotations=READ_ONLY,
    description=(
        "Search the titles and contents of Opus Symmetry blog articles. Use this when the user "
        "asks about a topic the blog may cover, such as negative electricity prices, the "
        "day-ahead market, battery revenues or price forecasting. Articles are in English, and "
        "one or two keywords work better than a full sentence. Returns metadata and a short "
        "excerpt for each match, not the full text: call get_article with a slug to read one. "
        "An empty list means nothing matched. Cite the url of any article you mention."
    ),
)
async def search_articles(query: str) -> ArticleList:
    query = query.strip()
    if not query:
        raise ToolError("The search query is empty. Use list_articles to get every article.")
    return await fetch_articles({"q": query})


@mcp.tool(
    title="Get article",
    annotations=READ_ONLY,
    description=(
        "Get one Opus Symmetry blog article in full: its metadata, key takeaway and complete "
        "content in Markdown. Use this to summarize, quote or answer questions about an "
        "article. The slug is the identifier returned by list_articles or search_articles, "
        "not the title or the URL. Cite the returned url as the source."
    ),
)
async def get_article(slug: str) -> Article:
    not_found = (
        f"No article with the slug '{slug}'. Use list_articles or search_articles to find "
        "a valid slug."
    )
    # The slug goes into the URL path, so anything else (such as "../") is refused.
    if not SLUG_PATTERN.fullmatch(slug):
        raise ToolError(not_found)
    try:
        data = await fetch(f"/posts/{slug}/")
    except ToolError as exc:
        cause = exc.__cause__
        if isinstance(cause, httpx.HTTPStatusError) and cause.response.status_code == 404:
            raise ToolError(not_found) from exc
        raise
    try:
        article = Article.model_validate(data)
    except ValidationError as exc:
        raise ToolError("The Opus Symmetry API returned an unexpected response.") from exc
    article.content = article.content.replace("\r\n", "\n")
    if article.takeaway:
        article.takeaway = article.takeaway.replace("\r\n", "\n")
    return article


def main() -> None:
    mcp.run(
        transport="streamable-http",
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "8000")),
        # No tool needs a session, so any instance can answer any request.
        stateless_http=True,
        json_response=True,
    )


if __name__ == "__main__":
    main()
