# Verification status

This page records what is verified today and what is still open. It is replaced, not appended to: the evidence for each change, with exact commands and results, goes in its pull request (see [AGENTS.md](../AGENTS.md)). The release gates are in [Production v0](PRODUCTION_V0.md).

Last updated with the OAuth discovery and recovery change (28 November 2026).

## Verified on a disposable local stack

Synthetic data only. The local runs used PostgreSQL 17.6, GoTrue 2.186.0, PostgREST 14.4, Storage 1.37.7, Deno 2.9.6, Node 22 and Chromium. The standalone SQL suite ran on PostgreSQL 16.

| Area | Command | Result |
|---|---|---|
| Migration history | `python3 ops/ci/check-migration-history.py` | 28 IDs, names and hashes match |
| Registry database | `bash tests/postgres16/run.sh` | 137 checks pass, including the platform procedures install (acceptance 121–123) |
| Edge functions | `bash ops/ci/check-edge.sh` | Frozen type checks and 13 tests pass |
| Delegated OAuth | `tests/identity/oauth_grants.sql`, `tests/identity/oauth_dispatch.sql` | 21 checks pass |
| OAuth and MCP end to end | `python3 tests/supabase/oauth_mcp.py --confirm-disposable --sdk --browser` | Pass with the official MCP client 2.4.0 and Chromium |
| OAuth limits | `python3 tests/supabase/oauth_rate_limit.py --confirm-disposable` | Operation and discovery quotas pass, including concurrent admission |
| Ops scripts (deploy, setup, platform procedures) | `python3 -m unittest discover -s ops/tests` | 57 tests pass against synthetic API responses |
| Maintenance and recovery | `tests/supabase/maintenance.py`, `tests/supabase/recovery_drill.py` | Pass; recovery completes in about 27 seconds |
| Identity app | `npm test`, `npm run typecheck`, `npm run build` in `apps/identity` | 23 tests, typecheck and build pass |
| Registry app | `npm test`, `npm run build` in `apps/registry` | Tests and build pass with 12 existing lint warnings |

## Open

- **CI:** the GitHub Actions workflows (`db.yml`, `recovery.yml`, `identity.yml`, `edge.yml`) have not yet run on GitHub.
- **Hosted project:** Auth configuration with `ops/deploy/configure_mcp_auth.py`, authenticated acceptance, signing-key rotation and a hosted restore.
- **MCP clients:** ChatGPT and Claude acceptance with a registered OAuth client.
- **Hosting:** Identity and Registry on Cloudflare, separate login and consent origins, a stable passkey RP origin, email delivery, and Cloudflare maintenance routing.
- **Authority:** credential enrollment, the approval queue and execution.
- **Processes:** no worker or scheduler is active; activation stays gated (see [Decisions](DECISIONS.md)).
