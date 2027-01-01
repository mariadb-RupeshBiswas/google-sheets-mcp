"""Google Sheets MCP Server.

Entry point for the MCP server.  Run via:
    uv run g-sheet-mcp            # stdio (Claude Desktop / any MCP client)
    uv run g-sheet-mcp --http     # streamable-HTTP on http://localhost:8000/mcp

Authentication (run once):
    gcloud auth login --enable-gdrive-access --update-adc
"""

from __future__ import annotations

import argparse
import logging
import sys
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from g_sheet_mcp.auth import AuthError, credentials_fingerprint, get_credentials
from g_sheet_mcp.sheets import SheetsClient, _client_lock

logging.basicConfig(
    level=logging.WARNING,
    stream=sys.stderr,
    format="%(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)

mcp = FastMCP(
    name="google-sheets",
    instructions=(
        "Read-only access to Google Sheets: cells, tables, named ranges and comments.  "
        "All tools accept either a full Google Sheets URL or a bare spreadsheet ID.  "
        "Pass the full URL when you have it: its gid names the tab the user is looking at.  "
        "Authentication uses Application Default Credentials – run "
        "`gcloud auth login --enable-gdrive-access --update-adc` once before use.  "
        "A templated resource is also available at `spreadsheet://<spreadsheet_id>/info`."
    ),
)


# ---------------------------------------------------------------------------
# Shared helper – lazy-initialised and reloaded when ADC changes on disk
# ---------------------------------------------------------------------------

_client: SheetsClient | None = None
_client_fingerprint: tuple[str, int | None] | None = None


def _get_client() -> SheetsClient:
    global _client, _client_fingerprint
    fingerprint = credentials_fingerprint()
    if _client is None or _client_fingerprint != fingerprint:
        with _client_lock:
            fingerprint = credentials_fingerprint()
            if _client is None or _client_fingerprint != fingerprint:
                try:
                    creds = get_credentials()
                except AuthError as exc:
                    logger.error("Authentication failed: %s", exc)
                    raise
                _client = SheetsClient(creds)
                _client_fingerprint = fingerprint
    return _client


# ---------------------------------------------------------------------------
# MCP Tools
# ---------------------------------------------------------------------------

READ_ONLY = ToolAnnotations(readOnlyHint=True)


@mcp.tool(annotations=READ_ONLY)
def get_spreadsheet_info(spreadsheet_id_or_url: str) -> dict[str, Any]:
    """Return a spreadsheet's title, locale, timezone, tabs, tables and named ranges.

    Call this first on an unknown spreadsheet.  Tables and named ranges come with a full
    range (``'Tab'!A1:D20``) that read_range and batch_read_ranges accept as is.

    Args:
        spreadsheet_id_or_url: Full Google Sheets URL *or* bare spreadsheet ID.

    Returns:
        Dictionary with spreadsheet metadata, ``sheets``, ``tables`` and ``named_ranges``.
    """
    info = _get_client().get_spreadsheet_info(spreadsheet_id_or_url)
    return info.model_dump()


@mcp.tool(annotations=READ_ONLY)
def list_sheets(spreadsheet_id_or_url: str) -> list[dict[str, Any]]:
    """List all worksheet tabs in a spreadsheet with their properties.

    Args:
        spreadsheet_id_or_url: Full Google Sheets URL *or* bare spreadsheet ID.

    Returns:
        List of sheet property dicts (sheet_id, title, index, sheet_type, row_count,
        column_count, hidden).  Only sheet_type GRID has cells to read.
    """
    info = _get_client().get_spreadsheet_info(spreadsheet_id_or_url)
    return [s.model_dump() for s in info.sheets]


@mcp.tool(annotations=READ_ONLY)
def read_range(
    spreadsheet_id_or_url: str,
    range_notation: str,
    value_render_option: str = "FORMATTED_VALUE",
) -> dict[str, Any]:
    """Read cell values from a specific A1-notation range.

    Args:
        spreadsheet_id_or_url: Full Google Sheets URL *or* bare spreadsheet ID.
        range_notation: A1 range such as ``Sheet1!A1:D10``, ``'My Sheet'!A:Z`` or a named
            range.  ``A1:D10`` without a tab reads the tab the URL points at (its gid),
            or the first visible tab when the URL names none.
        value_render_option: How values are rendered.
            - ``FORMATTED_VALUE`` (default): as displayed in the browser.
            - ``UNFORMATTED_VALUE``: raw numeric value.
            - ``FORMULA``: the formula text if a cell contains a formula.

    Returns:
        Dict with range metadata and ``values`` (2-D list of strings/numbers).
    """
    result = _get_client().read_range(
        spreadsheet_id=spreadsheet_id_or_url,
        range_notation=range_notation,
        value_render_option=value_render_option,
    )
    return result.model_dump()


@mcp.tool(annotations=READ_ONLY)
def read_sheet(
    spreadsheet_id_or_url: str,
    sheet_title: str = "",
    value_render_option: str = "FORMATTED_VALUE",
) -> dict[str, Any]:
    """Read all data from one worksheet (tab).

    Args:
        spreadsheet_id_or_url: Full Google Sheets URL *or* bare spreadsheet ID.
        sheet_title: Exact tab name, e.g. ``Sheet1`` or ``Budget 2025``.  Leave empty to
            read the tab the URL points at (its gid), or the first visible tab.
        value_render_option: FORMATTED_VALUE (default), UNFORMATTED_VALUE, or FORMULA.

    Returns:
        Dict with sheet metadata and ``values`` (2-D list of cell values).
    """
    result = _get_client().read_sheet(
        spreadsheet_id=spreadsheet_id_or_url,
        sheet_title=sheet_title,
        value_render_option=value_render_option,
    )
    return result.model_dump()


@mcp.tool(annotations=READ_ONLY)
def get_cell(
    spreadsheet_id_or_url: str,
    sheet_title: str,
    row: int,
    column: int,
    value_render_option: str = "FORMATTED_VALUE",
) -> dict[str, Any]:
    """Read the value of a single cell by 1-based row and column index.

    Args:
        spreadsheet_id_or_url: Full Google Sheets URL *or* bare spreadsheet ID.
        sheet_title: Exact tab name, or empty for the tab the URL points at (its gid).
        row: 1-based row number (row 1 is the first row).
        column: 1-based column number (column 1 = A, 2 = B, …).
        value_render_option: FORMATTED_VALUE (default), UNFORMATTED_VALUE, or FORMULA.

    Returns:
        Dict with the cell's row, column, A1 notation, and value.
    """
    result = _get_client().get_cell(
        spreadsheet_id=spreadsheet_id_or_url,
        sheet_title=sheet_title,
        row=row,
        column=column,
        value_render_option=value_render_option,
    )
    return result.model_dump()


@mcp.tool(annotations=READ_ONLY)
def find_in_spreadsheet(
    spreadsheet_id_or_url: str,
    query: str,
    sheet_title: str = "",
    case_sensitive: bool = False,
    max_results: int = 50,
) -> dict[str, Any]:
    """Search all cells in a spreadsheet for a substring match.

    Args:
        spreadsheet_id_or_url: Full Google Sheets URL *or* bare spreadsheet ID.
        query: Text to search for.
        sheet_title: If non-empty, restrict search to this sheet tab only.
        case_sensitive: Whether the match is case-sensitive (default False).
        max_results: Cap on the number of matching cells returned (default 50).

    Returns:
        Dict with ``matches`` (sheet_title, row, column, a1_notation, matched_value),
        ``searched_tabs``, ``skipped_tabs`` (chart and connected-data tabs, which cannot be
        searched) and ``more_matches`` (true when it stopped at max_results).
    """
    result = _get_client().find_in_spreadsheet(
        spreadsheet_id=spreadsheet_id_or_url,
        query=query,
        sheet_title=sheet_title,
        case_sensitive=case_sensitive,
        max_results=max_results,
    )
    return result.model_dump()


@mcp.tool(annotations=READ_ONLY)
def read_sheet_as_records(
    spreadsheet_id_or_url: str,
    sheet_title: str = "",
    value_render_option: str = "FORMATTED_VALUE",
    max_rows: int = 1000,
    header_row: int = 1,
    offset: int = 0,
) -> dict[str, Any]:
    """Read a worksheet and return each row as a dict keyed by the header row.

    This is the most LLM-friendly format — instead of a 2-D array you get a
    list of named records that are easy to reason about.

    Args:
        spreadsheet_id_or_url: Full Google Sheets URL *or* bare spreadsheet ID.
        sheet_title: Exact tab name.  Leave empty to read the tab the URL points at
            (its gid), or the first visible tab.
        value_render_option: FORMATTED_VALUE (default), UNFORMATTED_VALUE, or FORMULA.
        max_rows: Safety cap on data rows returned (default 1000, max 10000).
        header_row: Row that holds the column names (default 1).  If most names come back
            as ``column_B``, ``column_C``, the real header is lower: call again with its row.
        offset: Data rows to skip.  Pass ``next_offset`` from the last answer to go on.

    Returns:
        Dict with ``records`` (``[{"col_a": val, "col_b": val, ...}, ...]``), ``total_rows``
        and ``next_offset``.  When ``next_offset`` is not null there are more rows, so do not
        add up ``records`` as if they were all.  Missing cells are ``null``.  A repeated column
        name gets ``_2``, a blank one becomes ``column_<letter>``.
    """
    result = _get_client().read_sheet_as_records(
        spreadsheet_id=spreadsheet_id_or_url,
        sheet_title=sheet_title,
        value_render_option=value_render_option,
        max_rows=min(max_rows, 10000),
        header_row=header_row,
        offset=offset,
    )
    return result.model_dump()


@mcp.tool(annotations=READ_ONLY)
def read_comments(
    spreadsheet_id_or_url: str,
    sheet_title: str = "",
    include_resolved: bool = False,
) -> list[dict[str, Any]]:
    """Read the comment threads of a spreadsheet, with replies and the cell each one is on.

    Needs at least Commenter access; Google refuses this with view-only access.
    Cell notes (Insert > Note) are not comments and are not returned.

    Args:
        spreadsheet_id_or_url: Full Google Sheets URL *or* bare spreadsheet ID.
        sheet_title: If non-empty, only threads on this tab.
        include_resolved: Also return resolved threads (default False).

    Returns:
        List of thread dicts: sheet_title, a1_range, quoted_text, status and ``posts``
        (author, created, text), oldest first.
    """
    threads = _get_client().read_comments(
        spreadsheet_id=spreadsheet_id_or_url,
        sheet_title=sheet_title,
        include_resolved=include_resolved,
    )
    return [t.model_dump() for t in threads]


@mcp.tool(annotations=READ_ONLY)
def batch_read_ranges(
    spreadsheet_id_or_url: str,
    ranges: list[str],
    value_render_option: str = "FORMATTED_VALUE",
) -> list[dict[str, Any]]:
    """Read multiple A1-notation ranges in a single API call (efficient batching).

    Args:
        spreadsheet_id_or_url: Full Google Sheets URL *or* bare spreadsheet ID.
        ranges: List of A1 range strings, e.g. ``["Sheet1!A1:B5", "Sheet2!C1:C10"]``.
        value_render_option: FORMATTED_VALUE, UNFORMATTED_VALUE, or FORMULA.

    Returns:
        List of RangeData dicts in the same order as the input ranges.
    """
    results = _get_client().batch_read_ranges(
        spreadsheet_id=spreadsheet_id_or_url,
        ranges=ranges,
        value_render_option=value_render_option,
    )
    return [r.model_dump() for r in results]


# ---------------------------------------------------------------------------
# MCP Resources
# ---------------------------------------------------------------------------


@mcp.resource("spreadsheet://{spreadsheet_id}/info")
def spreadsheet_info_resource(spreadsheet_id: str) -> str:
    """Expose spreadsheet metadata as an MCP resource.

    URI: ``spreadsheet://<spreadsheet_id>/info``
    """
    info = _get_client().get_spreadsheet_info(spreadsheet_id)
    lines = [
        f"Title: {info.title}",
        f"Spreadsheet ID: {info.spreadsheet_id}",
        f"Locale: {info.locale}",
        f"Timezone: {info.time_zone}",
        "",
        "Sheets:",
    ]
    for s in info.sheets:
        lines.append(f"  [{s.index}] {s.title!r}  ({s.row_count} rows × {s.column_count} cols)")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description="Google Sheets MCP Server")
    parser.add_argument(
        "--http",
        action="store_true",
        help="Run with Streamable-HTTP transport instead of stdio (default).",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Host for HTTP transport (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Port for HTTP transport (default: 8000).",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable debug logging.",
    )
    args = parser.parse_args()

    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)
        mcp.settings.log_level = "DEBUG"

    if args.http:
        mcp.settings.host = args.host
        mcp.settings.port = args.port
        mcp.run(transport="streamable-http")
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
