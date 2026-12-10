#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://127.0.0.1:8000}"
SEED_PASSWORD="${SEED_DEFAULT_PASSWORD:-P46TestPass123!}"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

echo "1. Checking GET /health..."
HEALTH_CODE="$(curl -s -o "$TMP_DIR/health.json" -w '%{http_code}' "$BASE_URL/health")"
test "$HEALTH_CODE" = "200"
grep -q '"database":"ok"' "$TMP_DIR/health.json"
echo "   OK (/health -> 200)"

echo "2. Checking GET /login..."
LOGIN_CODE="$(curl -s -c "$TMP_DIR/cookies.txt" -o "$TMP_DIR/login.html" -w '%{http_code}' "$BASE_URL/login")"
test "$LOGIN_CODE" = "200"
echo "   OK (/login -> 200)"

echo "3. Checking unauthenticated protected routes return 401..."
for route in /dashboard /me /participant/orders /organizator/campaigns /furnizor/fulfillment /admin/users; do
  CODE="$(curl -s -o /dev/null -w '%{http_code}' "$BASE_URL$route")"
  if [ "$CODE" != "401" ]; then
    echo "FAIL: expected 401 on $route, got $CODE" >&2
    exit 1
  fi
done
echo "   OK (all protected routes -> 401)"

echo "4. Verifying seeded test accounts login and RBAC..."
verify_account() {
  local email="$1"
  local allowed_route="$2"
  local cookie_jar="$TMP_DIR/cookies_${email}.txt"
  local login_html="$TMP_DIR/login_${email}.html"

  curl -s -c "$cookie_jar" "$BASE_URL/login" -o "$login_html"
  local csrf
  csrf="$(sed -n 's/.*name="csrf_token" value="\([^"]*\)".*/\1/p' "$login_html" | head -n1)"
  if [ -z "$csrf" ]; then
    echo "FAIL: missing CSRF token on /login" >&2
    exit 1
  fi

  local post_code
  post_code="$(curl -s -b "$cookie_jar" -c "$cookie_jar" -o /dev/null -w '%{http_code}' \
    -X POST "$BASE_URL/login" \
    --data-urlencode "email=$email" \
    --data-urlencode "password=$SEED_PASSWORD" \
    --data-urlencode "csrf_token=$csrf")"
  test "$post_code" = "303"

  local dash_code
  dash_code="$(curl -s -b "$cookie_jar" -o /dev/null -w '%{http_code}' "$BASE_URL/dashboard")"
  test "$dash_code" = "200"

  local role_code
  role_code="$(curl -s -b "$cookie_jar" -o /dev/null -w '%{http_code}' "$BASE_URL$allowed_route")"
  test "$role_code" = "200"
  echo "   OK ($email -> /dashboard 200, $allowed_route 200)"
}

verify_account "participant@p46.local" "/participant/orders"
verify_account "organizator@p46.local" "/organizator/campaigns"
verify_account "furnizor@p46.local" "/furnizor/fulfillment"
verify_account "admin@p46.local" "/admin/users"

echo "All smoke checks passed!"
