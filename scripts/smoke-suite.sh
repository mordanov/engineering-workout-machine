#!/bin/sh
set -eu

base_url=${BASE_URL:-http://localhost:8080}
max_attempts=40
response_body=".smoke-suite-response.$$"

cleanup() {
  rm -f "$response_body"
}
trap cleanup 0
trap 'exit 2' 1 2 15

fetch_once() {
  url=$1
  timeout_seconds=$2
  http_status=

  if ! status=$(curl --fail --silent --show-error \
    --max-time "$timeout_seconds" \
    --output "$response_body" \
    --write-out '%{http_code}' \
    "$url" 2>/dev/null); then
    http_status=000
    return 1
  fi
  http_status=$status
}

fetch_gateway_ready() {
  attempt=1
  last_status=000

  while [ "$attempt" -le "$max_attempts" ]; do
    if ! fetch_once "$base_url/" 2; then
      :
    fi
    last_status=$http_status
    if [ "$last_status" = "200" ]; then
      return 0
    fi

    case "$last_status" in
      000|502|503|504) ;;
      *)
        printf 'smoke-suite: gateway status mismatch at %s: expected 200, got %s\n' \
          "$base_url/" "$last_status" >&2
        return 1
        ;;
    esac

    attempt=$((attempt + 1))
    if [ "$attempt" -le "$max_attempts" ]; then
      sleep 1
    fi
  done

  printf 'smoke-suite: gateway not ready at %s after %s attempts; last status: %s\n' \
    "$base_url/" "$max_attempts" "$last_status" >&2
  return 1
}

if ! fetch_gateway_ready; then
  exit 1
fi

for route in indexes ai-architecture cache harness-signals architecture-signals; do
  health_url="$base_url/$route/api/health"
  expected_health="{\"status\":\"ok\",\"lab\":\"$route\"}"

  if ! fetch_once "$health_url" 5; then
    printf 'smoke-suite: health transfer failed at %s\n' "$health_url" >&2
    exit 1
  fi
  if [ "$http_status" != "200" ]; then
    printf 'smoke-suite: health status mismatch at %s: expected 200, got %s\n' \
      "$health_url" "$http_status" >&2
    exit 1
  fi

  if ! health_body=$(cat "$response_body"); then
    printf 'smoke-suite: unable to read health response for %s\n' "$health_url" >&2
    exit 1
  fi

  if [ "$health_body" != "$expected_health" ]; then
    printf 'smoke-suite: health mismatch at %s\nexpected: %s\ngot: %s\n' \
      "$health_url" "$expected_health" "$health_body" >&2
    exit 1
  fi

  ui_url="$base_url/$route/"
  if ! fetch_once "$ui_url" 5; then
    printf 'smoke-suite: UI transfer failed at %s\n' "$ui_url" >&2
    exit 1
  fi
  if [ "$http_status" != "200" ]; then
    printf 'smoke-suite: UI status mismatch at %s: expected 200, got %s\n' \
      "$ui_url" "$http_status" >&2
    exit 1
  fi

  if ! ui_body=$(cat "$response_body"); then
    printf 'smoke-suite: unable to read UI response for %s\n' "$ui_url" >&2
    exit 1
  fi

  case "$ui_body" in
    *'<div id="root">'*) ;;
    *)
      printf 'smoke-suite: UI mismatch at %s: <div id="root"> not found\n' "$ui_url" >&2
      exit 1
      ;;
  esac
done
