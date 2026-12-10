#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
compose=(docker compose -p kpo-integration -f tests/integration/compose.yml)
trap '"${compose[@]}" down' EXIT
"${compose[@]}" up --abort-on-container-exit --exit-code-from tests
