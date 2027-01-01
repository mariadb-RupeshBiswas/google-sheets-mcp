"""Tests on Google's real client with canned HTTP answers.

A MagicMock accepts any parameter and never refuses, so it cannot show an
unknown API parameter, a rate limit or a tab without cells.
"""

from __future__ import annotations

import json
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest
from googleapiclient.discovery import build
from googleapiclient.http import HttpMockSequence

from g_sheet_mcp.sheets import SheetsClient, _a1_range, _is_plain_a1

SHEET_ID = "test_spreadsheet_id_placeholder"
LINK = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit?gid=222#gid=222"

INFO = {
    "spreadsheetId": SHEET_ID,
    "properties": {"title": "Example", "locale": "en_US", "timeZone": "Etc/GMT"},
    "sheets": [
        {
            "properties": {
                "sheetId": 0,
                "title": "Summary",
                "index": 0,
                "sheetType": "GRID",
                "gridProperties": {"rowCount": 100, "columnCount": 26},
            }
        },
        {
            "properties": {
                "sheetId": 111,
                "title": "Chart 1",
                "index": 1,
                "sheetType": "OBJECT",
            }
        },
        {
            "properties": {
                "sheetId": 222,
                "title": "Bob's data",
                "index": 2,
                "sheetType": "GRID",
                "hidden": True,
                "gridProperties": {"rowCount": 50, "columnCount": 5},
            },
            "tables": [
                {
                    "name": "Orders",
                    "range": {
                        "sheetId": 222,
                        "startRowIndex": 2,
                        "endRowIndex": 10,
                        "startColumnIndex": 1,
                        "endColumnIndex": 3,
                    },
                    "columnProperties": [
                        {"columnName": "Item", "columnType": "TEXT"},
                        {"columnIndex": 1, "columnName": "Price", "columnType": "CURRENCY"},
                    ],
                }
            ],
        },
    ],
    "namedRanges": [
        {
            "name": "TaxRate",
            "range": {
                "startRowIndex": 0,
                "endRowIndex": 1,
                "startColumnIndex": 1,
                "endColumnIndex": 2,
            },
        }
    ],
}


def ok(body: dict) -> tuple[dict, str]:
    return {"status": "200"}, json.dumps(body)


def error(status: int, message: str, reason: str = "") -> tuple[dict, str]:
    details = {"code": status, "message": message, "errors": [{"reason": reason}]}
    return {"status": str(status)}, json.dumps({"error": details})


def values(*rows: list) -> tuple[dict, str]:
    return ok({"range": "'Bob''s data'!A1:E50", "values": list(rows)})


@pytest.fixture()
def api(clock):
    """Return (client, http) for a list of canned answers."""

    def make(*answers):
        http = HttpMockSequence(list(answers))
        service = build("sheets", "v4", http=http, cache_discovery=False)
        with patch("g_sheet_mcp.sheets.build", return_value=service):
            client = SheetsClient(credentials=None)
        return client, http

    return make


def query(http, call: int) -> dict[str, list[str]]:
    return parse_qs(urlparse(http.request_sequence[call][0]).query)


def path(http, call: int) -> str:
    return urlparse(http.request_sequence[call][0]).path


class TestInfo:
    def test_tables_named_ranges_and_hidden_tabs(self, api):
        client, http = api(ok(INFO))
        info = client.get_spreadsheet_info(SHEET_ID)
        assert [s.hidden for s in info.sheets] == [False, False, True]
        table = info.tables[0]
        assert (table.name, table.a1_range) == ("Orders", "'Bob''s data'!B3:C10")
        assert [(c.name, c.type) for c in table.columns] == [
            ("Item", "TEXT"),
            ("Price", "CURRENCY"),
        ]
        named = info.named_ranges[0]
        assert (named.name, named.a1_range) == ("TaxRate", "'Summary'!B1")
        assert "fields" in query(http, 0)


