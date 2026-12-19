"""
Central configuration for the Enterprise Knowledge Search backend.
Uses OpenAI for chat or local cited excerpts. Retrieval searches a local TF-IDF index first and uses
OpenAI embeddings only when TF-IDF has no qualifying match.
"""
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    # --- LLM provider ---
    llm_provider: Literal["openai", "local"] = "openai"
    openai_api_key: str = Field(default="", repr=False)
    openai_chat_model: str = "gpt-4o-mini"

    # --- Knowledge sources ---
    wiki_provider: str = "mock"
    notion_provider: str = "mock"
    slack_provider: str = "mock"
    sharepoint_provider: str = "mock"

    notion_api_token: SecretStr = SecretStr("")
    notion_page_ids: str = ""
    notion_data_source_ids: str = ""

    slack_bot_token: SecretStr = SecretStr("")
    slack_workspace_id: str = ""
    slack_channel_ids: str = ""
    slack_history_days: int = Field(default=90, gt=0)

    sharepoint_tenant_id: str = ""
    sharepoint_client_id: str = ""
    sharepoint_client_secret: SecretStr = SecretStr("")
    sharepoint_site_id: str = ""
    sharepoint_drive_id: str = ""
    sharepoint_folder_id: str = ""

    confluence_base_url: str = ""
    confluence_email: str = ""
    confluence_api_token: SecretStr = SecretStr("")
    confluence_space_ids: str = ""

    sync_interval_minutes: int = Field(default=30, gt=0)
    sync_max_retries: int = Field(default=3, ge=0, le=4)
    sync_timeout_seconds: float = Field(default=10, gt=0, le=60)
    sync_batch_size: int = Field(default=100, gt=0, le=100)

    # --- Embeddings ---
    embedding_provider: Literal["tfidf_openai_fallback"] = "tfidf_openai_fallback"
    openai_embedding_model: str = "text-embedding-3-small"

    # Export only allow-listed metrics, never raw graph state.
    langsmith_endpoint: Literal[
        "https://api.smith.langchain.com",
        "https://aws.api.smith.langchain.com",
        "https://eu.api.smith.langchain.com",
        "https://apac.api.smith.langchain.com",
    ] = "https://api.smith.langchain.com"
    langsmith_metrics_enabled: bool = False
    langsmith_api_key: SecretStr = SecretStr("")
    langsmith_project: str = "Enterprise-KnowledgeHub"

    # --- App ---
    app_env: str = "development"
    cors_origins: str = "http://localhost:5173"
    top_k_per_source: int = Field(default=3, gt=0)
    tfidf_min_score: float = Field(default=0.10, ge=0, lt=1)
    semantic_min_score: float = Field(default=0.25, ge=0, lt=1)
    run_history_limit: int = Field(default=100, gt=0)
    chat_requests_per_hour: int = Field(default=20, gt=0, le=1000)
    max_context_chunks: int = Field(default=4, gt=0)

    # --- Pricing (USD per 1K tokens) —--
    price_embedding_per_1k: float = Field(default=0.00002, ge=0, allow_inf_nan=False)
    price_input_per_1k: float = 0.00015
    price_output_per_1k: float = 0.0006

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
