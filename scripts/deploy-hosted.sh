#!/usr/bin/env bash
# Deploy the mini system backend to one explicit hosted Supabase project.
#
#   bash scripts/deploy-hosted.sh <project-ref>            deploy
#   bash scripts/deploy-hosted.sh <project-ref> --dry-run  print the steps only
#
# Backend only: database migrations, Edge Function secrets, Edge Functions and the
# MCP access-token hook. It never resets the database, never seeds it and never runs
# `supabase config push` (config.toml holds local frontend URLs). Frontend hosting,
# Auth URLs, the OAuth server and client registration are separate steps.
#
# Secrets: SUPABASE_ACCESS_TOKEN (Management API) and SUPABASE_DB_PASSWORD are read
# from the environment, e.g. from your secret store, or typed at a hidden prompt.
# They are never printed or written to disk. Safe to rerun: each step is idempotent,
# and a rerun rotates the exchange-cleanup secret in both places.
set -euo pipefail
cd "$(dirname "$0")/.."

FUNCTIONS=(mcp import export publish exchange-cleanup)

usage() { echo 'Usage: bash scripts/deploy-hosted.sh <project-ref> [--dry-run]' >&2; exit 2; }
step() { printf '\n== %s\n' "$*"; }
fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

ref="${1:-}"; mode="${2:-}"
[[ "$ref" =~ ^[a-z]{20}$ ]] || usage
case "$mode" in ''|--dry-run) ;; *) usage ;; esac
dry=false; [[ "$mode" == --dry-run ]] && dry=true
project_url="https://${ref}.supabase.co"

run() {
  if $dry; then printf '  [dry-run] %s\n' "$*"; else "$@"; fi
}

step "1/7 Preflight for ${project_url}"
command -v git >/dev/null || fail 'git is required'
command -v supabase >/dev/null || fail 'Supabase CLI is required: https://supabase.com/docs/guides/local-development/cli/getting-started'
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || fail 'Python 3.11 or later is required'
branch="$(git rev-parse --abbrev-ref HEAD)"
git fetch --quiet origin main
if [[ "$branch" != main || -n "$(git status --porcelain)" || "$(git rev-parse HEAD)" != "$(git rev-parse origin/main)" ]]; then
  msg="deploy only from a clean main that matches origin/main (now: ${branch} $(git rev-parse --short HEAD))"
  if $dry; then echo "  WARNING: $msg"; else fail "$msg"; fi
fi
python3 scripts/check-migration-history.py
echo "  Supabase CLI $(supabase --version)"

if ! $dry; then
  read -r -p "Type the project ref to deploy to ${project_url}: " confirm
  [[ "$confirm" == "$ref" ]] || fail 'project ref did not match; nothing changed'
fi

step '2/7 Credentials'
if $dry; then
  echo '  [dry-run] read SUPABASE_ACCESS_TOKEN and SUPABASE_DB_PASSWORD (environment or hidden prompt)'
else
  if [[ -z "${SUPABASE_ACCESS_TOKEN:-}" ]]; then read -r -s -p '  Supabase access token: ' SUPABASE_ACCESS_TOKEN; echo; fi
  if [[ -z "${SUPABASE_DB_PASSWORD:-}" ]]; then read -r -s -p '  Database password: ' SUPABASE_DB_PASSWORD; echo; fi
  [[ -n "$SUPABASE_ACCESS_TOKEN" && -n "$SUPABASE_DB_PASSWORD" ]] || fail 'both credentials are required'
  export SUPABASE_ACCESS_TOKEN SUPABASE_DB_PASSWORD
fi

step '3/7 Database migrations'
run supabase link --project-ref "$ref"
# Lists the pending migrations and asks for confirmation before applying them.
run supabase db push

step '4/7 Exchange-cleanup secret (Edge secret and Vault)'
if $dry; then
  echo '  [dry-run] generate a random secret; set EXCHANGE_CLEANUP_SECRET; upsert Vault project_url and exchange_cleanup_secret'
else
  EXCHANGE_CLEANUP_SECRET="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
  export EXCHANGE_CLEANUP_SECRET
  # Write the secret through a temporary env file so it never appears in the process list.
  envfile="$(mktemp)"; trap 'rm -f "$envfile"' EXIT
  chmod 600 "$envfile"
  printf 'EXCHANGE_CLEANUP_SECRET=%s\n' "$EXCHANGE_CLEANUP_SECRET" > "$envfile"
  supabase secrets set --project-ref "$ref" --env-file "$envfile" >/dev/null
  rm -f "$envfile"
  PROJECT_REF="$ref" PROJECT_URL="$project_url" python3 - <<'PY'
import json, os, re
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ref, url, secret = os.environ["PROJECT_REF"], os.environ["PROJECT_URL"], os.environ["EXCHANGE_CLEANUP_SECRET"]
assert re.fullmatch(r"[a-z]{20}", ref) and re.fullmatch(r"[0-9a-f]{64}", secret)
# Values are validated above, so they are safe to place in string literals.
query = f"""do $$ declare sid uuid; begin
 select id into sid from vault.secrets where name='project_url';
 if sid is null then perform vault.create_secret('{url}','project_url');
 else perform vault.update_secret(sid,'{url}'); end if;
 select id into sid from vault.secrets where name='exchange_cleanup_secret';
 if sid is null then perform vault.create_secret('{secret}','exchange_cleanup_secret');
 else perform vault.update_secret(sid,'{secret}'); end if;
end $$;"""
request = Request(f"https://api.supabase.com/v1/projects/{ref}/database/query", method="POST",
                  data=json.dumps({"query": query}).encode(),
                  headers={"Authorization": f"Bearer {os.environ['SUPABASE_ACCESS_TOKEN']}",
                           "Content-Type": "application/json", "Accept": "application/json"})
try:
    with urlopen(request, timeout=30):
        pass
except HTTPError as error:
    with error:
        raise SystemExit(f"Vault update failed with HTTP {error.code}") from None
print("  Vault: project_url and exchange_cleanup_secret set")
PY
  unset EXCHANGE_CLEANUP_SECRET
fi

step '5/7 Edge Functions'
# Every function authenticates its own callers (config.toml sets verify_jwt = false).
for name in "${FUNCTIONS[@]}"; do
  run supabase functions deploy "$name" --project-ref "$ref" --no-verify-jwt
done

step '6/7 MCP access-token hook'
run python3 scripts/configure_mcp_auth.py plan --project-ref "$ref"
run python3 scripts/configure_mcp_auth.py apply --project-ref "$ref"

step '7/7 Summary'
if $dry; then
  echo '  Dry run only: nothing was changed.'
else
  cat <<EOF
  Deployed the backend to ${project_url}
  - migrations: applied with supabase db push
  - Edge Functions: ${FUNCTIONS[*]}
  - MCP access-token hook: enabled
  Not done here: Auth URLs and the OAuth server (need the Identity host),
  OAuth client registration, and configure_mcp_auth.py verify.
  If sign-in stops issuing tokens: python3 scripts/configure_mcp_auth.py disable --project-ref ${ref}
EOF
fi