class TestTabFromLink:
    def test_range_without_a_tab_reads_the_tab_in_the_link(self, api):
        client, http = api(ok(INFO), values(["a"]))
        client.read_range(LINK, "A1:B2")
        assert "Bob%27%27s%20data" in path(http, 1)

    def test_range_with_a_tab_is_left_alone(self, api):
        client, http = api(values(["a"]))
        client.read_range(LINK, "Summary!A1:B2")
        assert path(http, 0).endswith("/values/Summary%21A1%3AB2")

    def test_fragment_wins_when_a_link_names_two_tabs(self, api):
        client, http = api(ok(INFO), values(["a"]))
        client.read_sheet(LINK.replace("?gid=222", "?gid=0"))
        assert "Bob%27%27s%20data" in path(http, 1)

    def test_named_range_is_left_alone(self, api):
        client, http = api(values(["a"]))
        client.read_range(LINK, "TaxRate")
        assert path(http, 0).endswith("/values/TaxRate")

    def test_batch_reads_the_tab_in_the_link(self, api):
        client, http = api(ok(INFO), ok({"valueRanges": []}))
        client.batch_read_ranges(LINK, ["A1", "Summary!B2"])
        assert query(http, 1)["ranges"] == ["'Bob''s data'!A1", "Summary!B2"]

    def test_sheet_title_is_optional(self, api):
        client, http = api(ok(INFO), values(["a"]))
        client.read_sheet(LINK)
        assert "Bob%27%27s%20data" in path(http, 1)

    def test_cell_of_the_tab_in_the_link(self, api):
        client, http = api(ok(INFO), values(["a"]))
        assert client.get_cell(LINK, "", 2, 3).a1_notation == "C2"
        assert "Bob%27%27s%20data%27%21C2" in path(http, 1)

    def test_link_without_a_tab_reads_the_first_grid(self, api):
        client, http = api(ok(INFO), values(["a"]))
        client.read_sheet(SHEET_ID)
        assert path(http, 1).endswith("/values/%27Summary%27")

    def test_link_to_a_deleted_tab_says_so(self, api):
        client, _ = api(ok(INFO))
        with pytest.raises(LookupError, match="no longer exists.*Summary"):
            client.read_sheet(LINK.replace("222", "999"))

    def test_link_to_a_chart_says_so(self, api):
        client, _ = api(ok(INFO))
        with pytest.raises(ValueError, match="Chart 1.*no cells"):
            client.read_sheet(LINK.replace("222", "111"))


class TestRecords:
    def test_no_column_is_lost(self, api):
        client, _ = api(values(["Name", "Total", "", "Total"], ["x", 1, 2, 3, 4]))
        result = client.read_sheet_as_records(SHEET_ID, "Bob's data")
        assert result.records == [
            {"Name": "x", "Total": 1, "column_C": 2, "Total_2": 3, "column_E": 4}
        ]

    def test_made_up_name_never_takes_a_real_one(self, api):
        client, _ = api(values(["A", "A", "A_2", "", "column_D"], [1, 2, 3, 4, 5]))
        result = client.read_sheet_as_records(SHEET_ID, "Bob's data")
        assert result.records == [{"A": 1, "A_3": 2, "A_2": 3, "column_D_2": 4, "column_D": 5}]

    def test_tab_title_with_an_exclamation_mark(self, api):
        client, _ = api(ok({"range": "'Hi! there'!A1:B2", "values": [["n"], [1]]}))
        assert client.read_sheet_as_records(SHEET_ID, "Hi! there").sheet_title == "Hi! there"

    def test_header_below_a_title_row(self, api):
        client, _ = api(values(["Report"], [], ["Name", "Age"], ["Ann", 30]))
        result = client.read_sheet_as_records(SHEET_ID, "Bob's data", header_row=3)
        assert result.records == [{"Name": "Ann", "Age": 30}]

    def test_says_when_there_are_more_rows(self, api):
        rows = [[i] for i in range(5)]
        client, _ = api(values(["n"], *rows), values(["n"], *rows))
        first = client.read_sheet_as_records(SHEET_ID, "Bob's data", max_rows=3)
        assert (first.total_rows, len(first.records), first.next_offset) == (5, 3, 3)
        last = client.read_sheet_as_records(SHEET_ID, "Bob's data", max_rows=3, offset=3)
        assert ([r["n"] for r in last.records], last.next_offset) == ([3, 4], None)

    def test_header_row_below_the_data_says_so(self, api):
        client, _ = api(values(["n"], [1]))
        with pytest.raises(ValueError, match="header_row 9.*2 rows"):
            client.read_sheet_as_records(SHEET_ID, "Bob's data", header_row=9)


