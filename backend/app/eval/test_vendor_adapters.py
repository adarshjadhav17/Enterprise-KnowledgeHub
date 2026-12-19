"""Synthetic provider records only. These tests never contact vendor services."""
from contextlib import redirect_stdout
from io import StringIO
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from pydantic import SecretStr, ValidationError

from app.config import Settings
from app.connectors import __main__ as preflight
from app.connectors.confluence import ConfluenceAdapter
from app.connectors.notion import NotionAdapter
from app.connectors.permissions import SourcePolicy
from app.connectors.registry import ADAPTERS, build_registry
from app.connectors.sharepoint import SharePointAdapter
from app.connectors.slack import SlackAdapter
from app.connectors.sync import ChangePage, Delete, SyncConnector
from app.mcp.servers import MCPClient
from app.models.schemas import Sensitivity


def fixture_settings(**changes):
    fields = dict(
        notion_api_token="fixture-only", notion_page_ids="first, second", notion_data_source_ids="db",
        slack_bot_token="fixture-only", slack_workspace_id="team", slack_channel_ids="channel",
        sharepoint_client_secret="fixture-only", sharepoint_tenant_id="tenant",
        sharepoint_client_id="client", sharepoint_site_id="site",
        sharepoint_drive_id="drive", sharepoint_folder_id="folder",
        confluence_base_url="https://example.org/wiki", confluence_api_token="fixture-only",
        confluence_email="demo@example.org", confluence_space_ids="42",
        wiki_provider="mock", notion_provider="mock", slack_provider="mock", sharepoint_provider="mock",
    )
    return Settings(_env_file=None, **{**fields, **changes})


class VendorTests(IsolatedAsyncioTestCase):
    def test_preflight_and_live_selection(self):
        output = StringIO()
        settings = fixture_settings()
        with patch.object(preflight, "get_settings", return_value=settings), redirect_stdout(output):
            preflight.main()
        self.assertEqual(output.getvalue().count("Fields present"), 4)
        self.assertNotIn("fixture-only", str(settings) + output.getvalue())
        for key in ("notion", "slack", "wiki", "sharepoint"):
            with self.subTest(source=key), self.assertRaisesRegex(ValueError, "Live transport"):
                build_registry(fixture_settings(**{key + "_provider": "live"}))
        with self.assertRaisesRegex(ValueError, "SLACK_BOT_TOKEN"):
            build_registry(fixture_settings(slack_provider="live", slack_bot_token=""))

    def test_incomplete_scopes_and_limits(self):
        for source, fields in (
            ("wiki", dict(confluence_base_url="http://example.org")),
            ("notion", dict(notion_page_ids="", notion_data_source_ids="")),
            ("slack", dict(slack_channel_ids="one,,two")),
            ("sharepoint_pdf", dict(sharepoint_drive_id="")),
        ):
            with self.subTest(source=source), self.assertRaises(ValueError):
                ADAPTERS[source](fixture_settings(**fields))
        for name in ("sync_interval_minutes", "sync_max_retries", "sync_timeout_seconds",
                     "sync_batch_size", "slack_history_days"):
            with self.subTest(name=name), self.assertRaises(ValidationError):
                fixture_settings(**{name: -1})

    async def test_notion_page_to_mcp(self):
        adapter = NotionAdapter(fixture_settings())
        fields = dict(title="Atlas", block_text="Atlas policy.", policy="team")
        page = dict(id="child", parent={"data_source_id": "db"}, url="https://example.org/child")
        item = adapter.normalize(page, **fields)
        self.assertEqual(item.document_id, "child")
        self.assertIsInstance(adapter.normalize(dict(id="second", in_trash=True), **fields), Delete)
        with self.assertRaises(ValueError):
            adapter.normalize({**page, "parent": {"data_source_id": "outside"}}, **fields)
        feed = AsyncMock()
        feed.fetch.return_value = ChangePage(source="notion", changes=(item,), cursor="next", more=False)
        policy = SourcePolicy.from_principals("HR", Sensitivity.INTERNAL, ["account"], {"account": "user"})
        sync = SyncConnector("notion", feed, AsyncMock(return_value=SecretStr("fixture")), {"team": policy})
        client = MCPClient({"notion": sync})
        rows, _ = await client.call("notion_mcp", "search", {"query": "atlas"})
        self.assertEqual(rows[0]["reader_ids"], ["user"])
        self.assertEqual(rows[0]["chunk_id"], "notion:child::0")

    def test_permissions_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "Unmapped"):
            SourcePolicy.from_principals("HR", Sensitivity.PUBLIC, ["unknown"], {})
        empty = SourcePolicy.from_principals("HR", Sensitivity.PUBLIC, [], {})
        self.assertEqual(empty.reader_ids, ())

    def test_slack_edit_delete_and_scope(self):
        adapter = SlackAdapter(fixture_settings())
        fields = dict(workspace="team", channel="channel", permalink="https://example.org/m", policy="staff")
        event = {"ts": "123.456", "text": "Original"}
        original = adapter.normalize(event, **fields)
        edit = adapter.normalize(dict(subtype="message_changed", message={**event, "text": "Revised"}), **fields)
        remove = adapter.normalize(dict(subtype="message_deleted", deleted_ts=event["ts"]), **fields)
        self.assertEqual(edit.content, "Revised")
        self.assertEqual(original.document_id, edit.document_id)
        self.assertEqual(edit.document_id, remove.document_id)
        with self.assertRaises(ValueError):
            adapter.normalize(event, **{**fields, "channel": "outside"})

    def test_sharepoint_pdf_move_delete(self):
        adapter = SharePointAdapter(fixture_settings())
        fields = dict(site="site", drive="drive", ancestors=("folder",), pdf_text="Example", policy="staff")
        item = dict(id="file", file={"mimeType": "application/pdf"}, name="A.pdf", webUrl="https://example.org/a")
        original = adapter.normalize(item, **fields)
        moved = adapter.normalize(item, **{**fields, "ancestors": ("other",)})
        removed = adapter.normalize(dict(id="file", deleted={}), **fields)
        self.assertIsInstance(moved, Delete)
        self.assertEqual(original.document_id, moved.document_id)
        self.assertEqual(moved, removed)
        with self.assertRaises(ValueError):
            adapter.normalize(item, **{**fields, "drive": "outside"})

    def test_wiki_space_and_relative_links(self):
        adapter = ConfluenceAdapter(fixture_settings())
        page = dict(id="1", spaceId="42", title="Wiki", status="current", _links={"webui": "/spaces/A/pages/1"})
        fields = dict(body_text="Example", policy="staff")
        self.assertEqual(str(adapter.normalize(page, **fields).url), "https://example.org/wiki/spaces/A/pages/1")
        self.assertIsInstance(adapter.normalize({**page, "status": "archived"}, **fields), Delete)
        for update in (dict(spaceId="7"), dict(_links={"webui": "//outside.org"})):
            with self.assertRaises(ValueError):
                adapter.normalize({**page, **update}, **fields)
