---
name: person-onboarding
title: Onboard a person
type: procedure
version: 1.0.0
executor: Registry members API (member_invite, member_accept_invitation) and the Identity
description: Invite a person to the workspace with a role, have them create and confirm their account, and accept the invitation.
---
Invite a person to the workspace with a role, have them create and confirm their account, and accept the invitation. Membership and login are separate from the optional Person entity that describes them in the Registry.

## Roles

`owner` (exactly one per workspace, never invited), `admin`, `editor`, `viewer`. Only an owner or admin invites, changes roles or removes members.

## Steps

1. **Invite.** An owner or admin calls `member_invite(workspace, email, role)`. It returns a one-time `egi_` invitation token valid for 7 days and revokes any earlier pending invitation for the same email. The action is audited. The system does not send the token: give it to the person through a channel you trust.
2. **Account.** The person creates an account on the Identity and confirms the email. Signing in uses a magic link or, once enrolled, a passkey. Passkeys are tied to the Identity address; if it changes, the Identity offers to create a new one.
3. **Accept.** Signed in, the person calls `member_accept_invitation(token)`. It succeeds only for the confirmed email the invitation was sent to, before it expires, if it was not revoked, and if they are not already a member.
4. **Describe (optional).** Register a Person entity (kind `person`) for them, with relations such as `owns`, `manages` or `reports_to`. The entity is descriptive: it grants no access.

## Changes later

- `member_update_role` changes the role; `member_remove` ends the membership. Both are owner/admin actions and are audited.
- Removing a member makes their OAuth grants in that workspace ineligible.

## Done when

The person appears in the workspace members with the intended role and can sign in.
