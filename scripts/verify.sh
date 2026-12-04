#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")/.."
mkdir -p evidence
exec > >(tee evidence/verify.log) 2>&1
printf 'Verification started: '; date -Iseconds
docker info --format '{{.ServerVersion}}'
docker compose version
DC=(docker compose -f compose.yaml -f compose.observability.yaml)
"${DC[@]}" config --quiet
TEST=(docker compose -p micr-tests -f compose.yaml -f compose.test.yaml)
cleanup_test() { "${TEST[@]}" down -v; }
trap cleanup_test EXIT
"${TEST[@]}" run --build --rm tests | tee evidence/tests.log
cleanup_test
trap - EXIT
"${DC[@]}" up -d --build --wait --wait-timeout 240
python3 scripts/smoke.py --observability
python3 scripts/check_delivery.py
"${DC[@]}" ps > evidence/containers.txt
"${DC[@]}" logs --no-color --tail=500 > evidence/compose.log
printf '\nChecks passed. Grafana: http://localhost:3000/d/nft-store\n'
printf 'Evidence is in evidence/. Stop the demo with: docker compose -f compose.yaml -f compose.observability.yaml down\n'
