"""Pydantic models for Google Sheets MCP responses."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class SheetProperties(BaseModel):
    """Properties of a single worksheet (tab) inside a spreadsheet."""

    sheet_id: int = Field(description="Numeric ID of the sheet")
    title: str = Field(description="Human-readable name of the sheet tab")
    index: int = Field(description="Zero-based position of the sheet among all tabs")
    sheet_type: str = Field(description="Sheet type, e.g. GRID, OBJECT, DATA_SOURCE")
    row_count: int = Field(description="Number of rows in the grid")
    column_count: int = Field(description="Number of columns in the grid")
    hidden: bool = Field(default=False, description="True when the tab is hidden in the UI")


class TableColumn(BaseModel):
    """One column of a Google Sheets table."""

    name: str
    type: str = Field(description="Column type, e.g. TEXT, DATE, CURRENCY, DROPDOWN")


class TableInfo(BaseModel):
    """A table (Insert > Table) and where it sits."""

    name: str
    a1_range: str = Field(description="Full range with tab name, ready for read_range")
    columns: list[TableColumn]


class NamedRange(BaseModel):
    """A named range and where it points."""

    name: str
    a1_range: str = Field(description="Full range with tab name, ready for read_range")


class SpreadsheetInfo(BaseModel):
    """High-level metadata about a Google Spreadsheet."""

    spreadsheet_id: str = Field(description="Unique spreadsheet identifier")
    title: str = Field(description="Title shown in Google Drive")
    locale: str = Field(description="Locale setting for the spreadsheet")
    time_zone: str = Field(description="Time-zone for date/time cells")
    sheets: list[SheetProperties] = Field(description="All worksheets (tabs) in this spreadsheet")
    tables: list[TableInfo] = Field(default_factory=list, description="Tables in all tabs")
    named_ranges: list[NamedRange] = Field(default_factory=list, description="Named ranges")


class CellValue(BaseModel):
    """A single cell's value and location."""

    row: int = Field(description="1-based row index")
    column: int = Field(description="1-based column index")
    a1_notation: str = Field(description="A1 notation, e.g. 'B3'")
    value: Any = Field(default=None, description="The cell value (str, int, float, bool, or None)")


class RangeData(BaseModel):
    """Values read from an A1-notation range."""

    spreadsheet_id: str
    sheet_title: str
    range_notation: str = Field(description="Actual range returned by the API, e.g. Sheet1!A1:D10")
    row_count: int
    column_count: int
    values: list[list[Any]] = Field(
        description="2-D list of cell values; missing trailing cells are omitted by the API"
    )


class FindResult(BaseModel):
    """A cell that matched a search query."""

    sheet_title: str
    row: int = Field(description="1-based row index")
    column: int = Field(description="1-based column index")
    a1_notation: str
    matched_value: str


class SearchResult(BaseModel):
    """Matches, plus what the search did and did not cover."""

    matches: list[FindResult]
    searched_tabs: list[str]
    skipped_tabs: list[str] = Field(
        description="Chart and connected-data tabs; Google returns no cells for them"
    )
    more_matches: bool = Field(
        description="True when the search stopped at max_results, so there may be more"
    )


class SheetRecords(BaseModel):
    """Rows as records, plus how many rows there are in total."""

    sheet_title: str
    header_row: int = Field(description="1-based row the column names came from")
    total_rows: int = Field(description="Data rows below the header, returned or not")
    next_offset: int | None = Field(description="offset for the next page, null on the last page")
    records: list[dict[str, Any]]


class CommentPost(BaseModel):
    """One message in a comment thread."""

    author: str | None = Field(default=None, description="Display name, null when anonymous")
    created: str | None = Field(default=None, description="Creation time in UTC")
    text: str


class CommentThread(BaseModel):
    """A comment and its replies, oldest first."""

    sheet_title: str | None = Field(default=None, description="Null when the cell was deleted")
    a1_range: str | None = Field(default=None, description="Null when the cell was deleted")
    quoted_text: str | None = Field(default=None, description="Cell text when it was commented")
    status: str = Field(description="OPEN or RESOLVED")
    posts: list[CommentPost]
