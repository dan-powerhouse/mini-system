#!/usr/bin/env bash
# One-time (and safe to rerun) GitHub setup for production deploys. Run it on your computer with
# the GitHub CLI signed in as a repository admin (`gh auth login`):
#
#   bash scripts/setup-github.sh
#
# 1. Environment "production": you as required reviewer, deployments from main only.
# 2. Environment secrets SUPABASE_ACCESS_TOKEN, SUPABASE_DB_PASSWORD, CLOUDFLARE_API_TOKEN:
#    typed at a hidden prompt, checked against the Supabase and Cloudflare APIs where possible,
#    and sent to GitHub on stdin. Never printed, written to disk or put on a command line.
# 3. Branch protection on main: pull requests and the CI checks below must pass.
set -euo pipefail
cd "$(dirname "$0")/.."

REQUIRED_CHECKS='["database","postgres-regression","mcp-typecheck","identity","gitleaks"]'
SETTINGS=deploy/production.env

step() { printf '\n== %s\n' "$*"; }
fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

command -v gh >/dev/null || fail 'install the GitHub CLI: https://cli.github.com'
gh auth status >/dev/null 2>&1 || fail 'sign in first: gh auth login'
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || fail 'Python 3.11 or later is required'
repo="$(gh repo view --json nameWithOwner -q .nameWithOwner)" || fail 'run this inside the mini-system checkout'
ref="$(grep -E '^SUPABASE_PROJECT_REF=' "$SETTINGS" | cut -d= -f2-)"
[[ "$ref" =~ ^[a-z0-9]{20}$ ]] || fail "$SETTINGS has no SUPABASE_PROJECT_REF"
read -r -p "Configure production deploys for ${repo} (Supabase ${ref})? [y/N] " answer
[[ "$answer" =~ ^[Yy]$ ]] || fail 'nothing changed'

step '1/3 Environment "production"'
user_id="$(gh api user -q .id)"
gh api -X PUT "repos/${repo}/environments/production" --input - >/dev/null <<EOF
{"wait_timer": 0, "reviewers": [{"type": "User", "id": ${user_id}}],
 "deployment_branch_policy": {"protected_branches": false, "custom_branch_policies": true}}
EOF
if ! gh api "repos/${repo}/environments/production/deployment-branch-policies" -q '.branch_policies[].name' | grep -qx main; then
  gh api -X POST "repos/${repo}/environments/production/deployment-branch-policies" -f name=main -f type=branch >/dev/null
fi
echo "  Reviewer: $(gh api user -q .login); deployments from main only."

step '2/3 Environment secrets'
existing="$(gh secret list --env production --repo "$repo" --json name -q '.[].name' 2>/dev/null || true)"

check_supabase_token() {
  python3 - <<'PY'
import os, sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen
ref, token = os.environ["CHECK_REF"], os.environ["CHECK_VALUE"]
try:
    with urlopen(Request(f"https://api.supabase.com/v1/projects/{ref}", headers={"Authorization": f"Bearer {token}"}), timeout=30):
        pass
except HTTPError as error:
    sys.exit(f"  The Supabase API rejected this token for project {ref} (HTTP {error.code}).")
except OSError:
    sys.exit("  Could not reach the Supabase API to check the token.")
print(f"  Token can manage project {ref}.")
PY
}

check_cloudflare_token() {
  local out
  out="$(CLOUDFLARE_API_TOKEN="$CHECK_VALUE" CLOUDFLARE_ACCOUNT_ID="" python3 scripts/cloudflare_resolve.py)" || return 1
  echo "  Token reaches the account; the Identity will be at ${out##*IDENTITY_ORIGIN=}."
}

set_secret() {
  local name="$1" prompt="$2" check="${3:-}" value
  if grep -qx "$name" <<< "$existing"; then
    read -r -p "  ${name} is already set. Replace it? [y/N] " answer
    [[ "$answer" =~ ^[Yy]$ ]] || { echo "  Kept ${name}."; return; }
  fi
  while true; do
    read -r -s -p "  ${prompt}: " value; echo
    [[ -n "$value" ]] || { echo '  Empty value; try again.'; continue; }
    if [[ -z "$check" ]] || CHECK_REF="$ref" CHECK_VALUE="$value" "$check"; then break; fi
    echo '  Try again, or press Ctrl+C to stop.'
  done
  printf '%s' "$value" | gh secret set "$name" --env production --repo "$repo"
  unset value
  echo "  Saved ${name}."
}

set_secret SUPABASE_ACCESS_TOKEN 'Supabase access token (Account > Access Tokens)' check_supabase_token
set_secret SUPABASE_DB_PASSWORD 'Supabase database password (checked on the first deploy)'
set_secret CLOUDFLARE_API_TOKEN 'Cloudflare API token ("Edit Cloudflare Workers")' check_cloudflare_token

step '3/3 Branch protection on main'
gh api -X PUT "repos/${repo}/branches/main/protection" --input - >/dev/null <<EOF
{"required_status_checks": {"strict": true, "contexts": ${REQUIRED_CHECKS}},
 "enforce_admins": false,
 "required_pull_request_reviews": {"required_approving_review_count": 0},
 "restrictions": null, "allow_force_pushes": false, "allow_deletions": false}
EOF
echo "  main: pull requests only; required checks ${REQUIRED_CHECKS}."

step 'Done'
echo '  Every push to main now proposes a deploy of what changed; approve it in Actions.'
