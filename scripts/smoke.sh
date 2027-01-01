#!/usr/bin/env bash
set -euo pipefail
API_URL="${API_URL:-http://localhost:8000}"; API_URL="${API_URL%/}"
post() { curl -fsS --max-time 10 -X POST "${API_URL}$1" -H 'Content-Type: application/json' -d "$2"; }
echo "Checking ${API_URL}/health"; curl -fsS --max-time 10 "${API_URL}/health" >/dev/null
RELEASE_ID="$(post /releases '{"service":"demo","version":"v2","stable_version":"v1","steps":[{"weight":5,"min_samples":3,"max_error_rate":0.002,"max_p95_ms":500},{"weight":25,"min_samples":3,"max_error_rate":0.002,"max_p95_ms":500},{"weight":50,"min_samples":3,"max_error_rate":0.002,"max_p95_ms":500},{"weight":100,"min_samples":3,"max_error_rate":0.002,"max_p95_ms":500}]}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')"
echo "Created release ${RELEASE_ID}"
for _ in 1 2 3; do post "/releases/${RELEASE_ID}/samples" '{"version":"v2","requests":1000,"errors":0,"p95_ms":120}' >/dev/null; done
RESULT="$(post "/releases/${RELEASE_ID}/evaluate" '{}')"
ACTION="$(printf '%s' "$RESULT" | python3 -c 'import json,sys; print(json.load(sys.stdin)["decision"]["action"])')"
echo "Decision: ${ACTION}"
[ "$ACTION" = "PROMOTE" ] || { echo "Expected PROMOTE: $RESULT" >&2; exit 1; }
echo "PASS"
