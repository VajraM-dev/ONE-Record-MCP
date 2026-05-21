"""Application settings + per-node config loader."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"
NODES_YAML = CONFIG_DIR / "nodes.yaml"


class BearerAuth(BaseModel):
    type: Literal["bearer"] = "bearer"
    token_env: str


class BasicAuth(BaseModel):
    type: Literal["basic"] = "basic"
    username_env: str
    password_env: str


class OAuth2Auth(BaseModel):
    type: Literal["oauth2_client_credentials"] = "oauth2_client_credentials"
    client_id_env: str
    client_secret_env: str
    token_url: str
    scope: str | None = None


class MTLSAuth(BaseModel):
    type: Literal["mtls"] = "mtls"
    cert_path: str
    key_path: str


class PassthroughAuth(BaseModel):
    type: Literal["passthrough_header"] = "passthrough_header"
    header_name: str = "X-Upstream-Authorization"


AuthConfig = BearerAuth | BasicAuth | OAuth2Auth | MTLSAuth | PassthroughAuth


class NodeConfig(BaseModel):
    base_url: str
    auth: AuthConfig = Field(discriminator="type")
    connect_timeout_seconds: float = 5.0
    read_timeout_seconds: float = 30.0


class NodesFile(BaseModel):
    nodes: list[NodeConfig]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=CONFIG_DIR / "local.env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    log_level: str = "info"
    redis_url: str = "redis://localhost:6379/0"
    database_url: str | None = None


def load_nodes(path: Path = NODES_YAML) -> list[NodeConfig]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return NodesFile.model_validate(raw).nodes


settings = Settings()
