"""Normalize Confluence Cloud pages after converting their rich text to plain text."""
from collections.abc import Mapping
from urllib.parse import urlsplit

from app.config import Settings
from app.connectors.sync import Delete, Upsert
from app.connectors.vendor import ids, require_fields, require_scope, text_field


class ConfluenceAdapter:
    def __init__(self, settings: Settings):
        require_fields(confluence_base_url=settings.confluence_base_url,
                       confluence_email=settings.confluence_email,
                       confluence_api_token=settings.confluence_api_token)
        try:
            url = urlsplit(settings.confluence_base_url)
        except ValueError:
            raise ValueError("Invalid CONFLUENCE_BASE_URL") from None
        if (url.scheme != "https" or not url.hostname or url.username is not None
                or url.query or url.fragment or url.path.rstrip("/") not in ("", "/wiki")):
            raise ValueError("Expected a canonical HTTPS CONFLUENCE_BASE_URL")
        self.base_url = f"https://{url.netloc}/wiki"
        self.spaces = ids(settings.confluence_space_ids, "CONFLUENCE_SPACE_IDS")

    def normalize(self, page: Mapping[str, object], *, body_text: str, policy: str) -> Upsert | Delete:
        require_scope(text_field(page, "spaceId"), self.spaces)
        key = text_field(page, "id")
        if not key.isascii() or not key.isdecimal():
            raise ValueError("Invalid Confluence page ID")
        if text_field(page, "status") != "current":
            return Delete(action="delete", document_id=key)
        links = page.get("_links")
        if not isinstance(links, dict):
            raise ValueError("Missing Confluence links")
        path = text_field(links, "webui")
        if not path.startswith("/") or path.startswith("//") or ".." in path.split("/"):
            raise ValueError("Expected a relative Confluence page link")
        return Upsert(action="upsert", document_id=key, title=text_field(page, "title"),
                      content=body_text, url=self.base_url + path, policy=policy)
