# EntityGraph verification run

## Discovery quota, SDK and browser release checks

Base revision `4112db2`. The OAuth suite passed with `oauth_mcp.py --confirm-disposable --sdk --browser` on a reduced loopback stack with PostgreSQL 17.6, GoTrue 2.186.0, PostgREST 14.4, Deno 2.9.6, Node 22.23.5 and Chromium 156.0.8078.79. The official SDK verified protocol discovery, tools and resources with a resource-bound ES256 access token. It rejected the valid ES256 ID token. Connected Apps revocation in the local production build denied the next MCP request and OAuth refresh while direct Registry access continued.

`oauth_rate_limit.py --confirm-disposable` acceptance logic passed with native JWTs on the local stack. The direct OAuth session RPC used the last discovery slot, MCP returned 429 for the next catalog request, and a permitted tool call still ran. Both quota windows reopened after aging the synthetic tickets. The 21 OAuth SQL checks, 23 Identity tests, Identity typecheck and build, 13 Edge tests, 11 provisioning tests, and all 28 migration hashes passed.

The recovery drill passed separately with Storage 1.37.7 and completed in 26.3 seconds on synthetic data. The updated GitHub database workflow now requires both SDK and browser modes. The workflow itself, the bundled CLI Edge runtime and hosted acceptance remain unverified in this checkout.

## Concurrent OAuth grant admission

Base revision `16119c3`. The acceptance harness ran `run_limit` from `tests/supabase/oauth_rate_limit.py` against the reduced disposable stack with PostgreSQL 17.6, GoTrue 2.186.0, PostgREST 14.4 and Deno 2.9.6. It seeded 59 recent tickets for one synthetic grant. The first read remained in an open PostgreSQL transaction while the second read entered through PostgREST with a native OAuth token.

The baseline admitted both operations. With the migration applied, the first operation took slot 60 and the second returned `RATE_LIMITED`. A subsequent MCP call using the same grant received the same limit decision. The workspace audit preserved one success and one refusal for the concurrent pair, each attributed to the grant, user and OAuth client. Aging the fixture tickets outside the window restored MCP access.

The 21 native OAuth SQL checks and `oauth_mcp.py --confirm-disposable` also passed. `python3 scripts/check-migration-history.py` verified 27 migration hashes. The application runner includes the new test. Hosted verification and admission limits for protocol discovery remain open.

## Consistent delegated OAuth authorization

Base revision `0931dee`. The new downgrade assertion failed on the baseline because discovery still reported a write after the editor became a viewer. After the migration, `tests/identity/oauth_grants.sql` and `tests/identity/oauth_dispatch.sql` gave 21 pass notices when run via `psql -X -v ON_ERROR_STOP=1` against the native Auth schema. Both files rolled back their fixtures.

The tests confirm that discovery and dispatch reject suspended accounts and deleted clients with existing claims. They also confirm that a removed membership cannot make default workspace routing ambiguous, and that archiving a linked App removes eligibility for token audience issuance, discovery and dispatch. OAuth context lists the effective grant's tools.

`oauth_mcp.py --confirm-disposable` passed against live GoTrue 2.186.0, PostgREST 14.4, PostgreSQL 17.6 and the Deno 2.9.6 MCP adapter. The same issued JWT lost writes at both HTTP boundaries after downgrading its member, kept its authorized read and reflected the reduced capabilities in MCP context. Native consent withdrawal still denied the next request and preserved the direct Registry session.

The maintenance and recovery scenarios passed on the same reduced local service setup with Storage 1.37.7. Recovery completed in 26.2 seconds on synthetic data. `python3 scripts/check-migration-history.py` verified 26 migration hashes, with the earlier 25 files byte-identical. Hosted acceptance and the remaining C02–C05 cases are still open.

## Backend maintenance and recovery

