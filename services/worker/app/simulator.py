from __future__ import annotations

import random
from typing import Any, Literal

Scenario = Literal["healthy", "degraded", "failing"]

_SCENARIOS: dict[str, dict[str, float]] = {
    "healthy": {"error_rate": 0.0005, "p95_min": 80.0, "p95_max": 200.0},
    "degraded": {"error_rate": 0.003, "p95_min": 400.0, "p95_max": 700.0},
    "failing": {"error_rate": 0.02, "p95_min": 800.0, "p95_max": 1500.0},
}


def simulate_sample(
    version: str,
    scenario: Scenario,
    rng: random.Random,
    requests: int = 1000,
) -> dict[str, Any]:
    """Return one deterministic metric sample for the given scenario."""
    if scenario not in _SCENARIOS:
        raise ValueError(f"Unknown scenario: {scenario!r}")
    if requests < 0:
        raise ValueError("requests must be non-negative")
    cfg = _SCENARIOS[scenario]
    errors = sum(1 for _ in range(requests) if rng.random() < cfg["error_rate"])
    p95_ms = round(rng.uniform(cfg["p95_min"], cfg["p95_max"]), 2)
    return {"version": version, "requests": requests, "errors": errors, "p95_ms": p95_ms}
