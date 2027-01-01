# ReleasePilot Architecture

This document describes the verified architecture and current boundaries of ReleasePilot. It separates implemented local capabilities from the additional components required for production traffic management.

## 1. System overview

ReleasePilot is a local-first progressive-delivery and canary-analysis platform. Its release controller evaluates canary health signals and returns a `promote`, `hold`, or `rollback` decision as the canary moves through stages of 5%, 25%, 50%, and 100%.

The current implementation uses:

- A FastAPI release controller.
- SQLite for controller state.
- A worker scenario simulator with `healthy`, `degraded`, and `failing` scenarios.
- A standard-library worker runner CLI.
- Demo application versions v1 and v2.
- A Streamlit canary console dashboard whose data is simulated and labelled.
- Docker Compose for local orchestration.
- A Helm chart with `PrometheusRule` alert resources.
- Prometheus and Grafana, including a Grafana dashboard.
- GitHub Actions workflows for CI and release publishing to GHCR.

## 2. Components

### 2.1 FastAPI release controller

The API is the decision-making component. It tracks release state in SQLite and evaluates canary health using:

- Error rate.
- SLO burn rate.
- p95 latency.

The controller produces one of three decision outcomes:

- **Promote:** advance to the next canary stage when the evaluated signals satisfy the configured guardrails.
- **Hold:** keep the current stage when the result does not justify progression.
- **Rollback:** recommend returning from the canary when a configured rollback condition is met.

The canary progression is 5%, 25%, 50%, and 100%. These stages describe the release progression model; they do not, by themselves, route a corresponding percentage of real requests.

The API exposes `/health` and `/metrics`. Its metrics include the release and decision counters `releasepilot_releases_total` and `releasepilot_decisions_total{action}`.

### 2.2 Worker scenario simulator

The worker exercises the controller with repeatable synthetic scenarios:

| Scenario | Purpose |
|---|---|
| `healthy` | Exercise a healthy release path. |
| `degraded` | Exercise a degraded release path. |
| `failing` | Exercise an unhealthy/failing release path. |

The runner CLI is implemented using the Python standard library. The scenarios are simulated inputs, not captured production traffic or a load generator representing real user behaviour.

### 2.3 Demo application

The demo service has v1 and v2 variants. In the local Compose environment, these are represented by stable and canary demo instances. They provide application endpoints and metrics for the demonstration environment.

The presence of separate stable and canary instances does not mean that requests are automatically split between them at 5%, 25%, or 50%. Real weighted routing requires an ingress controller, gateway, or service mesh integration.

### 2.4 Streamlit canary console

The dashboard provides a visual console for the canary workflow. Its displayed data is simulated and labelled as simulated. It should not be treated as a live production observability interface or as proof that real traffic is being routed through the canary.

### 2.5 Prometheus and Grafana

Prometheus is included in the local Compose stack for metrics collection. Grafana and a Grafana dashboard provide a visualization layer. The Helm chart includes `PrometheusRule` alert resources.

Metrics and dashboards support local observability, but they do not establish that the release controller currently ingests real production traffic measurements from Prometheus. That integration is a future production requirement unless explicitly implemented in the deployed revision.

### 2.6 Docker Compose

The local Compose environment includes:

- API.
- Stable demo application.
- Canary demo application.
- Worker under a Compose profile.
- Prometheus.
- Grafana.
- Streamlit dashboard.

The worker is profile-gated so the local stack can be started without it and the worker can be included when scenario simulation is required.

### 2.7 Helm and Kubernetes packaging

The Helm chart packages the Kubernetes-oriented resources and includes `PrometheusRule` alert definitions. Helm linting and template rendering have been verified.

A live Kubernetes cluster deployment has not been verified. The chart's existence and successful rendering should not be described as proof of a working cluster installation.

### 2.8 GitHub Actions

The CI workflow covers Python checks, YAML/JSON validation, Helm checks, and Docker/Trivy checks. A separate release workflow is defined to publish images to GitHub Container Registry (GHCR).

The first push / workflow run is pending, so successful Docker image builds in GitHub Actions have not yet been verified.

## 3. Data flow

The local scenario flow is:

1. A user starts a worker scenario (`healthy`, `degraded`, or `failing`) through the runner CLI.
2. The worker simulator produces synthetic scenario results.
3. The worker interacts with the FastAPI release controller.
4. The controller evaluates the available error-rate, SLO burn-rate, and p95 latency signals against its configured guardrails.
5. The controller records release state in SQLite and returns a promote, hold, or rollback decision.
6. The Streamlit console presents the canary workflow using simulated, labelled dashboard data.

The local observability path is separate:

1. The API and demo services expose metrics.
2. Prometheus is included to collect metrics in the local environment.
3. Grafana visualizes metrics through the supplied dashboard.
4. The Helm chart includes `PrometheusRule` alert resources for the Kubernetes-oriented deployment path.

Do not infer from the observability stack that the controller uses Prometheus as its decision-data source. A production implementation should explicitly define and verify that ingestion path.

## 4. Decision rules

### 4.1 Inputs

