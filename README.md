# 📄 Google Sheets MCP

`g-sheet-mcp` is a **read-only** [Model Context Protocol (MCP)](https://modelcontextprotocol.io)
server that gives AI assistants (Claude, Cursor, Copilot, Cascade, and other MCP clients)
direct access to Google Sheets data — authenticated via
[Application Default Credentials (ADC)](https://cloud.google.com/docs/authentication/application-default-credentials).

No service account JSON.  No hardcoded secrets.  One command to authenticate, works everywhere.

Repo: `google-sheets-mcp`  ·  [PyPI](https://pypi.org/project/g-sheet-mcp/)  ·  CLI/package: `g-sheet-mcp`  ·  Python import: `g_sheet_mcp`

All examples in this repo are generic and sanitized for public release.

---

## ✨ Features

| MCP Tool | Description |
|---|---|
| `get_spreadsheet_info` | Title, locale, timezone, all tabs, tables and named ranges |
| `list_sheets` | List every worksheet tab with its size, type and hidden flag |
| `read_range` | Read an A1-notation range (e.g. `'Sheet1'!A1:D10`) or a named range |
| `read_sheet` | Read an entire worksheet by tab name (spaces in name handled automatically) |
| `read_sheet_as_records` | **Best for LLMs**: rows as `{"col": val, ...}` dicts, and a clear sign when there are more rows |
| `get_cell` | Read a single cell by 1-based row/column index |
| `find_in_spreadsheet` | Substring search across all cells, and the names of tabs it could not search |
| `batch_read_ranges` | Read multiple ranges in one API call |
| `read_comments` | Comment threads with replies, status and the cell they are on |

Both **full Google Sheets URLs** and **bare spreadsheet IDs** are accepted by all tools.  
Sheet names with **spaces** (e.g. `Example Sheet 1`) are quoted automatically.  
A pasted link is enough: when you name no tab, the tab **in the link** (its `gid`) is read.

Every tool carries the MCP `readOnlyHint`, so clients can tell that nothing here writes.

---

## 🚀 Installation

### Prerequisites

```bash
# Python 3.11+ and uv
brew install uv                  # macOS
# or: curl -LsSf https://astral.sh/uv/install.sh | sh

# Google Cloud SDK
brew install google-cloud-sdk
# or: https://cloud.google.com/sdk/docs/install
```

### Step 1 — ✨ Recommended: Install from PyPI (`uvx g-sheet-mcp`)

This is the recommended setup for most users now that the package is published on PyPI.

```bash
uvx g-sheet-mcp

# Optional: pin an exact release
uvx --from g-sheet-mcp==0.1.2 g-sheet-mcp

# Optional persistent install
pipx install g-sheet-mcp
```

Use one of the alternatives below only if you need unreleased changes or want to work on the repository itself.

### Other setup options

#### GitHub (`uvx --from git+...`)

```bash
uvx --from git+https://github.com/mariadb-RupeshBiswas/google-sheets-mcp g-sheet-mcp
```

#### Local path (`uvx --from /absolute/path/...`)

```bash
uvx --from /absolute/path/to/google-sheets-mcp g-sheet-mcp
```

#### Local clone (`uv sync`)

```bash
git clone https://github.com/mariadb-RupeshBiswas/google-sheets-mcp.git
cd google-sheets-mcp
uv sync
```

See **[Publishing guide](https://github.com/mariadb-RupeshBiswas/google-sheets-mcp/blob/main/docs/PUBLISHING.md)** for release details.

### Step 2 — Authenticate (once)

```bash
gcloud auth login --enable-gdrive-access --update-adc
```

This writes `~/.config/gcloud/application_default_credentials.json`.  The server picks it up
automatically on every subsequent run — including auto-detection if it is missing.  If you
re-run `gcloud auth login` later, the running server reloads the updated ADC file on the next
request, so you usually do not need to restart your editor.

### Step 3 — Run the server

```bash
uvx g-sheet-mcp          # stdio mode (recommended for MCP clients)
uvx g-sheet-mcp --http   # HTTP mode → http://127.0.0.1:8000/mcp
uvx g-sheet-mcp --debug  # verbose logging

# If you are working from a local clone instead:
uv run g-sheet-mcp
```

---

## 📚 Documentation

- **[Quick Start](https://github.com/mariadb-RupeshBiswas/google-sheets-mcp/blob/main/docs/QUICKSTART.md)** — 5-minute setup
- **[Editor Setup](https://github.com/mariadb-RupeshBiswas/google-sheets-mcp/blob/main/docs/EDITOR_SETUP.md)** — Windsurf, Cursor, Claude Desktop, VS Code, Zed, Claude Code
- **[Authentication](https://github.com/mariadb-RupeshBiswas/google-sheets-mcp/blob/main/docs/AUTH.md)** — ADC setup and troubleshooting
- **[Troubleshooting](https://github.com/mariadb-RupeshBiswas/google-sheets-mcp/blob/main/docs/TROUBLESHOOTING.md)** — Common issues and fixes
- **[Security](https://github.com/mariadb-RupeshBiswas/google-sheets-mcp/blob/main/SECURITY.md)** — Security model, public-repo hygiene, and reporting policy
- **[Publishing](https://github.com/mariadb-RupeshBiswas/google-sheets-mcp/blob/main/docs/PUBLISHING.md)** — PyPI publishing guide (optional)
- **[Versioning](https://github.com/mariadb-RupeshBiswas/google-sheets-mcp/blob/main/docs/VERSIONING.md)** — PEP 440 + SemVer release policy for this project
- **[Contributing](https://github.com/mariadb-RupeshBiswas/google-sheets-mcp/blob/main/CONTRIBUTING.md)** — Development guide

---

## 🧩 Editor Integration

> Full step-by-step guides → **[Editor Setup](https://github.com/mariadb-RupeshBiswas/google-sheets-mcp/blob/main/docs/EDITOR_SETUP.md)**

Quick JSON snippets below use the recommended published PyPI / `uvx` setup.
GitHub and local development variants for every editor are in **[the full editor guide](https://github.com/mariadb-RupeshBiswas/google-sheets-mcp/blob/main/docs/EDITOR_SETUP.md)**.

### Windsurf — `~/.codeium/windsurf/mcp_config.json`

```json
{
  "mcpServers": {
    "google-sheets": {
      "command": "uvx",
      "args": ["g-sheet-mcp"]
    }
  }
}
```

### Cursor — `~/.cursor/mcp.json`

```json
{
  "mcpServers": {
    "google-sheets": {
      "command": "uvx",
      "args": ["g-sheet-mcp"]
    }
  }
}
```

### Claude Desktop

**macOS:** `~/Library/Application Support/Claude/claude_desktop_config.json`

```json
{
  "mcpServers": {
    "google-sheets": {
      "command": "uvx",
      "args": ["g-sheet-mcp"]
    }
  }
}
```

### VS Code + GitHub Copilot — `~/.vscode/mcp.json`

```json
{
  "servers": {
    "google-sheets": {
      "type": "stdio",
      "command": "uvx",
      "args": ["g-sheet-mcp"]
    }
  }
}
```

### Zed — `~/.config/zed/settings.json`

```json
{
  "context_servers": {
    "google-sheets": {
      "command": {
        "path": "uvx",
        "args": ["g-sheet-mcp"]
      }
    }
  }
}
```

### Claude Code (CLI)

```bash
claude mcp add --transport stdio google-sheets -- \
  uvx g-sheet-mcp
```

---

## Example Prompts

Once connected to any editor:

```
List all sheet tabs in https://docs.google.com/spreadsheets/d/YOUR_ID/edit
```

```
Read 'Example Sheet 1' from that spreadsheet as records and show me the first 5 rows
```

```
Find all cells containing "invoice" in the spreadsheet
```

```
Read columns A through D from every tab in that spreadsheet
```

```
Which comments in that spreadsheet are still open, and on which cells?
```

---

## 🧰 Available MCP Tools — Reference

### `get_spreadsheet_info`
```
spreadsheet_id_or_url: str       # Full URL or bare spreadsheet ID
→ { spreadsheet_id, title, locale, time_zone, sheets: [SheetProperties, ...],
    tables: [{ name, a1_range, columns: [{ name, type }, ...] }, ...],
    named_ranges: [{ name, a1_range }, ...] }
```

### `list_sheets`
```
spreadsheet_id_or_url: str
→ [{ sheet_id, title, index, sheet_type, row_count, column_count, hidden }, ...]
```

### `read_range`
```
spreadsheet_id_or_url: str
range_notation: str              # "'Sheet1'!A1:D10", "A1:D10" (tab of the link) or a named range
value_render_option: str         # FORMATTED_VALUE* | UNFORMATTED_VALUE | FORMULA
→ { sheet_title, range_notation, row_count, column_count, values: [[...], ...] }
```

### `read_sheet`
```
spreadsheet_id_or_url: str
sheet_title: str                 # Exact tab name, "" = tab of the link, else the first visible tab
value_render_option: str
→ same as read_range
```

### `read_sheet_as_records`  ★ LLM-friendly
```
spreadsheet_id_or_url: str
sheet_title: str                 # Exact tab name, "" = tab of the link, else the first visible tab
value_render_option: str
max_rows: int                    # Safety cap, default 1000, at most 10000
header_row: int                  # Row with the column names, default 1
offset: int                      # Data rows to skip, default 0
→ { sheet_title, header_row, total_rows, next_offset, records: [{"col_a": val, ...}, ...] }
```
`next_offset` is null on the last page. Missing cells are null. A repeated column name gets `_2`,
a blank one becomes `column_<letter>`, so no column is lost.

### `get_cell`
```
spreadsheet_id_or_url: str
sheet_title: str
row: int                         # 1-based row (row 1 = first row)
column: int                      # 1-based column (1=A, 2=B, ...)
value_render_option: str
→ { row, column, a1_notation, value }
```

### `find_in_spreadsheet`
```
spreadsheet_id_or_url: str
query: str                       # Non-empty search string
sheet_title: str                 # "" = search all sheets
case_sensitive: bool             # default False
max_results: int                 # default 50, capped at 500
→ { matches: [{ sheet_title, row, column, a1_notation, matched_value }, ...],
    searched_tabs, skipped_tabs, more_matches }
```
Chart and connected-data tabs have no cells in the API. They are listed in `skipped_tabs`.

### `batch_read_ranges`
```
spreadsheet_id_or_url: str
ranges: list[str]                # e.g. ["'Sheet1'!A1:B5", "'Sheet2'!C1:C10"]
value_render_option: str
→ [RangeData, ...]               # same order as input ranges
```

### `read_comments`
```
spreadsheet_id_or_url: str
sheet_title: str                 # "" = all tabs
include_resolved: bool           # default False
→ [{ sheet_title, a1_range, quoted_text, status, posts: [{ author, created, text }, ...] }, ...]
```
Needs at least Commenter access on the spreadsheet; Google refuses this with view-only access.
Cell notes (Insert > Note) are not comments and are not returned.

---

## 🛠 Development

```bash
uv sync --extra dev              # install with dev deps
uv lock                          # refresh lockfile if dependencies change

uv run pytest tests/ --ignore=tests/test_integration.py       # unit tests (74 tests)
INTEGRATION=1 TEST_SPREADSHEET_ID=your_test_spreadsheet_id uv run pytest tests/test_integration.py -v -s

uv run ruff check src tests      # lint
uv run mypy src                  # type check

uv run mcp dev src/g_sheet_mcp/server.py   # MCP Inspector (interactive)
```

---

## 🔐 Authentication

```
gcloud auth login --enable-gdrive-access --update-adc
→ ~/.config/gcloud/application_default_credentials.json
```

**Required scopes** (set automatically by `--enable-gdrive-access`):
- `spreadsheets.readonly`
- `drive.readonly`

The server auto-detects missing credentials and triggers the browser auth flow. If credentials
are refreshed while the server is already running, the next request reloads the ADC file
automatically.
Full details → **[Authentication guide](https://github.com/mariadb-RupeshBiswas/google-sheets-mcp/blob/main/docs/AUTH.md)**

---

## 🗂 Project structure

```
google-sheets-mcp/
├── src/g_sheet_mcp/
│   ├── auth.py        # ADC credential loading + auto-auth flow
│   ├── models.py      # Pydantic models for all API responses
│   ├── sheets.py      # Google Sheets API v4 wrapper (SheetsClient)
│   └── server.py      # FastMCP server: 9 tools + 1 resource
├── tests/
│   ├── conftest.py         # Shared fixtures + mock API responses
│   ├── test_auth.py        # Auth unit tests
│   ├── test_sheets.py      # Sheets client unit tests
│   ├── test_server.py      # MCP tool unit tests
│   └── test_integration.py # Live API tests (INTEGRATION=1)
├── docs/
│   ├── QUICKSTART.md       # 5-minute setup guide
│   ├── EDITOR_SETUP.md     # Per-editor integration (Windsurf, Cursor, VS Code, Zed…)
│   ├── AUTH.md             # Authentication deep-dive
│   └── TROUBLESHOOTING.md  # Common errors and fixes
├── mcp-config-examples/    # Ready-to-use config files per editor
├── agents/                 # LLM instruction files
└── pyproject.toml
```

---

## 🧯 Troubleshooting

| Error | Fix |
|---|---|
| `AuthError: No Application Default Credentials found` | Run `gcloud auth login --enable-gdrive-access --update-adc` |
| `AuthError: Could not refresh credentials` | Re-run `gcloud auth login --enable-gdrive-access --update-adc`, then retry the request |
| `PermissionError: Access denied` | Share the spreadsheet with your Google account (Viewer) |
| `FileNotFoundError: Spreadsheet not found` | Check the spreadsheet ID/URL |
| `403 insufficient permissions` | Re-run `gcloud auth login` — old ADC may lack Drive scope |
| `RuntimeError: rate limit exceeded` | Wait 30s and retry |
| `LookupError: Sheet '...' not found` | Call `list_sheets` first to see exact tab names |

Full guide → **[Troubleshooting guide](https://github.com/mariadb-RupeshBiswas/google-sheets-mcp/blob/main/docs/TROUBLESHOOTING.md)**

---

## 📄 License

MIT — see [LICENSE](https://github.com/mariadb-RupeshBiswas/google-sheets-mcp/blob/main/LICENSE)
