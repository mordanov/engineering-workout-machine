#!/bin/sh
set -eu

cd "$(dirname "$0")/.."
containers=$(docker compose ps -aq)
if [ -n "$containers" ]; then
  echo 'Run docker compose down before testing gateway isolation.' >&2
  exit 1
fi
cleanup() {
  docker compose down
}
trap cleanup 0
trap 'exit 2' 1 2 15

if ! docker compose up -d --wait gateway; then
  docker compose logs --tail=10 gateway >&2
  exit 1
fi
docker compose exec -T gateway nginx -t
if [ "$(docker compose ps --services --status running)" != gateway ]; then
  echo 'Expected only the gateway to be running.' >&2
  exit 1
fi

base_url=http://localhost:8080

fetch_ok() {
  response=$(curl -sS --max-time 10 -w '\n%{http_code}' "$base_url$1")
  status=$(printf '%s\n' "$response" | tail -n 1)
  printf '%s: %s\n' "$1" "$status"
  test "$status" = 200
}

assert_unavailable() {
  for path in "/$1/" "/$1/api/health"; do
    response=$(curl -sS --max-time 10 -w '%{http_code} %{content_type}' "$base_url$path")
    if [ "$response" != "$1 lab unavailable
503 text/plain" ]; then
      printf 'Expected a lab-unavailable 503 at %s, got: %s\n' "$path" "$response" >&2
      exit 1
    fi
    printf '%s: 503 %s lab unavailable\n' "$path" "$1"
  done
}

fetch_ok /
launcher=$response
for lab in indexes ai-architecture cache harness-signals architecture-signals; do
  if ! printf '%s\n' "$launcher" | grep -Fq "href=\"/$lab/\""; then
    printf 'Launcher missing link to /%s/\n' "$lab" >&2
    exit 1
  fi
  assert_unavailable "$lab"
done

docker compose up -d --wait indexes
fetch_ok /indexes/api/health
printf '%s\n' "$response" | grep -Fq '{"status":"ok","lab":"indexes"}'
fetch_ok /indexes/
printf '%s\n' "$response" | grep -Fq '<div id="root">'
assert_unavailable cache

docker compose up -d --wait
BASE_URL="$base_url" ./scripts/smoke-suite.sh
echo 'Full stack smoke passed.'
