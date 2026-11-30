---
name: workspace-setup
title: Set up a workspace
type: procedure
version: 1.0.0
executor: ops/deploy/bootstrap_access.py, run by the account owner
description: Create the owner's workspace, install the platform procedures and give the OAuth apps (Claude, ChatGPT) access to the MCP.
---
Create the owner's workspace, install the platform procedures and give the OAuth apps (Claude, ChatGPT) access to the MCP. Run it once after the first deploy, and again to add an app, renew the grants or update the platform procedures.

## Before you start

- The backend and the Identity are deployed (`ops/deploy/deploy.sh`).
- The owner has an account on the Identity with a confirmed email.
- The owner runs the procedure on their own computer, with a Supabase access token. The token and the session are never stored or printed.

## Steps

1. **OAuth apps.** The apps listed in `ops/deploy/config/oauth-clients.json` are registered as public OAuth clients (PKCE, no client secret). Their client IDs are not secret.
2. **Owner session.** A short-lived session is opened for the owner's email: a sign-in link from the Auth admin API is exchanged at once for a session. No email is sent. The session is signed out at the end.
3. **Workspace.** `workspace_create(name, slug)` makes the owner its single owner, or the owner's existing workspace is reused (`--slug` picks one of several).
4. **Platform procedures.** The `capability` and `procedure` type templates and the procedures in `registry/process-kinds/` are installed through `template_upsert`, `entity_create` and `entity_update`. See *Platform procedures* below.
5. **MCP access.** For each app, the owner connects it with the MCP URL and its client ID, and approves the consent screen on the Identity. As soon as the consent exists, `oauth_grant_issue` grants the app the 19 delegable operations in this workspace (reads only for a viewer) for 89 days. The app then reconnects once: its first token was issued before the grant.

## Platform procedures

- A procedure installed by the platform has `maintainer: platform` and the tag `system`. Running this procedure again updates it to the version in the repository.
- To adapt one to the company, set `maintainer` to `workspace`. From then on it belongs to the company and is never changed by the platform. An archived procedure is also left alone.
- These are definitions, not executions: installing a procedure never starts anything.

## Done when

- The owner is a member with role `owner`.
- The four platform procedures are listed as Process Kinds of type `procedure`.
- Each approved app has an active grant, and its MCP connection lists the tools.
