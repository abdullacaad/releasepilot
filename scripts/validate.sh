#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
echo "[1/4] pytest"; python -m pytest -q
echo "[2/4] ruff"; command -v ruff >/dev/null && ruff check . --exclude .venv || echo "SKIP ruff"
echo "[3/4] helm"
if command -v helm >/dev/null; then helm lint charts/releasepilot; helm template releasepilot charts/releasepilot --namespace releasepilot >/tmp/releasepilot-rendered.yaml; else echo "SKIP helm"; fi
echo "[4/4] yaml/json parse"
python - <<'PY'
import json, pathlib, yaml
for f in ["docker-compose.yml","observability/prometheus.yml",
 "observability/grafana/provisioning/datasources/prometheus.yml",
 "observability/grafana/provisioning/dashboards/dashboards.yml",
 "charts/releasepilot/Chart.yaml","charts/releasepilot/values.yaml",
 "k8s/namespace.yaml","k8s/kustomization.yaml"]:
    list(yaml.safe_load_all(open(f))); print("PASS YAML",f)
json.load(open("observability/grafana/dashboards/releasepilot.json")); print("PASS JSON grafana")
PY
echo "validation successful"
