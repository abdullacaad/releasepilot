# ReleasePilot

ReleasePilot is a local-first progressive-delivery and canary-analysis platform that evaluates simulated releases and recommends whether to promote, hold, or roll back a canary.

[![CI](https://github.com/abdullacaad/releasepilot/actions/workflows/ci.yml/badge.svg)](https://github.com/abdullacaad/releasepilot/actions/workflows/ci.yml)

## Architecture

```mermaid
flowchart LR
    Worker["Scenario simulator<br/>healthy / degraded / failing"]
    API["FastAPI release controller<br/>SQLite state"]
    Dashboard["Streamlit canary console<br/>simulated data labelled"]
    Stable["Demo application<br/>v1 / stable"]
    Canary["Demo application<br/>v2 / canary"]
    Prom["Prometheus"]
    Grafana["Grafana"]
    Helm["Helm chart<br/>PrometheusRule alerts"]

    Worker -->|"scenario results / runner CLI"| API
    Dashboard -->|"release status and decisions"| API
    API -->|"release decisions"| Dashboard
    Stable --> Prom
    Canary --> Prom
    API --> Prom
    Prom --> Grafana
    Helm -. "deploys chart resources" .-> API
    Helm -.-> Worker
    Helm -.-> Stable
    Helm -.-> Canary
    Helm -.-> Prom
    Helm -.-> Grafana
```

The local Docker Compose environment includes the API, stable and canary demo instances, an optional worker profile, Prometheus, Grafana, and the Streamlit dashboard. The Helm chart packages the Kubernetes-oriented deployment configuration and includes `PrometheusRule` alerts.

## Features

- FastAPI release controller with SQLite-backed state.
- Progressive canary stages of 5%, 25%, 50%, and 100%.
- Promote, hold, and rollback decisions based on error rate, SLO burn rate, and p95 latency.
- Worker scenario simulator with healthy, degraded, and failing scenarios.
- Standard-library worker runner CLI.
- Demo application versions v1 and v2.
- Streamlit canary console; its displayed data is simulated and labelled as such.
- Docker Compose environment for local operation.
- Helm chart and `PrometheusRule` alert resources.
- Prometheus and Grafana integration, including a Grafana dashboard.
- GitHub Actions CI for Python, YAML/JSON, Helm, and Docker/Trivy checks.
- GitHub Actions release workflow for publishing to GHCR.

## Quickstart

### Requirements

- Docker Engine and the Docker Compose plugin.
- Git.

Clone the repository and start the local stack:

```bash
git clone https://github.com/abdullacaad/releasepilot.git
cd releasepilot
docker compose up --build
```

The dashboard and API are available at:

| Service | Local address |
|---|---|
| Streamlit canary console | http://localhost:8501 |
| FastAPI release controller | http://localhost:8000 |
| FastAPI health endpoint | http://localhost:8000/health |
| FastAPI metrics endpoint | http://localhost:8000/metrics |

The worker is configured as a Compose profile. Start it when you want the worker service included:

```bash
docker compose --profile tools up --build
```

Use the worker runner CLI to execute a scenario:

```bash
SCENARIO=healthy docker compose --profile tools run --rm -e SCENARIO=healthy worker
SCENARIO=failing docker compose --profile tools run --rm -e SCENARIO=failing worker
```

The simulator also supports the `degraded` scenario:

```bash
SCENARIO=degraded docker compose --profile tools run --rm -e SCENARIO=degraded worker
```

The worker scenarios are simulations. They are useful for exercising the release controller and its decision path, not for representing production traffic.

### Smoke check

After the stack is running, check the API health endpoint:

```bash
curl --fail http://localhost:8000/health
```

The local API smoke test and healthy/failing scenario flows have been verified against the API. The Compose commands above describe the intended local workflow; they do not imply that the GitHub Actions image build has already completed successfully.

## Local development without Docker

Use Python 3 and a virtual environment:

```bash
git clone https://github.com/abdullacaad/releasepilot.git
cd releasepilot

python -m venv .venv
```

Activate the environment:

```bash
# Linux / macOS
source .venv/bin/activate

# Windows PowerShell
.venv\Scripts\Activate.ps1
```

Install development dependencies:

```bash
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
```

Run the test suite:

```bash
pytest
```

Start the API:

```bash
uvicorn services.api.app.main:app --host 0.0.0.0 --port 8000
```

Start the Streamlit dashboard in a second terminal with the same virtual environment activated:

```bash
streamlit run dashboard/app.py --server.port 8501
```

Run the worker scenario runner from the repository's worker package using its CLI entry point:

```bash
python -m services.worker.app.runner --scenario healthy
python -m services.worker.app.runner --scenario degraded
python -m services.worker.app.runner --scenario failing
```

If the repository's checked-out module layout or CLI entry point differs, use the worker runner command exposed by that checkout. The worker runner is implemented with the Python standard library; the development requirements file supplies the broader project tooling and service dependencies.

## How release decisions work

The controller evaluates canary health using error rate, SLO burn rate, and p95 latency. It then returns one of three decision types: promote, hold, or rollback. The canary progresses through the configured stages 5%, 25%, 50%, and 100%.

| Signal / condition | Threshold interpretation | Decision effect |
|---|---|---|
| Error rate | Compared with the controller's configured error-rate threshold | An unhealthy result can prevent promotion or trigger rollback. |
| SLO burn rate | Compared with the controller's configured burn-rate threshold | Excessive burn indicates the release is consuming the error budget too quickly and weighs against promotion. |
| p95 latency | Compared with the controller's configured p95 latency threshold | A latency regression weighs against promotion. |
| All evaluated signals remain within their configured limits | No configured guardrail is breached | The controller can promote to the next canary stage. |
| Signals are inconclusive or do not justify progression | The controller does not have a safe basis to advance | The controller can hold the current stage. |
| A configured rollback condition is met | One or more evaluated guardrails indicate an unacceptable release | The controller can recommend rollback. |

**Default thresholds (per step): max_error_rate 0.002 (0.2%), max_p95_ms 500, min_samples 3 sample records, SLO target 99.9%. ROLLBACK if error rate > 0.4% or burn rate > 4; HOLD if error rate > 0.2%, worst p95 > 500 ms, or too few samples; otherwise PROMOTE.

The worker's healthy, degraded, and failing scenarios provide repeatable simulated inputs for exercising these paths. They are not samples of real user traffic.

## Helm and kind

The Helm chart is the Kubernetes packaging path for ReleasePilot. It includes the application resources and `PrometheusRule` alert definitions. The chart has been checked with `helm lint` and `helm template`.

A typical local kind workflow is:

1. Create or start a local kind cluster.
2. Build the required application images locally.
3. Load those images into the kind cluster.
4. Install the chart using the values appropriate for the local cluster.
5. Check the resulting Kubernetes resources and Prometheus alert resources.

Example command shape (adjust the chart path and values filename to the repository checkout):

```bash
kind create cluster --name releasepilot
helm lint ./charts/releasepilot
helm template releasepilot ./charts/releasepilot
helm upgrade --install releasepilot ./charts/releasepilot \
  --namespace releasepilot \
  --create-namespace \
  -f ./charts/releasepilot/values.yaml
```

The chart directory and values file should be confirmed against the checked-out repository before running the install command. A live Kubernetes deployment has not been verified as part of the current project verification.

## Project structure

```
services/api/       FastAPI release controller (analysis, SQLite store)
services/worker/    Scenario simulator + stdlib runner CLI
services/demo/      Demo app (stable v1 / canary v2)
dashboard/          Streamlit canary console (simulated, labelled)
charts/releasepilot/ Helm chart + PrometheusRule
observability/      Prometheus config, Grafana dashboard + provisioning
docs/               Runbook and architecture
tests/              pytest suite
.github/workflows/  CI and GHCR release
```

## Verification status

The following status reflects the checks reported for the current project revision. It distinguishes local verification from work that remains unverified.

- [x] 34 pytest tests passing locally.
- [x] Ruff checks clean locally.
- [x] Helm lint completed successfully.
- [x] Helm template rendering verified.
- [x] API live smoke check verified locally.
- [x] Healthy and failing simulator scenarios verified locally against the API.
- [x] GitHub Actions CI workflow defined for Python, YAML/JSON, Helm, and Docker/Trivy checks.
- [x] GitHub Actions release workflow defined for GHCR publishing.
- [ ] Docker images successfully built by GitHub Actions — first push / workflow run is still pending.
- [ ] Deployment to a live Kubernetes cluster verified.
- [ ] Real traffic splitting configured and verified.
- [ ] Decisions evaluated using real production traffic samples.

## Limitations

- **Simulation, not production traffic:** the worker scenarios are synthetic. Dashboard data is simulated and labelled. No real traffic samples have been verified.
- **No traffic splitting layer:** canary stages represent release progression and controller decisions. Actual request routing or weighted traffic distribution requires an ingress controller or service mesh and its corresponding configuration.
- **Kubernetes runtime not verified:** Helm linting and template rendering have been checked, but a live Kubernetes cluster deployment has not.
- **CI image build pending:** the Docker image build in GitHub Actions has not yet been verified; the first push/workflow run is pending.
- **Local state store:** the controller uses SQLite. This is appropriate for the local demonstration but is not a substitute for a shared production database in a multi-replica deployment.
- **Authentication:** production-grade authentication and authorization have not been established by the verified project facts.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for the license text.
