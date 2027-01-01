"""ReleasePilot HTTP API."""

import os
import threading
import uuid
from collections import Counter
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import UTC, datetime
from itertools import pairwise
from typing import Any, Self

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field, field_validator, model_validator

from .analysis import TERMINAL, advance, evaluate_step, next_weight, slo_burn_rate
from .models import Action, CanaryStep, Decision, MetricSample, Release, ReleaseStatus
from .store import Store


class StepIn(BaseModel):
    weight: int = Field(ge=1, le=100)
    min_samples: int = Field(ge=1)
    max_error_rate: float = Field(ge=0, le=1)
    max_p95_ms: float = Field(gt=0)


def default_steps() -> list[StepIn]:
    return [
        StepIn(weight=weight, min_samples=3, max_error_rate=0.002, max_p95_ms=500)
        for weight in (5, 25, 50, 100)
    ]


class ReleaseIn(BaseModel):
    service: str = Field(min_length=1)
    version: str = Field(min_length=1)
    stable_version: str = Field(min_length=1)
    steps: list[StepIn] = Field(default_factory=default_steps, min_length=1)

    @field_validator("steps")
    @classmethod
    def weights_increase(cls, steps: list[StepIn]) -> list[StepIn]:
        if any(a.weight >= b.weight for a, b in pairwise(steps)):
            raise ValueError("step weights must be strictly increasing")
        return steps

    @model_validator(mode="after")
    def versions_differ(self) -> Self:
        if self.version == self.stable_version:
            raise ValueError("version must differ from stable_version")
        return self


class SampleIn(BaseModel):
    version: str = Field(min_length=1)
    requests: int = Field(ge=0)
    errors: int = Field(ge=0)
    p95_ms: float = Field(ge=0)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @model_validator(mode="after")
    def errors_within_requests(self) -> Self:
        if self.errors > self.requests:
            raise ValueError("errors cannot exceed requests")
        return self


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.store = Store(os.getenv("RELEASEPILOT_DB", "/tmp/releasepilot.db"))
    app.state.lock = threading.Lock()  # serialises read-modify-write (single process)
    app.state.releases_total = 0
    app.state.decisions = Counter({action: 0 for action in Action})
    yield


app = FastAPI(title="ReleasePilot", lifespan=lifespan)


def release_out(release: Release) -> dict[str, Any]:
    return {**asdict(release), "next_weight": next_weight(release)}


def find(store: Store, release_id: str) -> Release:
    release = store.get_release(release_id)
    if release is None:
        raise HTTPException(404, "release not found")
    return release


def find_active(store: Store, release_id: str) -> Release:
    release = find(store, release_id)
    if release.status in TERMINAL:
        raise HTTPException(409, f"release is already {release.status}")
    return release


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/metrics", response_class=PlainTextResponse)
def metrics(request: Request) -> str:
    state = request.app.state
    lines = [
        "# TYPE releasepilot_releases_total counter",
        f"releasepilot_releases_total {state.releases_total}",
        "# TYPE releasepilot_decisions_total counter",
    ]
    lines += [
        f'releasepilot_decisions_total{{action="{action}"}} {state.decisions[action]}'
        for action in Action
    ]
    return "\n".join(lines) + "\n"


@app.post("/releases", status_code=201)
def create_release(body: ReleaseIn, request: Request) -> dict[str, Any]:
    release = Release(
        id=uuid.uuid4().hex,
        service=body.service,
        version=body.version,
        stable_version=body.stable_version,
        status=ReleaseStatus.PENDING,
        current_step=0,
        steps=[CanaryStep(**step.model_dump()) for step in body.steps],
        created_at=datetime.now(UTC),
    )
    with request.app.state.lock:
        request.app.state.store.create_release(release)
        request.app.state.releases_total += 1
    return release_out(release)


@app.get("/releases")
def list_releases(request: Request) -> list[dict[str, Any]]:
    return [release_out(r) for r in request.app.state.store.list_releases()]


@app.get("/releases/{release_id}")
def get_release(release_id: str, request: Request) -> dict[str, Any]:
    return release_out(find(request.app.state.store, release_id))


@app.post("/releases/{release_id}/samples", status_code=201)
def add_sample(release_id: str, body: SampleIn, request: Request) -> dict[str, Any]:
    store: Store = request.app.state.store
    with request.app.state.lock:
        release = find_active(store, release_id)
        if body.version not in (release.version, release.stable_version):
            raise HTTPException(422, "version does not belong to this release")
        sample = MetricSample(release_id=release_id, **body.model_dump())
        store.add_sample(sample, release.current_step)
        if release.status is ReleaseStatus.PENDING:
            release.status = ReleaseStatus.CANARY
            store.save_release(release)
    return asdict(sample)


@app.post("/releases/{release_id}/evaluate")
def evaluate(release_id: str, request: Request) -> dict[str, Any]:
    store: Store = request.app.state.store
    with request.app.state.lock:
        release = find_active(store, release_id)
        decision = evaluate_step(release, store.samples_for(release_id, release.current_step))
        advance(release, decision)
        store.save_release(release)
        request.app.state.decisions[decision.action] += 1
    return {"decision": asdict(decision), "release": release_out(release)}


@app.post("/releases/{release_id}/rollback")
def rollback(release_id: str, request: Request) -> dict[str, Any]:
    store: Store = request.app.state.store
    with request.app.state.lock:
        release = find_active(store, release_id)
        samples = store.samples_for(release_id, release.current_step)
        observed = evaluate_step(release, samples)
        rate = observed.error_rate
        decision = Decision(Action.ROLLBACK, "manual rollback", rate, slo_burn_rate(rate))
        advance(release, decision)
        store.save_release(release)
        request.app.state.decisions[decision.action] += 1
    return {"decision": asdict(decision), "release": release_out(release)}
