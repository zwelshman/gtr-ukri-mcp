# gtr-ukri-mcp

A [Model Context Protocol](https://modelcontextprotocol.io) server for the
[UKRI Gateway to Research (GtR) API v3](https://gtr.ukri.org/find-research-and-innovation/getting-started-with-the-gtr-api)
— data on all research and innovation funded by UK Research and Innovation:
awards (projects), people, organisations, and outcomes (publications, policy
influence, spinouts, software, and more).

The upstream API is open: no authentication or API key required. Rate limit is
10 requests/second per user, and pagination is capped at 10,000 records per
query (the server enforces this client-side with a clear error).

## Tools

| Tool | Purpose |
|---|---|
| `search_awards` | Search UKRI-funded projects by keyword + facets (funder, region, category, status, amount, year) |
| `get_award` | Full award detail: abstract, participants, classifications, links. Supports `grantRef` lookup (e.g. `NE/G00224X/1`) |
| `get_award_outcomes` | Outcomes for one award, filterable by outcome type |
| `search_persons` | Find researchers by name |
| `get_person` | Person detail by GtR ID |
| `search_organisations` | Find funded organisations by name/region |
| `get_organisation` | Organisation detail by GtR ID, UKPRN, Companies House or charity number |
| `search_outcomes` | Search publications, impacts, spinouts, software, etc. |
| `get_outcome` | Outcome detail incl. parent award |
| `get_metadata` | Dataset record counts and freshness |

## Install

```bash
# With uv (recommended)
uv pip install -e .

# With pip
pip install -e .
```

Requires Python ≥ 3.10.

## Run

### Stdio (default — for Claude Desktop, VS Code, etc.)
```bash
gtr-ukri-mcp
```

### Streamable HTTP (for remote clients, Render, etc.)
```bash
# Default: 0.0.0.0:8000
gtr-ukri-mcp

# Custom host/port
HOST=0.0.0.0 PORT=8000 gtr-ukri-mcp
```

The server auto-detects transport: **stdio** when no `PORT` is set, **streamable-http** when `PORT` is set.

### Health Check
```bash
curl http://localhost:8000/health
# {"status":"healthy","mcp_endpoint":"/mcp"}
```

### MCP Endpoint
```
http://localhost:8000/mcp
```

### Claude Desktop / VS Code (stdio)

```json
{
  "mcpServers": {
    "gtr-ukri": {
      "command": "gtr-ukri-mcp"
    }
  }
}
```

### Claude Code (stdio)

```bash
claude mcp add gtr-ukri -- gtr-ukri-mcp
```

### Remote HTTP Client (e.g., Claude Code with HTTP)
```bash
claude mcp add gtr-ukri --transport http http://localhost:8000/mcp
```

## Deploy to Render

### 1. Build Command
```bash
uv pip install -e .
```

### 2. Start Command
```bash
uv run gtr-ukri-mcp
```

### 3. Environment Variables (set in Render dashboard)
| Variable | Value |
|----------|-------|
| `MCP_ALLOWED_HOSTS` | `localhost:*,127.0.0.1:*,your-app-name.onrender.com` |
| `MCP_ALLOWED_ORIGINS` | `https://your-app-name.onrender.com` |
| `MCP_ENABLE_DNS_REBINDING_PROTECTION` | `true` |

> **Note:** Replace `your-app-name.onrender.com` with your actual Render URL. The `PORT` is set automatically by Render.

### 4. Endpoints on Render
- **MCP:** `https://your-app-name.onrender.com/mcp`
- **Health:** `https://your-app-name.onrender.com/health`

## Example Questions

- "Find UKRI awards about water quality funded by NERC since 2020."
- "What publications and spinouts came out of grant NE/G00224X/1?"
- "Which organisations in Scotland received Innovate UK funding?"
- "How many distinct project leads are in the GtR dataset?"

## Development

```bash
# Install with dev dependencies
uv pip install -e . --group dev

# Run tests
uv run pytest tests/ -v

# Run server locally (HTTP)
uv run gtr-ukri-mcp
```

## API Reference

- [GtR API getting started](https://gtr.ukri.org/find-research-and-innovation/getting-started-with-the-gtr-api)
- [OpenAPI spec](https://gtr.ukri.org/openapi.yaml) (rendered at [gtr.ukri.org/swagger](https://gtr.ukri.org/swagger))
- Support: gateway@ukri.org

## License

See [LICENSE](LICENSE).
