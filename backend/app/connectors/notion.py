"""Normalize Notion page metadata and already-paginated block text."""
from collections.abc import Mapping

from app.config import Settings
from app.connectors.sync import Delete, Upsert
from app.connectors.vendor import ids, require_fields, require_scope, text_field


class NotionAdapter:
    def __init__(self, settings: Settings):
        require_fields(notion_api_token=settings.notion_api_token)
        self.pages = ids(settings.notion_page_ids, "NOTION_PAGE_IDS") if settings.notion_page_ids else ()
        self.data_sources = (ids(settings.notion_data_source_ids, "NOTION_DATA_SOURCE_IDS")
                             if settings.notion_data_source_ids else ())
        if not self.pages and not self.data_sources:
            raise ValueError("Missing NOTION_PAGE_IDS or NOTION_DATA_SOURCE_IDS")

    def normalize(self, page: Mapping[str, object], *, title: str, block_text: str,
                  policy: str) -> Upsert | Delete:
        page_id = text_field(page, "id")
        if page_id not in self.pages:
            parent = page.get("parent")
            if not isinstance(parent, dict):
                raise ValueError("Missing Notion parent")
            require_scope(text_field(parent, "data_source_id"), self.data_sources)
        if page.get("archived") is True or page.get("in_trash") is True:
            return Delete(action="delete", document_id=page_id)
        return Upsert(action="upsert", document_id=page_id, title=title, content=block_text,
                      url=text_field(page, "url"), policy=policy)
