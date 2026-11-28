#!/usr/bin/env python3
"""Delegated MCP access with a real native Supabase OAuth 2.1 access token.

Runs authorization-code + PKCE against local Supabase Auth
(OAuth server enabled in supabase/config.toml): admin client registration,
authorize redirect, user consent through the Auth API, code exchange. The token
is then used against the exact MCP adapter. Registry access requires an explicit
grant issued from the member's direct session. Then Connected Apps withdraws
native consent and the test checks both MCP access and token refresh.
Disposable local stack only. No credentials are printed.
"""
import argparse
import base64
import hashlib
import json
import secrets
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from local_adapter import ADAPTER_URL
from mcp_read_smoke import ReadAPI
from smoke import BASE, check, local_keys

REDIRECT = 'http://127.0.0.1:9/callback'
RESOURCE = BASE + '/functions/v1/mcp'
IDENTITY_REVOKE = Path(__file__).resolve().parents[2] / 'apps/identity/tests/revoke-connected-app.mjs'
IDENTITY_BROWSER_REVOKE = IDENTITY_REVOKE.with_name('revoke-connected-app-browser.mjs')
SDK_ACCEPTANCE = Path(__file__).with_name('sdk') / 'acceptance.mjs'


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def jwt_part(token, index):
    payload = token.split('.')[index]
    return json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4)))


def claims(token):
    return jwt_part(token, 1)


def exchange_token(api, **fields):
    req = urllib.request.Request(BASE + '/auth/v1/oauth/token', method='POST',
                                 data=urllib.parse.urlencode(fields).encode(),
                                 headers={'apikey': api.public, 'Content-Type': 'application/x-www-form-urlencoded'})
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        with error:
            return error.code, json.load(error)


