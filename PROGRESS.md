# ReleasePilot progress

Built 1 Jan 2027 by prompting free AIs in rotation, directed and verified locally.
- Step 1 Core API (Claude): release controller, canary analysis (promote/hold/rollback, SLO burn rate), SQLite store. 20 pytest local, ruff clean.
- Step 2 Worker+demo+compose (Gemini): scenario simulator, runner CLI, demo app v1/v2, Docker Compose, Prometheus. 28 pytest local total, ruff clean.
- Step 3 Helm/k8s+observability (ChatGPT): chart (api/demo stable+canary/worker job/PrometheusRule), Grafana dashboard+provisioning, validate.sh, Makefile. helm lint+template verified locally (8 resources), validate.sh passed. Honest: plain k8s does not split traffic by weight; ingress/mesh does.
- Step 4 CI/release/runbook (Claude; free limit hit after reply, returns 1:40 AM): ci.yml (python/yaml-json/helm/docker+Trivy/summary), release.yml GHCR+chart, dependabot, smoke.sh, runbook. Action versions pinned to known majors locally.
- Step 5 Dashboard (Gemini): Streamlit canary console (weight progression, error vs threshold, decision timeline filter, error budget), simulated labelled. 34 pytest local total, ruff clean.
- Step 6 Docs (ChatGPT): README + architecture, corrected locally (profile tools, dashboard path, runner module, real thresholds, structure tree). Dashboard verified via Streamlit AppTest (PROMOTED 4/4, no exception); browser cannot open localhost so no screenshot.
