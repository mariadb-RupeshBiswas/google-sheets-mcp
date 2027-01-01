"""Google Sheets API v4 wrapper (read-only).

All methods are synchronous because the Sheets REST API is called via
google-api-python-client, which uses httplib2 under the hood.  SDK v1 runs them
one at a time.  SDK v2 uses worker threads, and httplib2 is not thread safe.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from typing import Any, NoReturn

import google.auth.credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from g_sheet_mcp.models import (
    CellValue,
    CommentPost,
    CommentThread,
    FindResult,
    NamedRange,
    RangeData,
    SearchResult,
    SheetProperties,
    SheetRecords,
    SpreadsheetInfo,
    TableColumn,
    TableInfo,
)

logger = logging.getLogger(__name__)

_SPREADSHEET_ID_RE = re.compile(r"/spreadsheets/d/([a-zA-Z0-9_-]+)")

_GID_RE = re.compile(r"[?#&]gid=(\d+)")
# a cell (B3, R1C1) or two ends (A1:C9, A:C, 2:5); a bare word or number is a tab or named range
_A1_RE = re.compile(
    r"\$?[A-Z]{1,3}\$?\d+"
    r"|\$?[A-Z]{0,3}\$?\d*:\$?[A-Z]{0,3}\$?\d*"
    r"|R\d+C\d+(:R\d+C\d+)?",
    re.IGNORECASE,
)

_VALID_RENDER_OPTIONS = frozenset({"FORMATTED_VALUE", "UNFORMATTED_VALUE", "FORMULA"})

# Only what get_spreadsheet_info returns; without it Google sends every chart and format rule.
_INFO_FIELDS = (
    "properties(title,locale,timeZone),"
    "sheets(properties(sheetId,title,index,sheetType,hidden,gridProperties(rowCount,columnCount)),"
    "tables(name,range,columnProperties(columnName,columnType))),"
    "namedRanges(name,range)"
)

_client_lock = threading.Lock()


def _col_to_letter(col: int) -> str:
    """Convert a 1-based column index to A1-notation letters (e.g. 1 → A, 27 → AA)."""
    result = ""
    while col > 0:
        col, remainder = divmod(col - 1, 26)
        result = chr(65 + remainder) + result
    return result


def _a1(row: int, col: int) -> str:
    """Return A1 notation for a 1-based (row, col) pair."""
    return f"{_col_to_letter(col)}{row}"


def _quote_sheet(title: str) -> str:
    """Wrap a sheet title in single quotes for use in A1 range notation.

    The Sheets API requires ``'Sheet Name'!A1:Z10`` when the title contains
    spaces or special characters.  Single quotes inside the title are escaped
    by doubling them (``''``).
    """
    escaped = title.replace("'", "''")
    return f"'{escaped}'"


def _a1_range(sheet_title: str, grid: dict[str, int]) -> str:
    """Return a GridRange (0-based, end exclusive, missing side = open) as a full A1 range."""
    start = [grid.get("startRowIndex", 0) + 1, grid.get("startColumnIndex", 0) + 1]
    last_row, last_col = grid.get("endRowIndex"), grid.get("endColumnIndex")
    tab = _quote_sheet(sheet_title)
    if last_row is None and last_col is None:
        return tab
    if last_row is None and start[0] == 1 and last_col is not None:
        return f"{tab}!{_col_to_letter(start[1])}:{_col_to_letter(last_col)}"
    if last_col is None and start[1] == 1 and last_row is not None:
        return f"{tab}!{start[0]}:{last_row}"
    first = _a1(start[0], start[1])
    last = (_col_to_letter(last_col) if last_col else "") + (str(last_row) if last_row else "")
    return f"{tab}!{first}" if last in ("", first) else f"{tab}!{first}:{last}"


def _is_plain_a1(range_notation: str) -> bool:
    """True for A1, A:C or 2:5, false for a range with a tab, a tab name or a named range."""
    return _A1_RE.fullmatch(range_notation.strip()) is not None


def _column_names(header: list[Any], width: int) -> list[str]:
    """One distinct name per column, so no column can overwrite another one."""
    real = {str(h) for h in header}
    names: list[str] = []
    for i in range(width):
        text = str(header[i]) if i < len(header) else ""
        base = text if text.strip() else f"column_{_col_to_letter(i + 1)}"
        name, n = base, 2
        # a made-up name must not take the name of a real column either
        while name in names or (name != text and name in real):
            name, n = f"{base}_{n}", n + 1
        names.append(name)
    return names


def _validate_render_option(option: str) -> None:
    """Raise ValueError for unknown valueRenderOption strings."""
    if option not in _VALID_RENDER_OPTIONS:
        raise ValueError(
            f"Invalid value_render_option {option!r}. "
            f"Must be one of: {', '.join(sorted(_VALID_RENDER_OPTIONS))}"
        )


def spreadsheet_id_from_url(url: str) -> str:
    """Extract the spreadsheet ID from a full Google Sheets URL.

    Args:
        url: A Google Sheets URL such as
             https://docs.google.com/spreadsheets/d/SPREADSHEET_ID/edit#gid=0

    Returns:
        The extracted spreadsheet ID string.

    Raises:
        ValueError: If the URL does not contain a recognisable spreadsheet ID.
    """
    match = _SPREADSHEET_ID_RE.search(url)
    if match:
        return match.group(1)
    if re.match(r"^[a-zA-Z0-9_-]{20,}$", url):
        return url
    raise ValueError(
        f"Cannot extract a spreadsheet ID from: {url!r}\n"
        "Pass either a full Google Sheets URL or a bare spreadsheet ID."
    )


def _sheet_title_from_range(range_notation: str) -> str:
    """Extract the sheet title from an API-returned A1 range string."""
    if "!" not in range_notation:
        return ""
    prefix = range_notation.rsplit("!", 1)[0]
    if prefix.startswith("'") and prefix.endswith("'"):
        return prefix[1:-1].replace("''", "'")
    return prefix


class SheetsClient:
    """Thin read-only wrapper around the Google Sheets API v4."""

    def __init__(self, credentials: google.auth.credentials.Credentials) -> None:
        self._service = build(
            "sheets",
            "v4",
            credentials=credentials,
            cache_discovery=False,
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_spreadsheet_info(self, spreadsheet_id: str) -> SpreadsheetInfo:
        """Fetch metadata for a spreadsheet.

        Args:
            spreadsheet_id: Google Sheets spreadsheet ID or full URL.

        Returns:
            SpreadsheetInfo with title, locale, timezone, and all sheet tabs.

        Raises:
            ValueError: If spreadsheet_id is empty or whitespace.
            PermissionError: If user lacks read access (HTTP 403).
            FileNotFoundError: If spreadsheet does not exist (HTTP 404).
        """
        if not spreadsheet_id or not spreadsheet_id.strip():
            raise ValueError("spreadsheet_id must be a non-empty string.")
        spreadsheet_id = spreadsheet_id_from_url(spreadsheet_id)
        result = _execute(
            self._service.spreadsheets().get(spreadsheetId=spreadsheet_id, fields=_INFO_FIELDS),
            spreadsheet_id,
        )

        props = result.get("properties", {})
        sheets_raw = result.get("sheets", [])

        sheets = [
            SheetProperties(
                sheet_id=s["properties"].get("sheetId", 0),
                title=s["properties"].get("title", ""),
                index=s["properties"].get("index", 0),
                sheet_type=s["properties"].get("sheetType", "GRID"),
                row_count=s["properties"].get("gridProperties", {}).get("rowCount", 0),
                column_count=s["properties"].get("gridProperties", {}).get("columnCount", 0),
                hidden=s["properties"].get("hidden", False),
            )
            for s in sheets_raw
        ]
        titles = {s.sheet_id: s.title for s in sheets}
        tables = [
            TableInfo(
                name=t.get("name", ""),
                a1_range=_a1_range(titles.get(t["range"].get("sheetId", 0), ""), t["range"]),
                columns=[
                    TableColumn(
                        name=c.get("columnName", ""),
                        type=c.get("columnType", "COLUMN_TYPE_UNSPECIFIED"),
                    )
                    for c in t.get("columnProperties", [])
                ],
            )
            for s in sheets_raw
            for t in s.get("tables", [])
        ]
        # a named range whose cells were deleted has no range left
        named_ranges = [
            NamedRange(
                name=n.get("name", ""),
                a1_range=_a1_range(titles.get(n["range"].get("sheetId", 0), ""), n["range"]),
            )
            for n in result.get("namedRanges", [])
            if "range" in n
        ]

        return SpreadsheetInfo(
            spreadsheet_id=spreadsheet_id,
            title=props.get("title", ""),
            locale=props.get("locale", ""),
            time_zone=props.get("timeZone", ""),
            sheets=sheets,
            tables=tables,
            named_ranges=named_ranges,
        )

    def _tab_title(self, spreadsheet_id: str) -> str:
        """Title of the tab a link points at (gid), else of the first visible grid tab."""
        info = self.get_spreadsheet_info(spreadsheet_id)
        gids = _GID_RE.findall(spreadsheet_id)
        if not gids:
            grids = [s for s in info.sheets if s.sheet_type == "GRID"]
            if not grids:
                raise LookupError("This spreadsheet has no tab with cells.")
            return next((s.title for s in grids if not s.hidden), grids[0].title)
        # the browser keeps the open tab in the #fragment, which comes last
        gid = gids[-1]
        for tab in info.sheets:
            if tab.sheet_id == int(gid):
                if tab.sheet_type != "GRID":
                    raise ValueError(
                        f"Tab '{tab.title}' is of type {tab.sheet_type} and has no cells to read."
                    )
                return tab.title
        available = ", ".join(f"'{s.title}'" for s in info.sheets)
        raise LookupError(
            f"The tab in this link (gid={gid}) no longer exists. Available tabs: {available}"
        )

    def _with_tab(self, spreadsheet_id: str, ranges: list[str]) -> list[str]:
        """Put the tab of a pasted link in front of ranges that name no tab."""
        if _GID_RE.search(spreadsheet_id) is None or not any(_is_plain_a1(r) for r in ranges):
            return ranges
        tab = _quote_sheet(self._tab_title(spreadsheet_id))
        return [f"{tab}!{r.strip()}" if _is_plain_a1(r) else r for r in ranges]

    def read_range(
        self,
        spreadsheet_id: str,
        range_notation: str,
        value_render_option: str = "FORMATTED_VALUE",
    ) -> RangeData:
        """Read values from an A1-notation range.

        Args:
            spreadsheet_id: Google Sheets spreadsheet ID or full URL.
            range_notation: A1 notation such as ``Sheet1!A1:D10`` or just ``A1:D10``,
                or the name of a named range.  Without a tab name, the tab in the link is read.
            value_render_option: One of FORMATTED_VALUE (default), UNFORMATTED_VALUE,
                or FORMULA.

        Returns:
            RangeData containing the 2-D list of cell values.
        """
        if not range_notation or not range_notation.strip():
            raise ValueError("range_notation must be a non-empty string.")
        _validate_render_option(value_render_option)
        range_notation = self._with_tab(spreadsheet_id, [range_notation])[0]
        spreadsheet_id = spreadsheet_id_from_url(spreadsheet_id)
        result = _execute(
            self._service.spreadsheets()
            .values()
            .get(
                spreadsheetId=spreadsheet_id,
                range=range_notation,
                valueRenderOption=value_render_option,
            ),
            spreadsheet_id,
        )

        actual_range = result.get("range", range_notation)
        values: list[list[Any]] = result.get("values", [])

        sheet_title = _sheet_title_from_range(actual_range)
        row_count = len(values)
        col_count = max((len(r) for r in values), default=0)

        return RangeData(
            spreadsheet_id=spreadsheet_id,
            sheet_title=sheet_title,
            range_notation=actual_range,
            row_count=row_count,
            column_count=col_count,
            values=values,
        )

    def read_sheet(
        self,
        spreadsheet_id: str,
        sheet_title: str = "",
        value_render_option: str = "FORMATTED_VALUE",
    ) -> RangeData:
        """Read all data from one worksheet.

        Args:
            spreadsheet_id: Google Sheets spreadsheet ID or full URL.
            sheet_title: The exact tab name (case-sensitive).  Sheet names
                containing spaces or special characters are quoted automatically.
                Empty reads the tab in the link, or the first visible tab.
            value_render_option: FORMATTED_VALUE (default), UNFORMATTED_VALUE, or FORMULA.

        Returns:
            RangeData for the entire sheet content.
        """
        if not sheet_title.strip():
            sheet_title = self._tab_title(spreadsheet_id)
        return self.read_range(
            spreadsheet_id=spreadsheet_id,
            range_notation=_quote_sheet(sheet_title),
            value_render_option=value_render_option,
        )

    def get_cell(
        self,
        spreadsheet_id: str,
        sheet_title: str,
        row: int,
        column: int,
        value_render_option: str = "FORMATTED_VALUE",
    ) -> CellValue:
        """Read a single cell by 1-based row/column indices.

        Args:
            spreadsheet_id: Google Sheets spreadsheet ID or full URL.
            sheet_title: The exact worksheet tab name.  Empty reads the tab in the link.
            row: 1-based row number (row 1 is the first row).
            column: 1-based column number (1=A, 2=B, ...).
            value_render_option: FORMATTED_VALUE (default), UNFORMATTED_VALUE, or FORMULA.

        Returns:
            CellValue with row, column, a1_notation, and value.

        Raises:
            ValueError: If row or column is < 1.
        """
        if row < 1:
            raise ValueError(f"row must be >= 1, got {row}.")
        if column < 1:
            raise ValueError(f"column must be >= 1, got {column}.")
        if not sheet_title.strip():
            sheet_title = self._tab_title(spreadsheet_id)
        notation = _a1(row, column)
        full_range = f"{_quote_sheet(sheet_title)}!{notation}"
        result = self.read_range(
            spreadsheet_id=spreadsheet_id,
            range_notation=full_range,
            value_render_option=value_render_option,
        )
        value = result.values[0][0] if result.values and result.values[0] else None
        return CellValue(
            row=row,
            column=column,
            a1_notation=notation,
            value=value,
        )

    def find_in_spreadsheet(
        self,
        spreadsheet_id: str,
        query: str,
        sheet_title: str = "",
        case_sensitive: bool = False,
        max_results: int = 50,
    ) -> SearchResult:
        """Search for a substring across all or one sheet.

        Args:
            spreadsheet_id: Google Sheets spreadsheet ID or full URL.
            query: The text to search for.
            sheet_title: If provided, search only this tab. Otherwise search all sheets.
            case_sensitive: Whether to match case exactly (default False).
            max_results: Stop after finding this many matches.

        Returns:
            SearchResult with the matches, the tabs searched and skipped, and whether it
            stopped at max_results.

        Raises:
            ValueError: If query is empty or max_results <= 0.
            LookupError: If sheet_title is specified but does not exist.
        """
        spreadsheet_id = spreadsheet_id_from_url(spreadsheet_id)
        if not query or not query.strip():
            raise ValueError("query must be a non-empty string.")
        if max_results <= 0:
            raise ValueError(f"max_results must be > 0, got {max_results}.")
        max_results = min(max_results, 500)

        info = self.get_spreadsheet_info(spreadsheet_id)
        if sheet_title:
            target_sheets = [s for s in info.sheets if s.title == sheet_title]
            if not target_sheets:
                available = ", ".join(f"'{s.title}'" for s in info.sheets)
                raise LookupError(
                    f"Sheet '{sheet_title}' not found in spreadsheet '{spreadsheet_id}'. "
                    f"Available sheets: {available}"
                )
        else:
            target_sheets = list(info.sheets)

        matches: list[FindResult] = []
        searched: list[str] = []
        skipped = [s.title for s in target_sheets if s.sheet_type != "GRID"]
        needle = query if case_sensitive else query.lower()

        for sheet in target_sheets:
            if sheet.sheet_type != "GRID":
                continue
            searched.append(sheet.title)
            data = self.read_sheet(
                spreadsheet_id=spreadsheet_id,
                sheet_title=sheet.title,
            )
            for r_idx, row in enumerate(data.values, start=1):
                for c_idx, cell in enumerate(row, start=1):
                    cell_str = str(cell)
                    haystack = cell_str if case_sensitive else cell_str.lower()
                    if needle in haystack:
                        matches.append(
                            FindResult(
                                sheet_title=sheet.title,
                                row=r_idx,
                                column=c_idx,
                                a1_notation=_a1(r_idx, c_idx),
                                matched_value=cell_str,
                            )
                        )
                        if len(matches) >= max_results:
                            return SearchResult(
                                matches=matches,
                                searched_tabs=searched,
                                skipped_tabs=skipped,
                                more_matches=True,
                            )
        return SearchResult(
            matches=matches, searched_tabs=searched, skipped_tabs=skipped, more_matches=False
        )

    def read_sheet_as_records(
        self,
        spreadsheet_id: str,
        sheet_title: str = "",
        value_render_option: str = "FORMATTED_VALUE",
        max_rows: int = 1000,
        header_row: int = 1,
        offset: int = 0,
    ) -> SheetRecords:
        """Read worksheet data as a list of dicts keyed by the header row.

        This is the most LLM-friendly format for tabular data.  Every page reads the
        whole tab; for a very large one use read_range.

        Args:
            spreadsheet_id: Google Sheets spreadsheet ID or full URL.
            sheet_title: The exact tab name.  Empty reads the tab in the link, or the first one.
            value_render_option: FORMATTED_VALUE (default), UNFORMATTED_VALUE, or FORMULA.
            max_rows: Maximum number of data rows to return (excludes header row).
            header_row: 1-based row that holds the column names.
            offset: Data rows to skip, for the next page.

        Returns:
            SheetRecords with one dict per data row, the total row count and the next offset.
            Missing cells in a row are represented as None.

        Raises:
            ValueError: If max_rows, header_row or offset is out of range.
        """
        if max_rows <= 0:
            raise ValueError(f"max_rows must be > 0, got {max_rows}.")
        if header_row < 1:
            raise ValueError(f"header_row must be >= 1, got {header_row}.")
        if offset < 0:
            raise ValueError(f"offset must be >= 0, got {offset}.")
        data = self.read_sheet(
            spreadsheet_id=spreadsheet_id,
            sheet_title=sheet_title,
            value_render_option=value_render_option,
        )
        if data.values and header_row > data.row_count:
            raise ValueError(
                f"header_row {header_row} is below the data, the tab has {data.row_count} rows."
            )
        header = data.values[header_row - 1] if data.values else []
        rows = data.values[header_row:]
        width = max((len(r) for r in [header, *rows]), default=0)
        names = _column_names(header, width)
        end = offset + max_rows
        records = [
            dict(zip(names, [*row, *[None] * (width - len(row))], strict=True))
            for row in rows[offset:end]
        ]
        return SheetRecords(
            sheet_title=data.sheet_title,
            header_row=header_row,
            total_rows=len(rows),
            next_offset=end if end < len(rows) else None,
            records=records,
        )

    def read_comments(
        self,
        spreadsheet_id: str,
        sheet_title: str = "",
        include_resolved: bool = False,
    ) -> list[CommentThread]:
        """Read comment threads with their replies and cells.

        Args:
            spreadsheet_id: Google Sheets spreadsheet ID or full URL.
            sheet_title: If provided, only threads on this tab.
            include_resolved: Also return resolved threads (default False).

        Returns:
            List of CommentThread.  A thread whose cell was deleted has no tab and no range.

        Raises:
            LookupError: If sheet_title is specified but does not exist.
        """
        spreadsheet_id = spreadsheet_id_from_url(spreadsheet_id)
        result = _execute(
            self._service.spreadsheets().get(
                spreadsheetId=spreadsheet_id,
                commentsViewMode="COMMENTS_VIEW_MODE_INCLUDED",
                fields="comments,sheets(properties(sheetId,title),commentAnchors)",
            ),
            spreadsheet_id,
        )
        anchors: dict[str, tuple[str, str]] = {}
        titles: list[str] = []
        for sheet in result.get("sheets", []):
            title = sheet["properties"].get("title", "")
            titles.append(title)
            for anchor in sheet.get("commentAnchors", []):
                anchors[anchor["anchorId"]] = (title, _a1_range(title, anchor.get("range", {})))
        if sheet_title and sheet_title not in titles:
            available = ", ".join(f"'{t}'" for t in titles)
            raise LookupError(f"Sheet '{sheet_title}' not found. Available sheets: {available}")

        threads: list[CommentThread] = []
        for raw in result.get("comments", []):
            tab, a1_range = anchors.get(raw.get("anchorId", ""), (None, None))
            status = raw.get("status", "STATUS_UNSPECIFIED")
            if status == "RESOLVED" and not include_resolved:
                continue
            if sheet_title and tab != sheet_title:
                continue
            posts = [
                CommentPost(
                    author=post.get("author", {}).get("displayName"),
                    created=post.get("createTime"),
                    text=post.get("content", ""),
                )
                for post in [raw.get("headPost", {}), *raw.get("replies", [])]
                if not post.get("deleted")
            ]
            threads.append(
                CommentThread(
                    sheet_title=tab,
                    a1_range=a1_range,
                    quoted_text=raw.get("plainTextQuote"),
                    status=status,
                    posts=posts,
                )
            )
        return threads

    def batch_read_ranges(
        self,
        spreadsheet_id: str,
        ranges: list[str],
        value_render_option: str = "FORMATTED_VALUE",
    ) -> list[RangeData]:
        """Read multiple ranges in a single API call.

        Args:
            spreadsheet_id: Google Sheets spreadsheet ID or full URL.
            ranges: List of A1 range notations (e.g. ["Sheet1!A1:B5", "Sheet2!C1:C10"]).
            value_render_option: FORMATTED_VALUE (default), UNFORMATTED_VALUE, or FORMULA.

        Returns:
            List of RangeData, one per input range (same order).

        Raises:
            ValueError: If ranges is empty.
        """
        if not ranges:
            raise ValueError("ranges must contain at least one range notation.")
        _validate_render_option(value_render_option)
        ranges = self._with_tab(spreadsheet_id, ranges)
        spreadsheet_id = spreadsheet_id_from_url(spreadsheet_id)
        result = _execute(
            self._service.spreadsheets()
            .values()
            .batchGet(
                spreadsheetId=spreadsheet_id,
                ranges=ranges,
                valueRenderOption=value_render_option,
            ),
            spreadsheet_id,
        )

        output: list[RangeData] = []
        for vr in result.get("valueRanges", []):
            actual_range = vr.get("range", "")
            values = vr.get("values", [])

            sheet_title = _sheet_title_from_range(actual_range)
            output.append(
                RangeData(
                    spreadsheet_id=spreadsheet_id,
                    sheet_title=sheet_title,
                    range_notation=actual_range,
                    row_count=len(values),
                    column_count=max((len(r) for r in values), default=0),
                    values=values,
                )
            )
        return output


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------


def _execute(request: Any, spreadsheet_id: str) -> dict[str, Any]:
    """Run one API request, and try again when Google refuses for the moment.

    The client library's own retries also repeat a connection that hangs, four times 60
    seconds.  MCP clients give up sooner, so only quick failures are repeated, for 20 seconds.
    """
    give_up = time.monotonic() + 20
    pause = 1.0
    while True:
        try:
            result: dict[str, Any] = request.execute()
            return result
        except HttpError as exc:
            temporary = exc.resp.status >= 500 or _is_rate_limit(exc)
            if not temporary or time.monotonic() + pause > give_up:
                _raise_friendly(exc, spreadsheet_id)
        except ConnectionError:
            if time.monotonic() + pause > give_up:
                raise
        time.sleep(pause)
        pause *= 2


def _is_rate_limit(exc: HttpError) -> bool:
    """True for 429, and for the 403 that Google sends for a used-up quota."""
    reason = (exc.reason or "").lower()
    refused = exc.resp.status == 403 and ("quota" in reason or "rate limit" in reason)
    return exc.resp.status == 429 or refused


def _raise_friendly(exc: HttpError, spreadsheet_id: str) -> NoReturn:
    """Re-raise HttpError with a human-friendly message."""
    status = exc.resp.status
    reason = exc.reason or "no reason given"
    if _is_rate_limit(exc):
        raise RuntimeError(
            "Google Sheets API rate limit exceeded, also after retries. Wait a minute and try again."
        ) from exc
    if status == 400 and "office file" in reason.lower():
        raise ValueError(
            "This is an Excel file, not a Google Sheet. Open it in Google Sheets, choose "
            "File > Save as Google Sheets, and use the link of the new file."
        ) from exc
    if status == 400:
        raise LookupError(
            f"Google could not find this range: {reason}. "
            "Check the range, and the tab name with list_sheets."
        ) from exc
    if status == 403:
        raise PermissionError(
            f"Access denied to spreadsheet '{spreadsheet_id}'. Google says: {reason}\n"
            "Make sure:\n"
            "  1. You ran: gcloud auth login --enable-gdrive-access --update-adc\n"
            "  2. Your Google account has at least Viewer access to the spreadsheet, "
            "or Commenter access to read comments."
        ) from exc
    if status == 404:
        raise FileNotFoundError(
            f"Spreadsheet '{spreadsheet_id}' not found. "
            "Check the ID and that your account has access."
        ) from exc
    if status >= 500:
        raise RuntimeError(
            f"Google Sheets API server error (HTTP {status}). Try again later."
        ) from exc
    raise exc
