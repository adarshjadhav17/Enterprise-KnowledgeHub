"""Normalize Microsoft Graph drive items after PDF extraction and scope resolution."""
from collections.abc import Mapping

from app.config import Settings
from app.connectors.sync import Delete, Upsert
from app.connectors.vendor import require_fields, require_scope, text_field


class SharePointAdapter:
    def __init__(self, settings: Settings):
        require_fields(sharepoint_tenant_id=settings.sharepoint_tenant_id,
                       sharepoint_client_id=settings.sharepoint_client_id,
                       sharepoint_client_secret=settings.sharepoint_client_secret,
                       sharepoint_site_id=settings.sharepoint_site_id,
                       sharepoint_drive_id=settings.sharepoint_drive_id)
        self.site = settings.sharepoint_site_id
        self.drive = settings.sharepoint_drive_id
        self.folder = settings.sharepoint_folder_id

    def normalize(self, item: Mapping[str, object], *, site: str, drive: str,
                  ancestors: tuple[str, ...], pdf_text: str, policy: str) -> Upsert | Delete:
        require_scope(site, (self.site,))
        require_scope(drive, (self.drive,))
        key = f"{drive}:{text_field(item, 'id')}"
        # Remove an existing entry when a file moves outside the selected subtree.
        if "deleted" in item or (self.folder and self.folder not in ancestors):
            return Delete(action="delete", document_id=key)
        file = item.get("file")
        if not isinstance(file, dict) or file.get("mimeType") != "application/pdf":
            return Delete(action="delete", document_id=key)
        return Upsert(action="upsert", document_id=key, title=text_field(item, "name"),
                      content=pdf_text, url=text_field(item, "webUrl"), policy=policy)
