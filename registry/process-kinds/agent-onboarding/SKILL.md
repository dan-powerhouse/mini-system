---
name: agent-onboarding
title: Onboard an agent
type: procedure
version: 1.0.0
executor: Registry entity and relation API, and the workspace token API (token_issue)
description: Describe an agent in the Registry, relate it to the people and work it serves, and, if it must reach the workspace, give it access through a member's credential.
---
Describe an agent in the Registry, relate it to the people and work it serves, and, if it must reach the workspace, give it access through a member's credential. An Agent entity never carries credentials or execution authority.

## Steps

1. **Describe.** Register an Agent entity (kind `agent`) with a type such as `coding_assistant`, and the attributes its template defines (for example provider, model, capabilities).
2. **Relate.** Add relations that say who is responsible and what it may do: `supervises` or `delegates_to` (person → agent), `can_execute` (agent → Process Kind), `uses` (agent → app or object).
3. **Access (only if needed).** The agent acts as a member, never as itself:
   - **Chat clients that support OAuth** (Claude, ChatGPT): follow *Onboard an app*.
   - **Other clients:** an owner or admin calls `token_issue(workspace, member, label, scopes, expires_at)`. The raw `egt_` token is shown once; store it only in the agent's secret store. Scopes: `read`, optionally `write`, and `manage` (requires `write` and an owner or admin) for ontology changes. Set an expiry.
4. **Revoke.** `token_revoke` ends a token at once. Archiving the Agent entity does not revoke credentials: revoke them first.

## Done when

The Agent entity exists with its relations, and any credential it uses is issued to a named member, labelled, scoped and set to expire.