class TestSearch:
    def test_names_the_tabs_it_could_not_read(self, api):
        client, http = api(ok(INFO), values(["needle"]), values(["nothing"]))
        result = client.find_in_spreadsheet(SHEET_ID, "needle")
        assert [m.sheet_title for m in result.matches] == ["Summary"]
        assert result.searched_tabs == ["Summary", "Bob's data"]
        assert result.skipped_tabs == ["Chart 1"]
        assert result.more_matches is False
        assert len(http.request_sequence) == 3

    def test_says_when_it_stopped_early(self, api):
        client, _ = api(ok(INFO), values(["needle", "needle", "needle"]))
        result = client.find_in_spreadsheet(SHEET_ID, "needle", max_results=2)
        assert (len(result.matches), result.more_matches) == (2, True)


class TestComments:
    ANSWER = {
        "sheets": [
            {
                "properties": {"sheetId": 222, "title": "Bob's data"},
                "commentAnchors": [
                    {
                        "anchorId": "a1",
                        "range": {
                            "sheetId": 222,
                            "startRowIndex": 4,
                            "endRowIndex": 5,
                            "startColumnIndex": 1,
                            "endColumnIndex": 2,
                        },
                    }
                ],
            }
        ],
        "comments": [
            {
                "commentId": "c1",
                "anchorId": "a1",
                "status": "OPEN",
                "plainTextQuote": "42",
                "headPost": {
                    "content": "Is this final?",
                    "createTime": "2026-10-01T09:00:00Z",
                    "author": {"displayName": "Ann"},
                },
                "replies": [
                    {"content": "Yes", "author": {"displayName": "Ben"}},
                    {"deleted": True},
                ],
            },
            {
                "commentId": "c2",
                "anchorId": "gone",
                "status": "RESOLVED",
                "headPost": {"content": "Old", "author": {"anonymous": True}},
            },
        ],
    }

    def test_open_threads_with_their_cell(self, api):
        client, http = api(ok(self.ANSWER))
        threads = client.read_comments(SHEET_ID)
        assert query(http, 0)["commentsViewMode"] == ["COMMENTS_VIEW_MODE_INCLUDED"]
        assert len(threads) == 1
        assert (threads[0].a1_range, threads[0].quoted_text) == ("'Bob''s data'!B5", "42")
        assert [(p.author, p.text) for p in threads[0].posts] == [
            ("Ann", "Is this final?"),
            ("Ben", "Yes"),
        ]

    def test_resolved_threads_on_request(self, api):
        client, _ = api(ok(self.ANSWER))
        threads = client.read_comments(SHEET_ID, include_resolved=True)
        assert (threads[1].status, threads[1].a1_range) == ("RESOLVED", None)
        assert threads[1].posts[0].author is None


