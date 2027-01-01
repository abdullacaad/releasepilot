from datetime import UTC, datetime

import pytest

from services.api.app.analysis import (
    advance,
    error_rate,
    evaluate_step,
    next_weight,
    slo_burn_rate,
)
from services.api.app.models import (
    Action,
    CanaryStep,
    MetricSample,
    Release,
    ReleaseStatus,
)


def make_release(max_error_rate: float = 0.002) -> Release:
    steps = [CanaryStep(w, 2, max_error_rate, 300) for w in (10, 100)]
    return Release(
        "r1", "api", "v2", "v1", ReleaseStatus.CANARY, 0, steps, datetime.now(UTC)
    )


def samples(errors: int = 0, p95: float = 100, count: int = 2) -> list[MetricSample]:
    return [
        MetricSample("r1", "v2", 1000, errors, p95, datetime.now(UTC)) for _ in range(count)
    ]


def test_error_rate_handles_zero_requests() -> None:
    sample = MetricSample("r1", "v2", 0, 0, 0, datetime.now(UTC))
    assert error_rate(sample) == 0


def test_burn_rate() -> None:
    assert slo_burn_rate(0.004) == pytest.approx(4)
    with pytest.raises(ValueError):
        slo_burn_rate(0.1, slo_target=1)


@pytest.mark.parametrize(
    ("errors", "p95", "count", "expected"),
    [
        (0, 100, 2, Action.PROMOTE),
        (2, 300, 2, Action.PROMOTE),  # exactly at both limits
        (0, 100, 1, Action.HOLD),
        (3, 100, 2, Action.HOLD),
        (0, 301, 2, Action.HOLD),
        (4, 100, 2, Action.HOLD),  # exactly 2x limit and burn rate 4
        (5, 100, 2, Action.ROLLBACK),
        (5, 100, 1, Action.ROLLBACK),  # rollback does not wait for min_samples
    ],
)
def test_thresholds(errors: int, p95: float, count: int, expected: Action) -> None:
    assert evaluate_step(make_release(), samples(errors, p95, count)).action is expected


def test_burn_rate_alone_triggers_rollback() -> None:
    decision = evaluate_step(make_release(max_error_rate=0.05), samples(errors=10))
    assert decision.action is Action.ROLLBACK
    assert "burn" in decision.reason


def test_stable_version_samples_are_ignored() -> None:
    stable = MetricSample("r1", "v1", 1000, 900, 900, datetime.now(UTC))
    assert evaluate_step(make_release(), [*samples(), stable]).action is Action.PROMOTE


def test_advance_to_promoted() -> None:
    release = make_release()
    assert next_weight(release) == 100
    advance(release, evaluate_step(release, samples()))
    assert (release.status, release.current_step) == (ReleaseStatus.PROMOTING, 1)
    advance(release, evaluate_step(release, samples()))
    assert (release.status, release.current_step) == (ReleaseStatus.PROMOTED, 1)
    with pytest.raises(ValueError):
        advance(release, evaluate_step(release, samples()))


def test_hold_and_rollback_keep_step() -> None:
    release = make_release()
    advance(release, evaluate_step(release, []))
    assert (release.status, release.current_step) == (ReleaseStatus.HELD, 0)
    advance(release, evaluate_step(release, samples(errors=50)))
    assert release.status is ReleaseStatus.ROLLED_BACK
    assert next_weight(release) == 0
