# Decision register

The production and day-after plan selects Cloudflare for frontend hosting, DNS and protection, with Identity targeting Workers. The deployment gates are tracked in [Production v0](PRODUCTION_V0.md).

Owner-confirmed production v0 direction (2026-11-27). The backend supports ChatGPT and Claude through the custom MCP (target revision `2026-07-28`) independently of the Registry, Authority and lightweight Workspace mini app surfaces. Shared login and OAuth consent are hosted separately so apps can reuse identity. The Registry visual language stays in place while surface hierarchy and the existing implementation are refined. The owner approved cryptographic signatures for Authority. The operation and signer policy remains open.

Owner-confirmed MCP foundation (2026-11-24). The custom application MCP provides domain tools with enforced application rules. Official Supabase MCP is restricted to development/infrastructure administration. Preserve the nine existing tool contracts and three resources as compatibility core. Native delegated OAuth is in scope, but exact expanded signatures, grant/confirmation details and worker activation remain gated. No brand or permanent domain selected. Supabase remains the identity authority and sole application backend.

Owner-confirmed direction: Supabase-only backend; five Registry kinds: People, Objects, Process Kinds, Agents and Apps; Process executions are outside Registry; preserve original features and hard gates; prefer licensed existing software. 

The following are *proposed* development defaults, subject to owner approval: explicit multi-workspace, one owner, role matrix, one row per ordered edge triple, direction/helper semantics, versioned current templates with reject-on-invalidation, no link schema, simple text search, terminal archive, 1 MiB body cap, stale Process Kind definition review threshold 90 days, personal/shared views, ZIP CSV + manifest, private cache 30 s, modern-only MCP, empty workspace catalog.

Open before production: identity-only host and stable RP origin; invitation delivery/SMTP; Google OAuth config; privacy/audit retention; production Supabase managed Postgres version (development Registry verified on 17.12); credential architecture details and compatibility of opaque agent token contract with native MCP OAuth. Opaque revocable tokens remain supported for unattended clients; native OAuth for authorized delegated clients is implemented without weakening the current boundary. Native OAuth/OIDC identity and passkey integration are requested; the SQL deny-by-default boundary is deployed in development and delegated Registry authorization is tested locally, while hosted activation, browser hosting, stable RP domain and service naming remain open. No autonomous orchestration or execution graph in current scope. Process storage is required now; queue execution behavior follows once Registry works. No production credentials or deployment are included. The owner designated hosted Registry as a persistent development/test environment, not to be reset or removed. The baseline and private execution candidate are installed; only MCP is deployed, and no worker API or automatic scheduler is enabled.

Technical working defaults: singular table names; public read surface with RLS, `private` schema for nonexposed functions and credential hashes, explicit grants, named RPCs; database DTOs snake_case mapped to camelCase public contracts at adapter boundary. SQL functions use a trusted actor resolved from auth, not request parameters. Draft names and function signatures in CONTRACTS are implementation proposals; do not treat unimplemented RPCs as live APIs. Current verification is in [Status](STATUS.md).

## Registry and execution boundary

- Process Kind is a registered reusable Center-defined standard, analogous to a skill package. Process is a many-to-one operational instantiation executed by Edges; it is never a Registry entity. Execution graph explicitly deferred until the rest is working.
- Keep a separate Process table. Use immutable versioned standards so executions are reproducible. Exact package format, Edge identity/authorization, status transitions, dispatch, retry and lease policy are proposed implementation details; do not activate them until reviewed and tested.
- Source migrations keep their exact IDs and SHA-256 hashes in `supabase/migration-manifest.json`, checked by `ops/ci/check-migration-history.py`. Never replay or rewrite an applied migration; append reviewed forward migrations. Preserve Registry. A fresh installation applies all of them on a real Supabase stack.

## Capabilities, procedures and development automation

Owner-confirmed (2026-11-30):

- Process Kinds hold the company's capabilities and procedures as skill-like packages. Two Process Kind types: `capability` (what the company knows how to do) and `procedure` (how it runs itself). Their templates are in [`registry/process-kinds/templates.json`](../registry/process-kinds/templates.json); every field is optional, so the company's own Process Kinds of these types stay simple.
- System workflows (workspace setup, onboarding of people, agents and apps) are platform-maintained procedures, not a separate store. They are versioned in [`registry/process-kinds/`](../registry/README.md) and installed into a workspace by the owner's setup (`ops/deploy/bootstrap_access.py`) through the public Registry API, never by a migration or seed. Installed procedures carry `maintainer: platform` and the tag `system`; the platform updates them only when the package version changes. Setting `maintainer: workspace` hands one over to the company, after which the platform never changes it; archived ones are also left alone.
- The platform code that carries a system procedure out (Registry RPCs, the Identity, the setup script) is its executor. Installing a procedure starts nothing. Publishing immutable package versions and recording Process executions stay disabled until approved.
- Development and integration automation (CI, deploy, maintenance and their tests) lives in [`ops/`](../ops/README.md) and `.github/workflows/`. It manages the platform's infrastructure, so it is never a Process Kind, Registry entity or MCP tool.

## Exchange implementation boundary

The current export adapter delivers an authenticated ZIP response rather than the target signed Storage URL. This is an interim implementation, not an approved change to CONTRACTS or ACCEPTANCE. Native Cron scheduling and the end-to-end Storage/Edge verification remain open.

## Prepared execution candidate (not an owner-approved activation)

The private native PGMQ implementation is installed in development and part of the reconciled baseline, without any worker access. Its activation policies remain subject to review. Candidate defaults are owner/admin Center writes, ack-at-claim in the same transaction as a durable fenced attempt, explicit expiration and retry dispatch, same Edge assignment on retry unless a future reviewed reassignment API is added, and 1–3600 second lease bounds. These are implementation candidates, not additional approved architectural decisions. No public execution RPCs, worker identity or scheduler are enabled. The publication Edge adapter is disabled pending approval of the semantic package format and actual Storage integration. No destructive cleanup of uploaded standards on ambiguous publication is performed; orphan reconciliation remains open.

The delegated grant model, MCP audience binding and dispatcher are implemented and tested locally but not activated in any hosted project; activation requires review.

MCP v6 is active in the designated development Registry. Golden Path first: nineteen tools cover Registry operations, discovery, create-only ontology setup and entity history. The new opt-in `manage` scope requires `write` and current owner/admin role; old credentials are not widened. The actual local acceptance test discovers kinds and schemas and verifies committed data and audit via an independent authenticated API. Broader administrative tools, confirmation policy and hosted delegated OAuth remain unfinished. No new architecture or branding.