The controller's decision model uses three health signals:

| Signal | What it indicates |
|---|---|
| Error rate | The proportion of requests or operations that fail in the measured window. |
| SLO burn rate | How quickly the service is consuming its allowed error budget relative to the SLO. |
| p95 latency | The 95th-percentile response time, used to identify latency regressions. |

### 4.2 Outcomes

| Outcome | Meaning |
|---|---|
| `promote` | Advance the release to the next configured canary stage. |
| `hold` | Keep the release at its current stage pending a safe basis to progress. |
| `rollback` | Recommend reverting from the canary when a configured rollback guardrail is breached. |

The canary stages are 5%, 25%, 50%, and 100%.

### 4.3 Thresholds and precedence

The verified project facts establish the decision signals and outcomes, but do not provide the current numeric threshold values, evaluation windows, or exact precedence when multiple signals disagree. Therefore, this document does not assign numeric limits or claim a specific precedence order.

For an operational deployment, inspect the controller configuration and implementation at the exact commit being deployed and document:

- The error-rate threshold and measurement window.
- The SLO burn-rate threshold and measurement window.
- The p95 latency threshold and measurement window.
- Whether a single breached signal is sufficient for rollback or whether combinations are required.
- How missing, stale, or unavailable measurements are handled.
- Whether a hold can automatically progress after a later healthy evaluation.

Until these details are verified from the implementation, operators should treat the configured thresholds as implementation-defined rather than assume values from this document.

## 5. Scaling limits

The current architecture is designed for local demonstration and validation, not as a complete production control plane.

### SQLite state

SQLite is the current state store. It is simple for local use but is not a suitable shared state backend for independently scaled API replicas that need coordinated concurrent writes and consistent release state.

### Simulated worker and dashboard data

The scenario simulator supplies synthetic conditions. The dashboard's data is simulated and labelled. Neither is evidence of live production behaviour, representative traffic distribution, or production capacity.

### No verified traffic router

Canary stage progression is a controller concept. Without an ingress, gateway, or service mesh integration, the platform does not enforce real weighted traffic distribution.

### No verified live Kubernetes deployment

The Helm chart passes lint and template checks, but a live cluster installation and runtime behaviour have not been verified.

### CI image build status

The CI and release workflows are defined, but the first push / workflow run is pending. Successful image builds and GHCR publication should not be assumed until the workflow completes successfully.

## 6. What is needed for real traffic

A production-oriented implementation would need the following integrations and operational controls.

### 6.1 Ingress or service-mesh traffic weights

Integrate the release controller with a traffic-management layer such as an ingress controller, gateway, or service mesh. The controller's 5%, 25%, 50%, and 100% stages would then need to update and verify actual stable/canary routing weights.

The integration should define:

- Which component owns routing configuration.
- How the controller applies a new weight.
- How successful application of a weight is confirmed.
- What happens if a routing update fails or only partially applies.
- How rollback restores the previous stable/canary weights.

No such real traffic-splitting integration is currently verified.

### 6.2 Prometheus metrics ingestion

Define a trusted metrics ingestion path from Prometheus to the release controller. The controller should query the relevant service and version-specific metrics over explicit evaluation windows, rather than rely on simulated scenario values.

The implementation should specify:

- PromQL queries for error rate, SLO burn rate, and p95 latency.
- Stable-versus-canary label selection.
- Evaluation windows and minimum sample requirements.
- Behaviour for missing, delayed, or stale metrics.
- Query timeouts and failure handling.

The existence of Prometheus, Grafana, and alert rules does not alone prove that this controller ingestion path exists.

### 6.3 PostgreSQL or another shared database

Replace or supplement SQLite with a shared database such as PostgreSQL before scaling the controller across multiple replicas. The production data model should define transaction boundaries, concurrency handling, migrations, backups, and recovery procedures.

### 6.4 Authentication and authorization

Add authentication and role-based authorization before exposing release-management operations beyond a trusted local environment. Define who can create or modify releases, approve promotions, trigger rollback, and inspect operational data. Protect service-to-service calls as well as the dashboard and API.

### 6.5 Operational safeguards

Before production use, also establish:

- Explicit threshold values and evaluation windows.
- Audit records for release decisions and operator actions.
- Timeouts and safe behaviour when dependencies are unavailable.
- Monitoring for the controller, routing integration, and metrics pipeline.
- Tested rollback behaviour, including failure of the rollback operation itself.
- Deployment and recovery procedures for the database and controller.

These are requirements for a production extension, not claims about currently implemented features.

## 7. Verification snapshot

Verified locally:

- 34 pytest tests passing.
- Ruff clean.
- Helm lint successful.
- Helm template rendering verified.
- API live smoke check verified.
- Healthy and failing scenarios verified locally against the API.

Not verified:

- Successful Docker image build in GitHub Actions; first push/workflow run is pending.
- Live Kubernetes cluster deployment.
- Real traffic splitting.
- Real traffic samples.

The distinction matters: local tests and rendered Kubernetes templates validate parts of the project, but do not establish production readiness.
