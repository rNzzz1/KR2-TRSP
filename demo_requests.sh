#!/usr/bin/env bash

set -euo pipefail

BASE_URL="${BASE_URL:-http://127.0.0.1:8000}"
COOKIE_FILE="${COOKIE_FILE:-cookies.txt}"

run() {
  local title="$1"
  shift
  echo
  echo "=== ${title} ==="
  "$@"
  echo
}

rm -f "$COOKIE_FILE"

run "3.1 create_user" \
  curl -sS -X POST "${BASE_URL}/create_user" \
    -H "Content-Type: application/json" \
    -d '{"name":"Alice","email":"alice@example.com","age":30,"is_subscribed":true}'

run "3.2 product by id" \
  curl -sS "${BASE_URL}/product/123"

run "3.2 product search" \
  curl -sS "${BASE_URL}/products/search?keyword=phone&category=Electronics&limit=5"

run "5.1/5.2 login" \
  curl -sS -i -X POST "${BASE_URL}/login" \
    -H "Content-Type: application/json" \
    -c "$COOKIE_FILE" \
    -d '{"username":"user123","password":"password123"}'

run "5.1/5.2 user with cookie" \
  curl -sS -i "${BASE_URL}/user" -b "$COOKIE_FILE"

run "5.3 profile with cookie" \
  curl -sS -i "${BASE_URL}/profile" -b "$COOKIE_FILE" -c "$COOKIE_FILE"

run "5.4 headers" \
  curl -sS -i "${BASE_URL}/headers" \
    -H "User-Agent: Mozilla/5.0" \
    -H "Accept-Language: en-US,en;q=0.9,es;q=0.8"

run "5.5 info" \
  curl -sS -i "${BASE_URL}/info" \
    -H "User-Agent: Mozilla/5.0" \
    -H "Accept-Language: en-US,en;q=0.9,es;q=0.8"

echo
echo "Done. Cookie file: ${COOKIE_FILE}"