Base revision `55bb89f`. The tests ran the actual adapters on the reduced local stack with PostgreSQL 17.6, GoTrue 2.186.0, PostgREST 14.4, Storage 1.37.7 and Deno 2.9.6. The Storage runtime and the native migration coverage matched the previous recovery run.

| Check | Observed result |
|---|---|
| `run_maintenance` in `tests/supabase/maintenance.py` | A direct database operator enabled and disabled maintenance. Anonymous and authenticated Data API reads, a direct write, both MCP credential types and an existing Export returned 503 while closed. Auth still authenticated the caller. After reopening, all tested surfaces recovered without the blocked write creating a row. Repeated toggles produced exactly two audit events. |
| Migration applied to running PostgREST | A pre-existing database hook caused the migration to fail and roll back. With that test setting removed, the migration committed and PostgREST reloaded the hook without restarting. |
| `bash scripts/application-maintenance.sh status\|enable\|disable` | All three commands worked against the disposable PostgreSQL instance through the test `psql` launcher. |
| Existing MCP and Exchange regression | MCP read smoke and the Golden Path passed. Both Exchange integration tests passed. |
| `run_recovery` in `tests/supabase/recovery_drill.py` | The source entered maintenance before the snapshot. The isolated destination recovered the incident audit event and kept an independent flag. Auth, Registry, Storage, Exchange and MCP resumed in 27.9 seconds end to end on synthetic data. |
| `bash scripts/check-edge.sh` and `python3 scripts/check-migration-history.py` | Frozen type checks, 13 Edge tests and 25 migration hashes passed. The original 24 migrations are byte-identical. |

