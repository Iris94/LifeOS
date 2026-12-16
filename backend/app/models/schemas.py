from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

from app.models.agent import AgentRole
from app.models.agent_run import RunStatus


def _non_empty(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Must not be empty")
    return cleaned


class ProviderCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    base_url: HttpUrl
    # Write-only: encrypted before storage, never returned in responses.
    api_key: str = Field(min_length=1)
    default_model: str = Field(min_length=1, max_length=200)
    is_active: bool = True

    @field_validator("name", "default_model", mode="before")
    @classmethod
    def _clean_required_text(cls, value: Any) -> Any:
        if isinstance(value, str):
            return _non_empty(value)
        return value

    @field_validator("base_url", mode="before")
    @classmethod
    def _trim_base_url(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip().rstrip("/")
        return value


class ProviderUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    base_url: HttpUrl | None = None
    # None means "keep the stored key"; a value rotates it.
    api_key: str | None = Field(default=None, min_length=1)
    default_model: str | None = Field(default=None, min_length=1, max_length=200)
    is_active: bool | None = None

    @field_validator("base_url", mode="before")
    @classmethod
    def _trim_base_url(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip().rstrip("/")
        return value


class ProviderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    base_url: str
    default_model: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class TestConnectionResponse(BaseModel):
    ok: bool
    provider_id: UUID
    model: str
    latency_ms: int | None = None
    error: str | None = None


class AgentCreate(BaseModel):
    slug: str = Field(min_length=1, max_length=100, pattern=r"^[a-z][a-z0-9_-]*$")
    name: str = Field(min_length=1, max_length=200)
    role: AgentRole = "worker"
    md_spec_path: str = Field(min_length=1, max_length=500)
    provider_id: UUID | None = None
    model_override: str | None = Field(default=None, max_length=200)
    allowed_tools: list[str] = Field(default_factory=list)
    cron_schedule: str | None = Field(default=None, max_length=100)
    is_active: bool = True


class AgentUpdate(BaseModel):
    # slug is the lookup key and cannot be changed through PATCH.
    name: str | None = Field(default=None, min_length=1, max_length=200)
    role: AgentRole | None = None
    md_spec_path: str | None = Field(default=None, min_length=1, max_length=500)
    provider_id: UUID | None = None
    model_override: str | None = Field(default=None, max_length=200)
    allowed_tools: list[str] | None = None
    cron_schedule: str | None = Field(default=None, max_length=100)
    is_active: bool | None = None


class AgentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    slug: str
    name: str
    role: str
    md_spec_path: str
    provider_id: UUID | None
    model_override: str | None
    allowed_tools: list[str]
    cron_schedule: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    current_route: str = Field(default="", max_length=500)

    @field_validator("message", mode="before")
    @classmethod
    def _clean_message(cls, value: Any) -> Any:
        if isinstance(value, str):
            return _non_empty(value)
        return value


class ChatResponse(BaseModel):
    reply: str
    agent: str


class AgentRunRequest(BaseModel):
    input: dict[str, Any] = Field(default_factory=dict)


class AgentRunResponse(BaseModel):
    run_id: UUID
    agent_slug: str
    status: RunStatus
    output: dict[str, Any] | None = None
    error: str | None = None
