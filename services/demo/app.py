from __future__ import annotations

import os
from collections import Counter

from fastapi import FastAPI, Response
from fastapi.responses import JSONResponse, PlainTextResponse

app = FastAPI(title="ReleasePilot Demo")
_counts: Counter[tuple[str, str]] = Counter()
_work_counter = 0


def _version() -> str:
    return os.getenv("DEMO_VERSION", "v1")


def _error_rate() -> float:
    try:
        rate = float(os.getenv("DEMO_ERROR_RATE", "0"))
    except ValueError:
        return 0.0
    return min(max(rate, 0.0), 1.0)


def reset_state() -> None:
    """Reset counters (used by tests)."""
    global _work_counter
    _counts.clear()
    _work_counter = 0


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/version")
def version() -> dict[str, str]:
    return {"version": _version()}


@app.get("/work")
def work() -> Response:
    global _work_counter
    _work_counter += 1
    rate = _error_rate()
    should_fail = ((_work_counter * rate) % 1.0 < rate) if rate else False
    status = 500 if should_fail else 200
    _counts[(_version(), str(status))] += 1
    return JSONResponse({"version": _version(),
                         "status": "error" if status == 500 else "ok"}, status_code=status)


@app.get("/metrics", response_class=PlainTextResponse)
def metrics() -> str:
    lines = ["# TYPE demo_requests_total counter"]
    for (version_value, status), count in sorted(_counts.items()):
        lines.append(f'demo_requests_total{{version="{version_value}",'
                     f'status="{status}"}} {count}')
    return "\n".join(lines) + "\n"