The verified switch covers the Data API and the application endpoints that depend on it. Hosted PostgREST, the complete GitHub Actions workflow, Cloudflare maintenance routing and the production incident exercise remain pending. [Operator commands and scope](docs/RECOVERY.md#backend-maintenance)

## Disposable Supabase recovery

Base revision `ebf9554`. The run exercised `run_recovery` in `tests/supabase/recovery_drill.py` with two sequential loopback stacks. It used PostgreSQL 17.6, GoTrue 2.186.0, PostgREST 14.4, Storage 1.37.7 and Deno 2.9.6. The limited Docker disk prevented the full Supabase CLI stack from starting. The fallback used Docker for PostgreSQL, Auth and PostgREST, the official Storage application under host Node 24.22.3 with its filesystem addon rebuilt, and a loopback gateway. The fallback applied the Registry/Auth migrations and the Storage portions of the native migrations. PGMQ, Cron and the remaining native platform setup were outside this run.

| Check | Observed result |
|---|---|
| Capture from source | Created a workspace, record, OAuth consent and grant, a working opaque credential, and a pending Exchange import. Captured the database and the private ZIP separately with SHA-256 digests. |
| Restore into an empty destination | Provisioned independently from migrations. Restored the data in one transaction and uploaded the exact ZIP bytes through Storage. The destination kept its own cursor signing key and began with zero restored Auth sessions. The first attempt exposed a duplicate migration-generated cursor key, which the final archive excludes. |
| Application after restore | Fresh direct sessions read the restored Registry record and audit history. Tenant isolation and private Storage access remained enforced. The pending import committed and persisted the expected record. |
| MCP after restore | Restored OAuth consent and workspace grant allowed fresh resource-bound access. The old opaque token and the first request after consent revocation both received 401. |
| Synthetic elapsed time | 29.9 seconds end to end, including 10.7 seconds from destination provisioning to application acceptance in the fallback stack. |

The checksum verifier rejected a modified synthetic file. The full CLI workflow is configured for relevant pull requests, dispatch and monthly execution. GitHub Actions and a hosted restore are still pending. [Drill command and acceptance scope](docs/RECOVERY.md)

## Hosted MCP Auth configuration

Base revision `6987a37`. `python3 -m unittest discover -s tests/provision -v` passed 11 tests. They cover the request sequence, idempotent apply, incomplete database setup, existing hooks, readback mismatch, explicit disable, discovery validation and redirect rejection. Management API responses were synthetic. The redirect check used a real loopback HTTP server.

The catalog query in `scripts/configure_mcp_auth.py` ran via `psql -X -Atq -v ON_ERROR_STOP=1` on PostgreSQL 17.6 after applying the local Auth and application migrations. It returned true under the read-only test role. After a temporary execution grant to `anon` it returned false, and the transaction rolled back. `python3 scripts/check-migration-history.py` verified all 24 hashes.

The request fields and endpoints match the published Management API schema. A hosted project has yet to run the commands and the authenticated acceptance and recovery checks. [Configuration and recovery procedure](docs/DELEGATED_AUTHORIZATION.md#configure-and-verify-a-hosted-project)

## Official MCP client and ES256, 27 November 2026

Base revision `ae381dc`. The loopback stack used GoTrue 2.186.0, PostgREST 14.4, PostgreSQL 17.6, Deno 2.9.6, Node 22.23.5 and a disposable ES256 signing key. It applied 20 migrations with the OAuth hook enabled. The four native Storage, Queue and platform migrations stayed outside this run.

The local harness ran `oauth_mcp.py --confirm-disposable --sdk --browser` with the pinned official MCP client 2.4.0 and Chromium 156.0.8078.79. The native code exchange issued an ID token for the registered client and requested nonce. The test verified its signature using the issuer's JWKS and the official MCP client received 401 when presenting it. With the resource-bound access token, the client negotiated `2026-07-28`, listed and called tools, and listed and read the predicates resource. The same run revoked consent in Chromium and verified 401 on the first subsequent MCP call, rejection of OAuth refresh and continued direct Registry access.

The original `oauth_mcp.py --confirm-disposable` path passed on the same stack. `python3 scripts/check-migration-history.py` verified all 24 hashes. The test covers a pre-registered synthetic client; hosted configuration, key rotation and ChatGPT/Claude acceptance are open. [Reproduction instructions](tests/README.md#official-mcp-client-and-oidc)

## Connected Apps browser acceptance, 27 November 2026

Base revision `3ee0bc0`. Node 22.23.5 built and served the production Identity bundle with `npm run build` and `npm run start -- -H 127.0.0.1 -p 3000`. The local fallback used GoTrue 2.186.0, PostgREST 14.4, PostgreSQL 17.6 and Deno 2.9.6 with 20 repository migrations and the OAuth hook enabled. The four Storage, Queue and native platform migrations were outside this run.

The OAuth integration passed in both modes, `oauth_mcp.py --confirm-disposable --browser` and `oauth_mcp.py --confirm-disposable`, against the same loopback services. The browser run used Playwright 1.62.1 and Chromium 156.0.8078.79. It confirmed the signed-out redirect, used a real synthetic direct session to submit the form and found the app absent after revisiting the canonical page. The first subsequent MCP call returned 401 before expiry, OAuth refresh was denied and the direct Registry session still read the fixture. The browser test seeds the Auth session, so email and passkey sign-in remain outside its scope.

The CI runner retains its server-helper path. The browser mode is available through `python3 tests/supabase/run_mcp_local.py --confirm-disposable --browser`. [Local browser setup](tests/frontend/README.md#connected-apps-revocation-in-chromium)

## MCP resource audience, 27 November 2026

Base revision `55a6cd7`. The isolated stack used GoTrue 2.186.0, PostgREST 14.4, PostgreSQL 17.6, Deno 2.9.6 and Node 22.23.5. The loopback fallback applied 20 repository migrations and configured the new Auth hook. Four native Storage, Queue and platform migrations stayed outside this run.

| Check | Observed result |
|---|---|
| `oauth_mcp.py --confirm-disposable`, with the test runner pointed to the loopback services | Eight pass checkpoints. Public discovery and the 401 challenge advertised the same resource. A real token with the generic audience stayed denied after grant issuance at the MCP and both OAuth RPCs. The OAuth refresh returned the exact resource audience, and the refreshed token could use its granted operations. |
| `oauth_mcp.py --confirm-disposable --registry-boundary-only` | Three pass checkpoints. Direct Registry access and native consent removal still worked. |
| `tests/identity/oauth_grants.sql` and `tests/identity/oauth_dispatch.sql` via `psql -X -v ON_ERROR_STOP=1` | 18 pass checkpoints, including the hook's execution privileges and rejection of generic, foreign, multiple and null audiences at both OAuth RPCs. |
| `smoke.py`, `mcp_read_smoke.py --direct-deno`, `golden_path.py`, `registry_workflows.py` | Passed, including all five Registry workflow tests and opaque credential revocation. |
| `bash scripts/check-edge.sh` and `python3 scripts/check-migration-history.py` | Frozen type checks, 13 Edge tests and 24 migration hashes passed. The original 23 migrations are byte-identical. |

With the resource audience enforced, Connected Apps withdrawal still yielded 401 on the first subsequent MCP call and the native refresh failed. Hosted Auth configuration, browser form submission, asymmetric/ID token validation and real MCP client acceptance remain open.

## Connected Apps revocation, 27 November 2026

Base revision `7902fa4` was imported from `mini-system-connected-apps.zip`. The run used synthetic accounts, GoTrue 2.186.0, PostgREST 14.4, PostgreSQL 17.6, Deno 2.9.6 and Node 22.23.5. The pinned Supabase CLI stack could not unpack its database image within the available disk space. The disposable fallback ran the real Auth and Data API services behind a loopback proxy and applied 19 repository migrations, including OAuth delegation. The four migrations for native Storage, Queue and platform features were outside this run.

| Check | Observed result |
|---|---|
| `oauth_mcp.py --confirm-disposable`, using the local service keys in the test runner | Seven pass checkpoints. Native authorization-code + PKCE, direct Registry isolation, explicit grants, MCP read/write and audit, workspace grant revocation and Connected Apps consent withdrawal passed. |
| Native consent withdrawal | The first MCP tool call returned 401 before JWT expiry on both runs, at 0.921 s and 0.762 s from starting the Identity helper. The native token endpoint rejected the latest refresh token. The same direct Registry session still read the row. Omitting the Identity helper's revocation made the regression fail because the MCP call returned 200. |
| `oauth_mcp.py --confirm-disposable --registry-boundary-only`, using the local service keys | Three pass checkpoints including direct/delegated RLS separation and native consent removal. |
| `tests/identity/oauth_grants.sql` and `tests/identity/oauth_dispatch.sql` via `psql -X -v ON_ERROR_STOP=1` | 16 PostgreSQL checks passed against the native GoTrue schema. Both transactions rolled back. |
| `smoke.py`, `mcp_read_smoke.py --direct-deno`, `golden_path.py` and `registry_workflows.py` against the same services | Passed the Auth/Data API checks, read smoke, Golden Path and all five Registry workflow tests. |
| `node --experimental-test-isolation=none --test tests/*.test.mjs`, `npm run typecheck` and `npm run build` in `apps/identity` | 23 Identity tests passed. Typecheck and build passed. |
| `bash scripts/check-edge.sh` | Frozen type checks and all 13 Edge tests passed. |
| `python3 scripts/check-migration-history.py` | All 23 original migration IDs, names and hashes matched. |

The integration calls the same Connected Apps helpers as the Next.js server action. Browser form submission, MCP resource audience enforcement, the full Supabase CLI workflow and production acceptance remain open. Local reproduction commands are in [Delegated authorization](docs/DELEGATED_AUTHORIZATION.md).

## Authority WebAuthn verification, 27 November 2026

Base revision `1aeff67`. In `apps/identity`, `npm run typecheck`, `node --experimental-test-isolation=none --test tests/*.test.mjs` and `npm run build` passed on Node 22.23.5. All 19 tests passed, including three new tests that verify real ES256 signatures and reject modified intents, changed sessions, stale counters, foreign origins and missing user verification. `npm audit --omit=dev` reported zero advisories.

A local Chromium run registered a virtual WebAuthn authenticator, used the browser credential API to sign an archive intent, verified the assertion in Node and rejected the same assertion after changing the version. The production queue, enrollment, single-use execution and MCP connection remain open under [H02](docs/PRODUCTION_V0.md#h-mini-app-surfaces).

## Workspace overview, 27 November 2026

Base revision `04a6bda`. On Node 22.23.5, `npm run build` passed for Registry with the existing 12 lint warnings, and `node --experimental-test-isolation=none --test tests/*.test.mjs` passed all 5 Registry tests.

Chromium against the Registry production build passed the 320 px overview layout and axe scan, saved view navigation and reload, Back navigation, role-filtered links, empty saved views, and rejection of a view ID from another workspace. The browser used preview data.

`PGUSER=postgres PGDATABASE=entitygraph_test bash tests/postgres16/run.sh` passed with 128 PASS notices on isolated PostgreSQL 16.16. This was the standalone test runner, separate from live Supabase and MCP integration.

## Frontend stabilization, 27 November 2026

The baseline is the full source snapshot from `registry-pulse-D.zip` (`registry-pulse-d-snapshot`, `b832516`). The archive contains working-tree changes beyond its original Git HEAD. Checks used Node 22.23.5 and a fresh PostgreSQL 16.16 database.

| Check | Observed result |
|---|---|
| `npm ci --offline --ignore-scripts` from each lockfile | Both installs reproduced from the populated npm cache. |
| `npm run build` in both apps and `npm run typecheck` in Identity | Both production builds passed, including the default Registry Turbopack build. Registry reported 12 existing lint warnings and zero errors. |
| `node --experimental-test-isolation=none --test tests/*.test.mjs` in each app | 3 Registry tests and 16 Identity tests passed. |
| `npm audit --omit=dev` in each app | No reported production dependency advisories at the time of the run. |
| Chromium with both Next.js production builds | Preview checks passed for delayed search, template loading and retry, attribute preservation, comma options, required fields, creation, archiving, keyboard relation selection, theme switching, 320 px reflow and desktop workspace navigation. The tested login and relation picker passed the automated axe scan. |
| `PGUSER=postgres PGDATABASE=entitygraph_test bash tests/postgres16/run.sh` | Passed with 125 PASS notices in an isolated `postgres:16-alpine` container. This standalone runner uses the repository's Auth shim. |

The browser run used Harbor preview data and exercised the public login and recovery pages without a Supabase connection. Live email delivery, cross-origin consent, passkeys, real MCP clients and the Authority workflow remain release work. See [Production v0](docs/PRODUCTION_V0.md).

## Archive baseline, 25 November 2026

Run date: 25 November 2026 (Europe/Madrid). Source revision: `5124952d6374bac08741c404afbb5bfce8deb8e8`.

| Check | Observed result |
|---|---|
| Identity unit tests | 15 passed, 0 failed, Node 24.22.3. The application declares Node 22 as its target. |
| Migration manifest | All 17 packaged migration IDs, names and byte hashes matched. |
| Source and test fixtures | Python, JSON, TOML and Bash checks passed. The exchange ZIP fixture and manifest digests matched. Seven workflow test methods were discovered. |
| Application HTTP | Blocked at startup. Supabase CLI and a local stack were unavailable. No new workflow test ran. |
| Edge checks | Blocked before type checking or tests. Deno 2.9.6 was unavailable. |
| PostgreSQL and PGMQ | Blocked before connecting. psql and a local server were unavailable. |
| Filtered-export regression | Included as a hard assertion. No live result was obtained. |

The selected ParallelSandbox integration exposed no runner in this session. The commands in this report ran in the available workspace. No hosted systems were used.

See [test instructions](tests/README.md) for a disposable-stack run. The archived logs under `test-results/` contain the command, process output and exit status for each check.
