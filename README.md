# Opus Symmetry MCP server

An [MCP](https://modelcontextprotocol.io) server that lets AI assistants read [Opus Symmetry](https://www.opus-symmetry.fr), a blog about electricity markets and battery storage.

It is read-only, needs no API key, and gets its data from the blog's public JSON API. Every article comes with its URL so the assistant can cite its source.

## Tools

| Tool | What it does |
| --- | --- |
| `list_articles()` | Lists all articles with their metadata and excerpt |
| `search_articles(query)` | Searches article titles and contents |
| `get_article(slug)` | Returns a full article in Markdown, with its key takeaway |

## Add it to an assistant

The server uses the Streamable HTTP transport, at the path `/mcp`. Replace `https://YOUR-DOMAIN` with the address of your deployment.

**Claude (web and desktop):** in the connector settings, add a custom connector with the URL `https://YOUR-DOMAIN/mcp`. No authentication is needed.

**Claude Code:**

```bash
claude mcp add --transport http opus-symmetry https://YOUR-DOMAIN/mcp
```

**Other assistants:** add a remote MCP server of type Streamable HTTP with the same URL.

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
| `PORT` | `8000` | Port to listen on (set by Railway) |

## Tests

```bash
.venv/bin/pytest
```

The tests simulate the blog API and make no network calls.

## Deploy on Railway

Create a Railway service from this repository. Railway builds the `Dockerfile` and sets `PORT`. Generate a public domain for the service, and the MCP endpoint is that domain followed by `/mcp`.
