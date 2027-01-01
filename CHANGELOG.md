# Changelog

## [0.2.0] - 1 Jan 2027

### Added
- `read_comments`: comment threads with replies, status and the cell they are on. Uses the comments support that the Sheets API got on 30 Sep 2026; the existing read-only scopes are enough
- `get_spreadsheet_info` also returns tables (with column types) and named ranges, each with a range that `read_range` accepts as is
- `hidden` flag on every tab
- `read_sheet_as_records`: `header_row` for sheets with a title above the header, and `offset` to read on
- `readOnlyHint` on every tool, so MCP clients can tell that nothing writes

### Changed
- `read_sheet_as_records` returns an object with `records`, `total_rows` and `next_offset`. It used to return a bare list, and a list cut at `max_rows` looked complete
- `find_in_spreadsheet` returns an object with `matches`, `searched_tabs`, `skipped_tabs` and `more_matches`
- `sheet_title` is optional in `read_sheet` and `read_sheet_as_records`
- `get_spreadsheet_info` and `list_sheets` ask Google only for the fields they return
- Oldest supported versions: `google-api-python-client` 2.201.0 (first one that knows comments) and `mcp` 1.23.0 (older ones no longer start with the current pydantic)

### Fixed
- A range without a tab name now reads the tab in the pasted link. It silently read the first tab
- `read_sheet_as_records` no longer loses columns: repeated names get `_2`, blank names become `column_<letter>`, cells beyond the header are kept
- Search no longer fails when the spreadsheet has a chart or connected-data tab
- Rate limits, server errors and cut connections are retried with growing pauses, for up to 20 seconds. A used-up quota is no longer reported as "Access denied", and real access errors repeat what Google said
- A link to an Excel file now says so and how to convert it
- `__version__` matches the package version again

## Earlier releases (0.1.0 to 0.1.3)

### Security
- Lockfile: `mcp` SDK and the CA certificate bundle bumped to their patched releases for published security advisories.
- Lockfile: transitive HTTP and JWT libraries bumped to their patched releases for published security advisories. Installs from the index already resolve the patched versions.

### Fixed
- Pin `mcp` SDK to `<2.0.0` to fix `uvx` breakage from the 2.0 release (`mcp.server.fastmcp` module removed).

### Added
- `.github/workflows/ci.yml` — GitHub Actions checks for lint, mypy, and unit tests
- `.github/workflows/publish.yml` — PyPI publishing workflow using `uv publish`
- `docs/VERSIONING.md` — canonical PEP 440 + SemVer release policy for maintainers
- `read_sheet_as_records` tool: returns rows as `[{header: value}]` dicts — LLM-friendly format
- Auto-auth flow in `auth.py`: triggers `gcloud auth login` if no ADC file found
- `credentials_exist()` and `ensure_authenticated()` helpers in auth module
- `_gcloud_installed()` check with actionable error when gcloud is missing
- `_quote_sheet()` helper to safely wrap sheet names containing spaces or quotes
- `_validate_render_option()` helper to validate value_render_option parameter
- `_client_lock` threading.Lock in sheets.py for thread-safe SheetsClient init
- Double-checked locking in `_get_client()` in server.py
- Rate limit (429) and server error (5xx) cases in `_raise_friendly`
- `docs/QUICKSTART.md` — 5-minute setup guide
- `docs/AUTH.md` — authentication deep-dive
- `docs/EDITOR_SETUP.md` — step-by-step guides for Windsurf, Cursor, Claude Desktop, VS Code, Zed, Claude Code
- `docs/TROUBLESHOOTING.md` — common errors and fixes
- `agents/AGENT_INSTRUCTIONS.md` — tool usage guide for LLM agents
- `agents/SYSTEM_PROMPT.md` — copy-paste system prompt for agent configurations
- `agents/EXAMPLES.md` — real interaction examples with code
- `.cursor/rules` — Cursor IDE project rules
- `.windsurf/rules.md` — Windsurf IDE project rules
- `mcp-config-examples/` — ready-to-use config snippets per editor
- `LICENSE` — MIT license

### Changed
- README and setup docs now use publish-ready links and pinned version examples so the PyPI project description renders correctly after the next release
- Publish workflow now compares artifact hashes and skips already-published release conflicts instead of failing on docs-only rebuilds of the same version
- Public docs/config updated for the `mariadb-RupeshBiswas/google-sheets-mcp` repository and all three run modes (local clone, GitHub, local path / PyPI with `uvx`)
- Publish workflow now skips versions whose built artifacts already exist on PyPI, avoiding duplicate-upload failures
- The running MCP server now reloads updated ADC credentials on the next request after re-authentication
- Package metadata now includes author information and a direct PyPI project URL
- Contributor and IDE rule files now document the project’s versioning policy
- VS Code tasks now use emoji labels with short, task-specific descriptions
- `uv.lock` is now tracked for reproducible public builds
- Agent/rules/security docs now explicitly require sanitized public examples and no customer/internal sample data
- FastMCP server identity aligned to `google-sheets` and documents the metadata resource
- `_raise_friendly` return type fixed to `-> NoReturn`
- `read_sheet` now uses `_quote_sheet()` for correct A1 range notation
- `get_cell` now uses `_quote_sheet()` and validates row/column >= 1
- Input validation added to `get_spreadsheet_info`, `read_range`, `read_sheet`, `get_cell`, `find_in_spreadsheet`, `batch_read_ranges`
- `find_in_spreadsheet` raises `LookupError` when `sheet_title` is not found in the spreadsheet
- README rewritten with all editor integrations, new tool, docs links, project structure

### Tests
- `test_auth.py` expanded: TestCredentialsExist, TestEnsureAuthenticated, updated TestGetCredentials
- `test_sheets.py` expanded: TestQuoteSheet, TestValidateRenderOption, TestInputValidation, TestHttpErrorHandling, TestReadSheetAsRecords, TestFindInSpreadsheetUnknownSheet
- `test_integration.py` rewritten: 8 test classes covering all 8 tabs, all tools, batch, find, URL/ID acceptance
