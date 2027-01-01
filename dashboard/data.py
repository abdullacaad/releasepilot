"""Pure simulation logic for the ReleasePilot dashboard (no Streamlit)."""
from __future__ import annotations

import random
from typing import Any

STEPS = (5, 25, 50, 100)
MIN_SAMPLES = 3
REQUESTS_PER_SAMPLE = 1000
MAX_ERROR_RATE = 0.002
MAX_P95_MS = 500.0
MAX_HOLD_ROUNDS = 4
PROFILES = {"healthy": (0.0005, 80.0, 200.0), "degraded": (0.003, 400.0, 700.0),
            "failing": (0.02, 800.0, 1500.0)}


def _sample(version: str, scenario: str, rng: random.Random) -> dict[str, Any]:
    try:
        from services.worker.app.simulator import simulate_sample
        s = simulate_sample(version, scenario, rng)  # type: ignore[arg-type]
        return {"version": version, "requests": int(s["requests"]),
                "errors": int(s["errors"]), "p95_ms": float(s["p95_ms"])}
    except Exception:  # noqa: BLE001
        rate, lo, hi = PROFILES[scenario]
        errors = sum(1 for _ in range(REQUESTS_PER_SAMPLE) if rng.random() < rate)
        return {"version": version, "requests": REQUESTS_PER_SAMPLE, "errors": errors,
                "p95_ms": round(rng.uniform(lo, hi), 2)}


def _burn(error_rate: float, slo_target: float) -> float:
    try:
        from services.api.app.analysis import slo_burn_rate
        return float(slo_burn_rate(error_rate, slo_target=slo_target))
    except Exception:  # noqa: BLE001
        return error_rate / max(1.0 - slo_target, 1e-6)


def _evaluate(error_rate: float, burn: float, p95: float, count: int) -> tuple[str, str]:
    if error_rate > MAX_ERROR_RATE * 2:
        return "ROLLBACK", "error rate above twice the step limit"
    if burn > 4:
        return "ROLLBACK", "SLO burn rate above 4"
    if count < MIN_SAMPLES:
        return "HOLD", "not enough samples for this step"
    if error_rate > MAX_ERROR_RATE:
        return "HOLD", "error rate above the step limit"
    if p95 > MAX_P95_MS:
        return "HOLD", "p95 latency above the step limit"
    return "PROMOTE", "all step thresholds met"


def simulate_release(scenario: str, seed: int = 42, service: str = "demo",
                     version: str = "v2", stable_version: str = "v1",
                     slo_target: float = 0.999) -> dict[str, Any]:
    if scenario not in PROFILES:
        raise ValueError(f"scenario must be one of: {', '.join(sorted(PROFILES))}")
    if not 0.0 < slo_target < 1.0:
        raise ValueError("slo_target must be between 0 and 1, exclusive")
    _ = (service, stable_version)
    rng = random.Random(seed)
    decisions: list[dict[str, Any]] = []
    promoted = 0
    final_status = "HELD"
    total_req = total_err = 0
    for idx, weight in enumerate(STEPS, start=1):
        samples: list[dict[str, Any]] = []
        action, reason = "HOLD", "not enough samples for this step"
        for _round in range(MAX_HOLD_ROUNDS):
            for _ in range(MIN_SAMPLES):
                s = _sample(version, scenario, rng)
                samples.append(s)
                total_req += s["requests"]; total_err += s["errors"]
            req = sum(s["requests"] for s in samples)
            err = sum(s["errors"] for s in samples)
            rate = err / req if req else 0.0
            p95 = max(s["p95_ms"] for s in samples)
            action, reason = _evaluate(rate, _burn(rate, slo_target), p95, len(samples))
            if action != "HOLD":
                break
        req = sum(s["requests"] for s in samples)
        err = sum(s["errors"] for s in samples)
        rate = err / req if req else 0.0
        decisions.append({"step": idx, "weight": weight, "samples": len(samples),
                          "error_rate": rate, "burn_rate": _burn(rate, slo_target),
                          "p95_worst": max(s["p95_ms"] for s in samples),
                          "action": action, "reason": reason})
        if action == "PROMOTE":
            promoted += 1
            if idx == len(STEPS):
                final_status = "PROMOTED"
            continue
        final_status = "ROLLED_BACK" if action == "ROLLBACK" else "HELD"
        break
    overall = total_err / total_req if total_req else 0.0
    consumed = max(0.0, overall / max(1.0 - slo_target, 1e-6) * 100.0)
    return {"decisions": decisions, "final_status": final_status,
            "steps_promoted": promoted, "error_budget_consumed_pct": consumed}
