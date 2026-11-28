# Running the test suite

Use a disposable Supabase stack with CLI 2.76.8, Deno 2.9.6 and Node 22. From the repository root, run:

```sh
npm ci --prefix apps/identity
supabase start
python3 tests/supabase/run_application_local.py --confirm-disposable
```

The runner executes the Auth and Data API checks, all MCP HTTP groups, and the multipart import and ZIP download tests. The OAuth group uses the Identity lockfile to test Connected Apps revocation with the production helpers and the native Auth server. The adapters run from their checked-in entry points against actual local Auth, PostgREST, PostgreSQL and Storage. The runner starts adapters on port 8000, so run it on an isolated machine without publishing that port. Tests create synthetic fixtures and leave them in the disposable stack.

The application runner reports a nonzero result if any group fails and still runs the other groups. The database workflow also runs the native queue lifecycle tests against real PGMQ, the standalone PostgreSQL concurrency tests, and the export reference portability regression. The export regression is a separate final CI step. It requires a complete-export positive control and then checks that the default export can be previewed in a fresh destination. It is expected to fail if the default export silently omits a referenced archived entity.

Use `bash scripts/check-edge.sh` for frozen Edge type checks and codec/contract tests, and `npm test` in `apps/identity` for identity unit tests. The browser OAuth and passkey flow requires a configured identity origin and provider and is outside the local HTTP runner.

## Official MCP client and OIDC

Start the disposable stack with the Custom Access Token Hook enabled and an ES256 signing key in Auth. The pinned Supabase CLI supplies a disposable ES256 key by default. Run from the repository root:

```sh
npm ci --prefix tests/supabase/sdk
python3 tests/supabase/run_mcp_local.py --confirm-disposable --sdk
```

The OAuth group requests `openid email` with PKCE, state and nonce. The client checks the ID token against Auth's JWKS and expects MCP to deny it. With a resource-bound access token, the official MCP client must negotiate `2026-07-28`, list and call tools, and read an authorized resource. The SDK receives tokens from the native OAuth harness and connects to the local Deno adapter. Add `--browser` to exercise the [revocation form](frontend/README.md#connected-apps-revocation-in-chromium) in the same run when Identity is running.

The database workflow installs the locked SDK and Playwright dependencies and runs both acceptance modes with `bash scripts/check-application-ci.sh --confirm-disposable`. That command builds and starts Identity against the disposable Supabase instance and stops the test server when the application suite finishes.

The [recovery drill](../docs/RECOVERY.md) runs separately on two disposable stacks and restores synthetic database and Storage backups before rerunning the Registry, Auth and MCP checks.
