from __future__ import annotations

import random
from typing import Any

import pytest
from fastapi.testclient import TestClient

from services.demo import app as demo_app
from services.worker.app.runner import run_scenario
from services.worker.app.simulator import simulate_sample


class FakeReleasePilotClient:
    """In-memory stand-in matching the Step 1 ReleasePilot API contract."""

    def __init__(self) -> None:
        self.releases: dict[str, dict[str, Any]] = {}
        self.samples: dict[str, list[dict[str, Any]]] = {}
        self._seq = 0

    def create_release(self, service: str, version: str,
                       stable_version: str) -> dict[str, Any]:
        self._seq += 1
        release_id = f"rel-{self._seq}"
        steps = [{"weight": w, "min_samples": 3, "max_error_rate": 0.002,
                  "max_p95_ms": 500} for w in (5, 25, 50, 100)]
        release = {"id": release_id, "service": service, "version": version,
                   "stable_version": stable_version, "status": "CANARY",
                   "current_step": 0, "steps": steps, "next_weight": 5}
        self.releases[release_id] = release
        self.samples[release_id] = []
        return dict(release)

    def add_sample(self, release_id: str, version: str, requests: int, errors: int,
                   p95_ms: float) -> dict[str, Any]:
        sample = {"version": version, "requests": requests, "errors": errors,
                  "p95_ms": p95_ms}
        self.samples[release_id].append(sample)
        return sample

    def evaluate(self, release_id: str) -> dict[str, Any]:
        release = self.releases[release_id]
        step = release["steps"][release["current_step"]]
        items = self.samples[release_id][-3:]
        total_req = sum(int(s["requests"]) for s in items)
        total_err = sum(int(s["errors"]) for s in items)
        max_p95 = max((float(s["p95_ms"]) for s in items), default=0.0)
        error_rate = (total_err / total_req) if total_req else 0.0
        burn_rate = error_rate / 0.001
        if error_rate > float(step["max_error_rate"]) * 2 or burn_rate > 4:
            action, reason = "ROLLBACK", "threshold exceeded"
            release["status"] = "ROLLED_BACK"
        elif error_rate > float(step["max_error_rate"]) or max_p95 > float(step["max_p95_ms"]):
            action, reason = "HOLD", "elevated error rate or latency"
            release["status"] = "HELD"
        else:
            action, reason = "PROMOTE", "within SLO"
            if release["current_step"] + 1 >= len(release["steps"]):
                release["status"] = "PROMOTED"
                release["next_weight"] = 100
            else:
                release["current_step"] += 1
                release["status"] = "PROMOTING"
                release["next_weight"] = release["steps"][release["current_step"]]["weight"]
        decision = {"action": action, "reason": reason, "error_rate": error_rate,
                    "burn_rate": burn_rate}
        return {"decision": decision, "release": dict(release)}

    def get_release(self, release_id: str) -> dict[str, Any]:
        return dict(self.releases[release_id])


def test_simulator_is_deterministic_for_same_seed() -> None:
    assert simulate_sample("v2", "healthy", random.Random(123)) == \
        simulate_sample("v2", "healthy", random.Random(123))


def test_simulator_rejects_unknown_scenario() -> None:
    with pytest.raises(ValueError, match="Unknown scenario"):
        simulate_sample("v2", "unknown", random.Random(1))  # type: ignore[arg-type]


def test_simulator_error_rate_ordering() -> None:
    totals: dict[str, float] = {}
    for scenario in ("healthy", "degraded", "failing"):
        rng = random.Random(99)
        samples = [simulate_sample("v2", scenario, rng, requests=5000)  # type: ignore[arg-type]
                   for _ in range(40)]
        totals[scenario] = sum(int(s["errors"]) for s in samples) / \
            sum(int(s["requests"]) for s in samples)
    assert totals["failing"] > totals["degraded"] > totals["healthy"]


def test_runner_healthy_promotes_to_completion() -> None:
    client = FakeReleasePilotClient()
    decisions = run_scenario(client=client, service="demo", version="v2",
                             stable_version="v1", scenario="healthy", seed=42)
    assert len(decisions) == 4
    assert all(d["action"] == "PROMOTE" for d in decisions)
    assert client.get_release("rel-1")["status"] == "PROMOTED"


def test_runner_failing_rolls_back_immediately() -> None:
    client = FakeReleasePilotClient()
    decisions = run_scenario(client=client, service="demo", version="v2",
                             stable_version="v1", scenario="failing", seed=42)
    assert len(decisions) == 1
    assert decisions[0]["action"] == "ROLLBACK"
    assert client.get_release("rel-1")["status"] == "ROLLED_BACK"


def test_demo_version_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    demo_app.reset_state()
    monkeypatch.setenv("DEMO_VERSION", "v2")
    resp = TestClient(demo_app.app).get("/version")
    assert resp.status_code == 200
    assert resp.json() == {"version": "v2"}


def test_demo_work_deterministic_error_rate(monkeypatch: pytest.MonkeyPatch) -> None:
    demo_app.reset_state()
    monkeypatch.setenv("DEMO_VERSION", "v2")
    monkeypatch.setenv("DEMO_ERROR_RATE", "0.25")
    client = TestClient(demo_app.app)
    statuses = [client.get("/work").status_code for _ in range(8)]
    assert statuses.count(500) == 2
    assert statuses.count(200) == 6


def test_demo_metrics_counters(monkeypatch: pytest.MonkeyPatch) -> None:
    demo_app.reset_state()
    monkeypatch.setenv("DEMO_VERSION", "v3")
    monkeypatch.setenv("DEMO_ERROR_RATE", "0.5")
    client = TestClient(demo_app.app)
    client.get("/work")
    client.get("/work")
    body = client.get("/metrics").text
    assert 'demo_requests_total{version="v3",status="200"} 1' in body
    assert 'demo_requests_total{version="v3",status="500"} 1' in body
