"""Canary analysis: no I/O. Only `advance` mutates its argument."""

from .models import Action, Decision, MetricSample, Release, ReleaseStatus

MAX_BURN_RATE = 4.0
TERMINAL = frozenset({ReleaseStatus.PROMOTED, ReleaseStatus.ROLLED_BACK})


def error_rate(sample: MetricSample) -> float:
    return sample.errors / sample.requests if sample.requests else 0.0


def slo_burn_rate(rate: float, slo_target: float = 0.999) -> float:
    """How many times faster than allowed the error budget is being spent."""
    if not 0 < slo_target < 1:
        raise ValueError("slo_target must be between 0 and 1")
    return round(rate / (1 - slo_target), 9)


def evaluate_step(release: Release, samples: list[MetricSample]) -> Decision:
    """Judge the current step. Only samples of the canary version are counted."""
    step = release.steps[release.current_step]
    canary = [s for s in samples if s.version == release.version]
    requests = sum(s.requests for s in canary)
    rate = sum(s.errors for s in canary) / requests if requests else 0.0
    burn = slo_burn_rate(rate)
    p95 = max((s.p95_ms for s in canary), default=0.0)

    def decide(action: Action, reason: str) -> Decision:
        return Decision(action, reason, rate, burn)

    if rate > step.max_error_rate * 2:
        return decide(Action.ROLLBACK, "error rate above twice the step limit")
    if burn > MAX_BURN_RATE:
        return decide(Action.ROLLBACK, f"SLO burn rate above {MAX_BURN_RATE:g}")
    if len(canary) < step.min_samples:
        return decide(Action.HOLD, f"need {step.min_samples} samples, have {len(canary)}")
    if not requests:
        return decide(Action.HOLD, "no canary traffic observed")
    if rate > step.max_error_rate:
        return decide(Action.HOLD, "error rate above step limit")
    if p95 > step.max_p95_ms:
        return decide(Action.HOLD, "p95 latency above step limit")
    return decide(Action.PROMOTE, "all checks passed")


def next_weight(release: Release) -> int:
    """Canary traffic percentage that a PROMOTE would lead to."""
    if release.status is ReleaseStatus.ROLLED_BACK:
        return 0
    following = release.current_step + 1
    if release.status is ReleaseStatus.PROMOTED or following >= len(release.steps):
        return 100
    return release.steps[following].weight


def advance(release: Release, decision: Decision) -> Release:
    """Apply a decision to the release in place and return it."""
    if release.status in TERMINAL:
        raise ValueError(f"release is already {release.status}")
    if decision.action is Action.ROLLBACK:
        release.status = ReleaseStatus.ROLLED_BACK
    elif decision.action is Action.HOLD:
        release.status = ReleaseStatus.HELD
    elif release.current_step >= len(release.steps) - 1:
        release.status = ReleaseStatus.PROMOTED
    else:
        release.current_step += 1
        release.status = ReleaseStatus.PROMOTING
    return release
