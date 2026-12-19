"""Normalize Slack channel events using the original message timestamp as ID."""
from collections.abc import Mapping

from app.config import Settings
from app.connectors.sync import Delete, Upsert
from app.connectors.vendor import ids, require_fields, require_scope, text_field


class SlackAdapter:
    def __init__(self, settings: Settings):
        require_fields(slack_bot_token=settings.slack_bot_token,
                       slack_workspace_id=settings.slack_workspace_id)
        self.workspace_id = settings.slack_workspace_id
        self.channels = ids(settings.slack_channel_ids, "SLACK_CHANNEL_IDS")
        self.history_days = settings.slack_history_days

    def normalize(self, event: Mapping[str, object], *, workspace: str, channel: str,
                  permalink: str, policy: str) -> Upsert | Delete:
        require_scope(workspace, (self.workspace_id,))
        require_scope(channel, self.channels)
        prefix = f"{workspace}:{channel}:"
        if event.get("subtype") == "message_deleted":
            return Delete(action="delete", document_id=prefix + text_field(event, "deleted_ts"))
        message = event.get("message") if event.get("subtype") == "message_changed" else event
        if not isinstance(message, Mapping):
            raise ValueError("Invalid Slack message")
        return Upsert(action="upsert", document_id=prefix + text_field(message, "ts"),
                      title=f"Slack channel {channel}", content=text_field(message, "text"),
                      url=permalink, policy=policy)
