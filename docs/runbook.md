# ReleasePilot operations runbook

## Run locally
`docker compose up --build -d` then check API http://localhost:8000/health,
demo stable :8001/version, canary :8002/version, Prometheus :9090, Grafana :3000.
Smoke: `bash scripts/smoke.sh` (creates a release, expects PROMOTE).
Stop: `docker compose down` (add `-v` only to delete stored releases).

## Scenarios
- Healthy: `docker compose --profile tools run --rm -e SCENARIO=healthy worker`
  — PROMOTE at 5/25/50/100, ends PROMOTED.
- Failing: `-e SCENARIO=failing` — ~2% errors, ROLLBACK first step, ROLLED_BACK.
- Degraded: `-e SCENARIO=degraded` — ~0.3% errors, p95 400–700ms: HOLD, or
  ROLLBACK if burn rate passes 4.

## Reading decisions
Only canary-version samples from the current step count; `min_samples` counts
sample records; p95 is the worst sample. SLO target 99.9%.
- ROLLBACK: error rate > 2x max_error_rate, or burn rate > 4.
- HOLD: too few samples, error rate > max_error_rate, or p95 > max_p95_ms.
- PROMOTE: otherwise; next step, or PROMOTED after the last.
Defaults: <=0.2% promotes, 0.2–0.4% holds, >0.4% rolls back.
Manual rollback: `POST /releases/{id}/rollback`. PROMOTED/ROLLED_BACK are
terminal (HTTP 409). Decision counters reset on API restart.

## Helm on kind
Build images (api/worker context repo root, demo context services/demo),
`kind load docker-image ...`, `kubectl create namespace releasepilot`,
`helm install releasepilot charts/releasepilot -n releasepilot` (override image
repositories to local names or retag; pullPolicy IfNotPresent).
PrometheusRule needs Prometheus Operator CRDs. Plain Kubernetes does not
split traffic by percentage — ingress/Gateway API/mesh applies the weight.
API DB is emptyDir in the chart; use a PVC to survive pod replacement.

## Troubleshooting
| Symptom | Cause / fix |
|---|---|
| 409 | Release terminal; create a new one |
| HOLD stuck | Too few canary samples this step, or worst p95 over limit |
| Healthy samples HOLD | Samples sent for stable version or earlier step |
| Worker cannot reach API | API_URL wrong (compose: http://api:8000; host: http://localhost:8000) |
| Grafana empty | Prometheus targets down or no /work traffic yet |
| ImagePullBackOff on kind | Images not loaded / pullPolicy Always |

## Limitations
Decides and records weight; does not move traffic itself. Samples are
simulated, not scraped from real traffic. Threshold analysis only, no
statistical stable-vs-canary comparison. SQLite single-process API, no auth —
do not expose publicly. Rollback changes ReleasePilot state only, not the
deployment itself.