def authorize_client(api, user_token, client_id, *, oidc=False):
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    state = secrets.token_urlsafe(24)
    fields = {'response_type': 'code', 'client_id': client_id, 'redirect_uri': REDIRECT,
              'code_challenge': challenge, 'code_challenge_method': 's256',
              'scope': 'email', 'state': state}
    if oidc:
        fields.update(scope='openid email', nonce=secrets.token_urlsafe(24))
    query = urllib.parse.urlencode(fields)
    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(BASE + '/auth/v1/oauth/authorize?' + query, headers={'apikey': api.public})
    try:
        opener.open(req, timeout=15)
        raise AssertionError('authorize did not redirect to the consent host')
    except urllib.error.HTTPError as exc:
        check(exc.code in (302, 303), f'authorize: unexpected HTTP {exc.code}')
        location = exc.headers['Location']
    authorization_id = urllib.parse.parse_qs(urllib.parse.urlparse(location).query)['authorization_id'][0]
    _, details = api.request(f'/auth/v1/oauth/authorizations/{authorization_id}', token=user_token)
    check(isinstance(details, dict), 'consent details missing')
    approved = details
    if 'redirect_url' not in approved:
        check(details.get('client', {}).get('id') == client_id, 'consent details mismatch')
        _, approved = api.request(f'/auth/v1/oauth/authorizations/{authorization_id}/consent', token=user_token,
                                  method='POST', data={'action': 'approve'}, allowed=(200, 201))
    callback = urllib.parse.urlsplit(approved['redirect_url'])
    check(callback._replace(query='').geturl() == REDIRECT, 'consent returned an unexpected callback')
    params = urllib.parse.parse_qs(callback.query)
    check(params.get('state') == [state], 'consent did not preserve OAuth state')
    status, session = exchange_token(api, grant_type='authorization_code', code=params['code'][0],
                                     redirect_uri=REDIRECT, client_id=client_id, code_verifier=verifier)
    check(status == 200 and session.get('access_token') and session.get('refresh_token'), 'native code exchange failed')
    c = claims(session['access_token'])
    check(c.get('client_id') == client_id and c.get('session_id') and c.get('role') == 'authenticated', 'OAuth token lacks client/session binding')
    if oidc:
        id_token = session.get('id_token')
        check(id_token and jwt_part(id_token, 0).get('alg') == 'ES256', 'native OAuth did not issue an ES256 ID token')
        identity = claims(id_token)
        check(identity.get('nonce') == fields['nonce'] and identity.get('sub') == c['sub'] and
              identity.get('aud') in (client_id, [client_id]), 'native ID token does not match the client and nonce')
    return session


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm-disposable', action='store_true', required=True)
    parser.add_argument('--registry-boundary-only', action='store_true',
                        help='Check native Auth and the Registry Data API without starting MCP')
    parser.add_argument('--browser', action='store_true',
                        help='Revoke through the production Identity build running on loopback port 3000')
    parser.add_argument('--sdk', action='store_true',
                        help='Include the official MCP client and ES256/OIDC acceptance checks')
    args = parser.parse_args()
    if args.registry_boundary_only and (args.browser or args.sdk):
        parser.error('--browser and --sdk require the full MCP test')
    api = ReadAPI(*local_keys(), True)
    run = uuid.uuid4().hex
    _, _, owner = api.user('oauth-owner')
    editor_id, editor_email, editor_session = api.user_session('oauth-editor')
    editor = editor_session['access_token']
    w = api.rpc('workspace_create', owner, {'p_name': 'OAuth ' + run, 'p_slug': 'oauth-' + run})['id']
    api.rpc('template_upsert', owner, {'p_workspace_id': w, 'p_kind': 'object', 'p_type': 'asset', 'p_fields': []})
    seed = api.rpc('entity_create', owner, {'p_workspace_id': w, 'p_input': {'kind': 'object', 'type': 'asset', 'title': 'OAuth seed ' + run}})
    invite = api.rpc('member_invite', owner, {'p_workspace_id': w, 'p_email': editor_email, 'p_role': 'editor'})
    api.rpc('member_accept_invitation', editor, {'p_token': invite['token']})
    client_name = 'MCP test client ' + run
    _, client = api.request('/auth/v1/admin/oauth/clients', admin=True, method='POST', allowed=(200, 201),
                            data={'client_name': client_name, 'redirect_uris': [REDIRECT], 'client_type': 'public'})
    client_id = client['client_id']
    session = authorize_client(api, editor, client_id, oidc=args.sdk)
    token = session['access_token']
    id_token = session.get('id_token')
    check(claims(token).get('aud') == 'authenticated', 'OAuth without a workspace grant received MCP audience')
    check(claims(editor).get('aud') == 'authenticated', 'direct session audience changed')
    print('PASS: real authorization code + PKCE flow issued a client- and session-bound access token')

    check(api.rpc('registry_direct_session', editor, {}) is True, 'direct session was rejected')
    check(api.rpc('registry_direct_session', token, {}) is False, 'OAuth session was accepted as direct')
    path = f'/rest/v1/entity?id=eq.{seed["id"]}&select=id'
    _, direct_rows = api.request(path, token=editor)
    _, delegated_rows = api.request(path, token=token)
    check(direct_rows == [{'id': seed['id']}], 'the direct member could not read the fixture')
    check(delegated_rows == [], 'the delegated token could read a direct Registry row')
    print('PASS: the same member passes the Registry session gate and table RLS only with direct Auth')
    if args.registry_boundary_only:
        grants_path = '/auth/v1/user/oauth/grants'
        _, consents = api.request(grants_path, token=editor)
        check(any(grant['client']['id'] == client_id for grant in consents),
              'native consent was missing after approval')
        query = urllib.parse.urlencode({'client_id': client_id})
        api.request(f'{grants_path}?{query}', token=editor, method='DELETE', allowed=(204,))
        _, remaining = api.request(grants_path, token=editor)
        check(all(grant['client']['id'] != client_id for grant in remaining),
              'revoked client remains authorized')
        check(api.rpc('registry_direct_session', editor, {}) is True,
              'revoking an app affected the direct session')
        print('PASS: native consent is removed for the client while the direct session stays active')
        return

    metadata_path = '/.well-known/oauth-protected-resource'
    headers = {'Host': urllib.parse.urlsplit(BASE).netloc}
    request = urllib.request.Request(ADAPTER_URL + metadata_path, headers=headers)
    with urllib.request.urlopen(request, timeout=15) as response:
        metadata = json.load(response)
    check(metadata.get('resource') == RESOURCE and metadata.get('authorization_servers') == [BASE + '/auth/v1'],
          'public OAuth discovery advertises a different resource or issuer')
    request = urllib.request.Request(ADAPTER_URL, method='POST', headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=15):
            raise AssertionError('MCP accepted a request without a bearer token')
    except urllib.error.HTTPError as error:
        with error:
            check(error.code == 401 and error.headers.get('WWW-Authenticate') ==
                  f'Bearer resource_metadata="{RESOURCE}{metadata_path}"',
                  'MCP challenge did not link to OAuth discovery')
    print('PASS: protected-resource discovery and challenge advertise the canonical MCP URL')

    api.rpc('entity_search', token, {'p_workspace_id': w, 'p_query': {}}, allowed=(400, 401, 403, 404))
    api.mcp(token, 'tools/list', expected=(401,))
    api.rpc('oauth_grant_issue', token, {'p_workspace_id': w, 'p_client_id': client_id, 'p_operations': ['get_entity'],
                                         'p_expires_at': '2099-01-01T00:00:00Z'}, allowed=(400, 401, 403))
    print('PASS: OAuth identity alone gets no Registry data, no MCP tools and cannot grant itself access')

    expires = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    grant_args = {'p_workspace_id': w, 'p_client_id': client_id,
                  'p_operations': ['search_entities', 'get_entity', 'create_entity', 'get_context'],
                  'p_expires_at': expires}
    if args.sdk:
        grant_args['p_operations'].append('resource_predicates')
    grant = api.rpc('oauth_grant_issue', editor, grant_args)
    check(grant['client_id'] == client_id and grant['user_id'] == editor_id, 'grant not bound to member and client')
    api.mcp(token, 'tools/list', expected=(401,))
    for name, rpc_args in [
        ('mcp_oauth_session', {}),
        ('mcp_oauth_dispatch', {'p_request_id': str(uuid.uuid4()), 'p_operation': 'get_entity',
                               'p_args': {'id': seed['id']}, 'p_workspace_id': w}),
    ]:
        check(api.rpc(name, token, rpc_args) == {'ok': False, 'code': 'UNAUTHENTICATED'},
              name + ': accepted a native token issued for the generic audience')
    status, session = exchange_token(api, grant_type='refresh_token', client_id=client_id,
                                     refresh_token=session['refresh_token'])
    check(status == 200 and claims(session['access_token']).get('aud') == RESOURCE,
          'native refresh did not issue the resource audience')
    token = session['access_token']
    check(api.rpc('registry_direct_session', token, {}) is False, 'delegated grant changed the direct-only gate')
    if args.sdk:
        check(jwt_part(token, 0).get('alg') == 'ES256', 'resource access token is not asymmetrically signed')
        subprocess.run(['node', str(SDK_ACCEPTANCE)], input=json.dumps({
            'accessToken': token,
            'idToken': id_token,
            'entityId': seed['id'],
        }), text=True, check=True, timeout=30)

    listed = api.mcp(token, 'tools/list')
    check(any(t['name'] == 'get_entity' for t in listed['result']['tools']), 'tool catalog unavailable to granted client')

    def call(name, arguments, code=None):
        envelope = api.mcp(token, 'tools/call', {'name': name, 'arguments': arguments})['result']
        if code:
            check(envelope.get('isError') and json.loads(envelope['content'][0]['text'])['code'] == code, name + ': expected ' + code)
            return None
        check(not envelope.get('isError'), name + ': failed')
        return envelope['structuredContent']

    found = call('search_entities', {'q': 'OAuth seed ' + run})
    check(any(item['id'] == seed['id'] for item in found['items']), 'granted search missed the seed entity')
    check(call('get_entity', {'id': seed['id']})['entity']['title'] == 'OAuth seed ' + run, 'granted read failed')
    created = call('create_entity', {'kind': 'object', 'type': 'asset', 'title': 'Created via OAuth ' + run})['entity']
    call('archive_entity', {'id': created['id'], 'expectedVersion': created['version']}, code='FORBIDDEN')
    print('PASS: generic audience denied at MCP and both RPCs; the refreshed resource token has scoped access')

    _, rows = api.request(f'/rest/v1/audit_log?workspace_id=eq.{w}&actor_id=eq.{grant["id"]}&select=action,outcome,effective_user_id,metadata', token=owner)
    actions = {(r['action'], r['outcome']) for r in rows}
    check(('entity.create', 'success') in actions and ('mcp.get_entity', 'success') in actions and ('mcp.archive_entity', 'failure') in actions,
          'grant-attributed audit incomplete')
    check(all(r['effective_user_id'] == editor_id and r['metadata'].get('oauthClientId') == client_id for r in rows), 'audit attribution wrong')
    _, entity = api.request(f'/rest/v1/entity?id=eq.{created["id"]}&select=created_by,title', token=owner)
    check(entity == [{'created_by': editor_id, 'title': 'Created via OAuth ' + run}], 'persisted entity mismatch')
    print('PASS: Data API confirms persisted row and audit attributed to member, grant and client')

    member = {'p_workspace_id': w, 'p_user_id': editor_id}
    api.rpc('member_update_role', owner, {**member, 'p_role': 'viewer'})
    effective = {'search_entities', 'get_entity', 'get_context'}
    if args.sdk:
        effective.add('resource_predicates')
    session_context = api.rpc('mcp_oauth_session', token, {})
    check(set(session_context['workspaces'][0]['operations']) == effective,
          'direct OAuth discovery retained writes after role downgrade')
    check(set(call('get_context', {})['allowedTools']) == effective - {'resource_predicates'},
          'MCP context announced capabilities outside the current grant')
    mutation = {'kind': 'object', 'type': 'asset', 'title': 'Denied after downgrade ' + run}
    call('create_entity', mutation, code='FORBIDDEN')
    denied = api.rpc('mcp_oauth_dispatch', token, {'p_request_id': str(uuid.uuid4()), 'p_operation': 'create_entity',
                                                   'p_args': mutation, 'p_workspace_id': w})
    check(denied.get('code') == 'FORBIDDEN', 'direct OAuth dispatcher allowed a write after role downgrade')
    check(call('get_entity', {'id': seed['id']})['entity']['id'] == seed['id'], 'viewer lost granted read')
    api.rpc('member_update_role', owner, {**member, 'p_role': 'editor'})
    print('PASS: the original OAuth JWT reflects a live role downgrade at both HTTP boundaries')

    api.rpc('oauth_grant_revoke', owner, {'p_workspace_id': w, 'p_grant_id': grant['id']})
    api.mcp(token, 'tools/list', expected=(403,))
    print('PASS: admin revocation takes effect on the next MCP request')

    # Restore the workspace grant so it cannot mask a failed native revocation.
    api.rpc('oauth_grant_issue', editor, grant_args)
    status, refreshed = exchange_token(api, grant_type='refresh_token', client_id=client_id,
                                       refresh_token=session['refresh_token'])
    check(status == 200 and refreshed.get('access_token') and refreshed.get('refresh_token'),
          'native refresh failed before consent withdrawal')
    token = refreshed['access_token']
    check(claims(token).get('aud') == RESOURCE, 'native refresh lost the MCP audience')
    check(call('get_entity', {'id': seed['id']})['entity']['id'] == seed['id'],
          'refreshed token did not have MCP access before consent withdrawal')

    # Use the user's own direct session for the production helper or browser form.
    # Pass test credentials over standard input.
    script = IDENTITY_BROWSER_REVOKE if args.browser else IDENTITY_REVOKE
    started = time.monotonic()
    subprocess.run(['node', str(script)], input=json.dumps({
        'publishableKey': api.public,
        'clientId': client_id,
        'clientName': client_name,
        'accessToken': editor,
        'refreshToken': editor_session['refresh_token'],
    }), text=True, check=True, timeout=60 if args.browser else 20)
    api.mcp(token, 'tools/call', {'name': 'get_entity', 'arguments': {'id': seed['id']}}, expected=(401,))
    mcp_elapsed = time.monotonic() - started
    check(time.time() < claims(token)['exp'], 'the MCP denial was observed after natural token expiry')
    api.mcp(token, 'tools/list', expected=(401,))

    status, rejected = exchange_token(api, grant_type='refresh_token', client_id=client_id,
                                      refresh_token=refreshed['refresh_token'])
    check(status == 400 and not rejected.get('access_token') and
          (rejected.get('error') == 'invalid_grant' or rejected.get('error_code') == 'refresh_token_not_found'),
          'withdrawn consent did not yield a native refresh-token denial')
    _, rows = api.request(path, token=editor)
    check(rows == [{'id': seed['id']}], 'consent withdrawal broke the direct Registry session')
    source = 'Identity browser flow' if args.browser else 'Identity helper'
    print(f'PASS: first MCP call denied before JWT expiry ({mcp_elapsed:.3f}s including {source}); '
          'native refresh denied and direct Registry access preserved')


if __name__ == '__main__':
    main()
