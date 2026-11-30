---
name: app-onboarding
title: Onboard an app
type: procedure
version: 1.0.0
executor: Registry entity API, ops/deploy/config/oauth-clients.json (deploy) and oauth_grant_issue
description: Describe an app in the Registry and, when it signs in to the MCP with OAuth (such as Claude or ChatGPT), register it as an OAuth client and grant it access to one workspace.
---
Describe an app in the Registry and, when it signs in to the MCP with OAuth (such as Claude or ChatGPT), register it as an OAuth client and grant it access to one workspace. An App entity is descriptive: it is never a login credential.

## Steps

1. **Describe.** Register an App entity (kind `app`) with a type such as `saas`, `api` or `mcp_server`, and relations such as `supports` (app → Process Kind), `integrates_with` or `stores`.
2. **Register the OAuth client** (MCP clients only). Add the app to `ops/deploy/config/oauth-clients.json` with its exact redirect URLs and merge the change. The deploy registers it as a public client (PKCE, no client secret); the run summary shows its client ID. Dynamic client registration stays off.
3. **Connect.** A member adds the app with the MCP URL and the client ID, signs in on the Identity and approves the consent screen.
4. **Grant.** After the consent, the member calls `oauth_grant_issue(workspace, client, operations, expires_at, app)`: only operations the member may perform (no mutations for a viewer), at most 90 days, optionally linked to the App entity. A new grant for the same member, client and workspace replaces the old one. *Set up a workspace* does this step for the owner.
5. **Reconnect.** The app reconnects once so its token carries the MCP audience.

## Revoke

A member revokes the app on the Identity page *Connected apps*, or with `oauth_grant_revoke`. Revocation takes effect on the next request. If the grant is linked to an App entity that becomes inactive, the grant stops working.

## Done when

The app's MCP connection lists the tools, and the grant appears in the workspace's grant list with its operations and expiry.
