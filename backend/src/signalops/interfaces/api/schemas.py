from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DependencyResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    status: Literal["up", "down"]
    latency_ms: float = Field(serialization_alias="latencyMs")
    detail: str | None = None


class HealthResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ok", "degraded"]
    service: str
    version: str
    dependencies: list[DependencyResponse] | None = None


class ProblemDetail(BaseModel):
    type: str = "about:blank"
    title: str
    status: int
    detail: str
    instance: str
    code: str
    request_id: str = Field(serialization_alias="requestId")
