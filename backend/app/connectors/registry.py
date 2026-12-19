"""Select one provider per source before the first search."""
from collections.abc import Mapping
from typing import get_args

from app.config import Settings
from app.connectors.base import KnowledgeSource
from app.connectors.confluence import ConfluenceAdapter
from app.connectors.mock import MockConnector, MockIndex
from app.connectors.notion import NotionAdapter
from app.connectors.sharepoint import SharePointAdapter
from app.connectors.slack import SlackAdapter
from app.connectors.sync import SyncConnector
from app.models.knowledge import Source

ADAPTERS = {
    "wiki": ConfluenceAdapter,
    "notion": NotionAdapter,
    "slack": SlackAdapter,
    "sharepoint_pdf": SharePointAdapter,
}


def offline_registry() -> dict[Source, KnowledgeSource]:
    index = MockIndex(semantic_fallback=False)
    return {source: MockConnector(source, index) for source in get_args(Source)}


def selected_providers(settings: Settings) -> dict[Source, str]:
    return {
        "wiki": settings.wiki_provider,
        "notion": settings.notion_provider,
        "slack": settings.slack_provider,
        "sharepoint_pdf": settings.sharepoint_provider,
    }


def build_registry(
    settings: Settings, *, synced: Mapping[Source, SyncConnector] | None = None,
) -> dict[Source, KnowledgeSource]:
    index = MockIndex(semantic_fallback=settings.llm_provider != "local")
    registry: dict[Source, KnowledgeSource] = {}
    for source, provider in selected_providers(settings).items():
        if provider == "mock":
            registry[source] = MockConnector(source, index)
        elif provider == "sync":
            connector = synced.get(source) if synced else None
            if connector is None or connector.source != source:
                raise ValueError(f"Missing or mismatched sync adapter for {source}")
            registry[source] = connector
        elif provider == "live":
            ADAPTERS[source](settings)
            raise ValueError(f"Live transport for {source} is not installed. Choose mock or bind a sync feed.")
        else:
            raise ValueError(f"Unsupported provider for {source}. Check the source configuration.")
    return registry
