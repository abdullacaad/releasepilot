"""Domain models for ReleasePilot."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class ReleaseStatus(StrEnum):
    PENDING = "PENDING"
    CANARY = "CANARY"
    PROMOTING = "PROMOTING"
    PROMOTED = "PROMOTED"
    HELD = "HELD"
    ROLLED_BACK = "ROLLED_BACK"


class Action(StrEnum):
    PROMOTE = "PROMOTE"
    HOLD = "HOLD"
    ROLLBACK = "ROLLBACK"


@dataclass
class CanaryStep:
    weight: int
    min_samples: int
    max_error_rate: float
    max_p95_ms: float


@dataclass
class Release:
    id: str
    service: str
    version: str
    stable_version: str
    status: ReleaseStatus
    current_step: int
    steps: list[CanaryStep]
    created_at: datetime


@dataclass
class MetricSample:
    release_id: str
    version: str
    requests: int
    errors: int
    p95_ms: float
    timestamp: datetime


@dataclass
class Decision:
    action: Action
    reason: str
    error_rate: float
    burn_rate: float
