# Opus Symmetry MCP server

An [MCP](https://modelcontextprotocol.io) server that lets AI assistants read [Opus Symmetry](https://www.opus-symmetry.fr), a blog about electricity markets and battery storage.

**Public server:** `https://mcp.opus-symmetry.fr/mcp` (Streamable HTTP transport, no authentication, read-only)

**Blog:** <https://www.opus-symmetry.fr>

The server gets its data from the blog's public JSON API. Every article comes with its URL so the assistant can cite its source.

## Tools

| Tool | What it does |
| --- | --- |
| `list_articles()` | Lists all articles with their metadata and a short excerpt. |
| `search_articles(query)` | Searches article titles and contents, and returns metadata and a short excerpt for each match. |
| `get_article(slug)` | Returns a full article in Markdown, with its metadata and key takeaway. |

## Connect it to your assistant

**Claude Code:**

```bash
claude mcp add --transport http opus-symmetry https://mcp.opus-symmetry.fr/mcp
```

**Claude (web and desktop):** in the connector settings, add a custom connector with the URL `https://mcp.opus-symmetry.fr/mcp`.

**Other MCP clients:** if your client accepts remote HTTP servers, add a configuration like this one:

```json
{
  "mcpServers": {
    "opus-symmetry": {
      "type": "http",
      "url": "https://mcp.opus-symmetry.fr/mcp"
    }
  }
}
```

Key names vary between clients (for example, some expect `streamable-http` as the type, or no type at all), so check your client's documentation.

Then ask, for example: "What does Opus Symmetry say about negative electricity prices?"

## Run it locally

Requires Python 3.10 or later.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python server.py
```

The server listens on `http://localhost:8000/mcp`. To try the tools in a browser, start the MCP Inspector, choose "Streamable HTTP" and enter that URL:

```bash
npx @modelcontextprotocol/inspector
```

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `BLOG_API_URL` | `https://www.opus-symmetry.fr/api` | Base URL of the blog API |
| `MCP_API_KEY` | not set | Optional key sent to the blog API in the `X-Api-Key` header |
| `PORT` | `8000` | Port to listen on (set by Railway) |

## Tests

```bash
.venv/bin/pytest
```

The tests simulate the blog API and make no network calls.

## Deploy on Railway

Create a Railway service from this repository. Railway builds the `Dockerfile` and sets `PORT`. Generate a public domain for the service, and the MCP endpoint is that domain followed by `/mcp`.
