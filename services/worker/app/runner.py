from __future__ import annotations

import argparse
import json
import random
import sys
import urllib.error
import urllib.request
from typing import Any, Protocol

from services.worker.app.simulator import Scenario, simulate_sample

JsonDict = dict[str, Any]


class ReleasePilotClientProtocol(Protocol):
    def create_release(self, service: str, version: str, stable_version: str) -> JsonDict: ...
    def add_sample(self, release_id: str, version: str, requests: int, errors: int,
                   p95_ms: float) -> JsonDict: ...
    def evaluate(self, release_id: str) -> JsonDict: ...
    def get_release(self, release_id: str) -> JsonDict: ...


class ReleasePilotClient:
    """Minimal stdlib-only HTTP client for the ReleasePilot API."""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    def _request(self, method: str, path: str, payload: JsonDict | None = None) -> JsonDict:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(
            f"{self.base_url}{path}", data=data, method=method,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                body = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"{method} {path} failed: HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"{method} {path} failed: {exc.reason}") from exc
        parsed: Any = json.loads(body) if body else {}
        if not isinstance(parsed, dict):
            raise RuntimeError(f"{method} {path} returned non-object JSON")  # noqa: TRY004
        return parsed

    def create_release(self, service: str, version: str, stable_version: str) -> JsonDict:
        return self._request("POST", "/releases",
                             {"service": service, "version": version,
                              "stable_version": stable_version})

    def add_sample(self, release_id: str, version: str, requests: int, errors: int,
                   p95_ms: float) -> JsonDict:
        return self._request("POST", f"/releases/{release_id}/samples",
                             {"version": version, "requests": requests,
                              "errors": errors, "p95_ms": p95_ms})

    def evaluate(self, release_id: str) -> JsonDict:
        return self._request("POST", f"/releases/{release_id}/evaluate", {})

    def get_release(self, release_id: str) -> JsonDict:
        return self._request("GET", f"/releases/{release_id}")


def _min_samples(release: JsonDict) -> int:
    steps = release.get("steps") or []
    current = int(release.get("current_step", 0))
    if 0 <= current < len(steps):
        return int(steps[current].get("min_samples", 3))
    return 3


def run_scenario(client: ReleasePilotClientProtocol, service: str, version: str,
                 stable_version: str, scenario: Scenario, seed: int = 42,
                 max_rounds: int = 12) -> list[JsonDict]:
    rng = random.Random(seed)
    release = client.create_release(service, version, stable_version)
    release_id = str(release["id"])
    decisions: list[JsonDict] = []
    for _ in range(max_rounds):
        for _ in range(_min_samples(release)):
            sample = simulate_sample(version, scenario, rng)
            client.add_sample(release_id, str(sample["version"]), int(sample["requests"]),
                              int(sample["errors"]), float(sample["p95_ms"]))
        result = client.evaluate(release_id)
        decision = dict(result["decision"])
        decisions.append(decision)
        release = dict(result["release"])
        if release.get("status") in {"PROMOTED", "ROLLED_BACK"}:
            break
    return decisions


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a ReleasePilot canary scenario")
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--scenario", choices=["healthy", "degraded", "failing"],
                        default="healthy")
    parser.add_argument("--service", default="demo")
    parser.add_argument("--version", default="v2")
    parser.add_argument("--stable", default="v1")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-rounds", type=int, default=12)
    args = parser.parse_args(argv)
    client = ReleasePilotClient(args.api)
    try:
        decisions = run_scenario(client=client, service=args.service, version=args.version,
                                 stable_version=args.stable, scenario=args.scenario,
                                 seed=args.seed, max_rounds=args.max_rounds)
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    for decision in decisions:
        print(f"{decision['action']}: {decision['reason']} "
              f"(error_rate={decision['error_rate']:.6f}, "
              f"burn_rate={decision['burn_rate']:.3f})")
    final = decisions[-1]["action"] if decisions else "NONE"
    print(f"final decision: {final}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