class TestErrors:
    def test_rate_limit_is_retried(self, api):
        client, http = api(error(429, "Quota exceeded"), error(503, "Busy"), values(["a"]))
        assert client.read_range(SHEET_ID, "Summary!A1").values == [["a"]]
        assert len(http.request_sequence) == 3

    @pytest.mark.parametrize("message", ["Quota exceeded for quota metric", "Rate Limit Exceeded"])
    def test_quota_error_is_not_called_access_denied(self, api, clock, message):
        client, http = api(*[error(403, message, "rateLimitExceeded")] * 9)
        with pytest.raises(RuntimeError, match="rate limit"):
            client.read_range(SHEET_ID, "Summary!A1")
        assert len(http.request_sequence) > 1
        assert clock.seconds <= 20

    def test_hanging_connection_is_not_tried_again(self, api):
        client, http = api()
        calls = []

        def hang(*args, **kwargs):
            calls.append(args)
            raise TimeoutError("timed out")

        http.request = hang
        with pytest.raises(TimeoutError):
            client.read_range(SHEET_ID, "Summary!A1")
        assert len(calls) == 1

    def test_cut_connection_is_tried_again(self, api):
        client, http = api(values(["a"]))
        request = http.request
        calls = []

        def cut_once(*args, **kwargs):
            calls.append(args)
            if len(calls) == 1:
                raise ConnectionResetError("Connection reset by peer")
            return request(*args, **kwargs)

        http.request = cut_once
        assert client.read_range(SHEET_ID, "Summary!A1").values == [["a"]]
        assert len(calls) == 2

    def test_slow_refusal_is_not_tried_again(self, api, clock):
        client, http = api(error(503, "Deadline exceeded"), values(["a"]))
        request = http.request

        def slow(*args, **kwargs):
            clock.seconds += 50
            return request(*args, **kwargs)

        http.request = slow
        with pytest.raises(RuntimeError, match="server error"):
            client.read_range(SHEET_ID, "Summary!A1")
        assert clock.seconds == 50

    def test_access_denied_repeats_what_google_said(self, api):
        client, _ = api(error(403, "The caller does not have permission", "forbidden"))
        with pytest.raises(PermissionError, match="The caller does not have permission"):
            client.read_range(SHEET_ID, "Summary!A1")

    def test_excel_file_says_how_to_convert_it(self, api):
        message = "This operation is not supported for this document. The document must not be an Office file."
        client, _ = api(error(400, message, "failedPrecondition"))
        with pytest.raises(ValueError, match="Excel file.*Save as Google Sheets"):
            client.read_range(SHEET_ID, "Summary!A1")

    def test_comments_need_more_than_view_access(self, api):
        message = "You do not have permission to view comments on this spreadsheet."
        client, _ = api(error(403, message, "forbidden"))
        with pytest.raises(PermissionError, match="(?s)view comments.*Commenter"):
            client.read_comments(SHEET_ID)

    def test_unknown_tab_points_to_list_sheets(self, api):
        client, _ = api(error(400, "Unable to parse range: 'Nope'"))
        with pytest.raises(LookupError, match="Unable to parse range.*list_sheets"):
            client.read_sheet(SHEET_ID, "Nope")


@pytest.mark.parametrize(
    ("grid", "expected"),
    [
        ({"startRowIndex": 2, "endRowIndex": 3, "startColumnIndex": 1, "endColumnIndex": 2}, "!B3"),
        ({"endRowIndex": 9, "endColumnIndex": 3}, "!A1:C9"),
        ({"startColumnIndex": 1, "endColumnIndex": 3}, "!B:C"),
        ({"startRowIndex": 1, "startColumnIndex": 0, "endColumnIndex": 2}, "!A2:B"),
        ({"startRowIndex": 1, "endRowIndex": 5}, "!2:5"),
        ({"startRowIndex": 2, "endRowIndex": 9, "startColumnIndex": 1}, "!B3:9"),
        ({"startRowIndex": 2}, ""),
        ({}, ""),
    ],
)
def test_grid_range_as_a1(grid, expected):
    assert _a1_range("Tab", grid) == f"'Tab'{expected}"


@pytest.mark.parametrize(
    ("text", "plain"),
    [
        ("A1", True),
        ("$B$2:D10", True),
        ("A:C", True),
        ("2:5", True),
        ("Q1", True),
        ("R1C1:R2C2", True),
        ("r2c3", True),
        ("Sheet1!A1", False),
        ("2027", False),
        ("TaxRate", False),
        ("Tax", False),
        ("Budget 2027", False),
    ],
)
def test_plain_a1(text, plain):
    assert _is_plain_a1(text) is plain
