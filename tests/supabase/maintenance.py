#!/usr/bin/env python3
"""Exercise backend containment on a running disposable local Supabase stack."""
import argparse
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from local_adapter import ADAPTER_URL, local_adapter
from mcp_read_smoke import ReadAPI
from oauth_mcp import REDIRECT, authorize_client, exchange_token
from smoke import check, database_scalar, local_keys


def export_status(export_id, direct):
    request = Request(f'{ADAPTER_URL}/{export_id}', headers={'Authorization': 'Bearer ' + direct})
    try:
        with urlopen(request, timeout=20) as response:
            return response.status
    except HTTPError as error:
        with error:
            return error.code


def run_maintenance(api, container):
    def admin(sql):
        return database_scalar(container, sql)

    def set_maintenance(enabled):
        literal = 'true' if enabled else 'false'
        check(admin(f'select private.set_application_maintenance({literal})') == ('t' if enabled else 'f'),
              'Administrative maintenance change did not persist')

    check(admin('select enabled from private.application_maintenance') == 'f',
          'Disposable stack should start with maintenance off')
    for role in ('anon', 'authenticated', 'service_role'):
        check(admin(f"select has_function_privilege('{role}','private.set_application_maintenance(boolean)','EXECUTE')") == 'f',
              f'{role} can change maintenance state')
    audit_count = int(admin('select count(*) from private.application_maintenance_events'))
    user, _, direct = api.user('maintenance-owner')
    workspace = api.rpc('workspace_create', direct, {'p_name': 'Maintenance drill', 'p_slug': 'maintenance-' + uuid4().hex})['id']
    api.rpc('template_upsert', direct, {'p_workspace_id': workspace, 'p_kind': 'object', 'p_type': 'asset', 'p_fields': []})
    mutation = {'p_workspace_id': workspace, 'p_input': {'kind': 'object', 'type': 'asset', 'title': 'Maintenance sentinel'}}
    seed = api.rpc('entity_create', direct, mutation)
    rows = f'/rest/v1/entity?workspace_id=eq.{workspace}&select=id'
    export = api.rpc('export_create', direct, {'p_workspace_id': workspace})['exportId']
    opaque = api.rpc('token_issue', direct, {'p_workspace_id': workspace, 'p_user_id': user,
                                            'p_label': 'Maintenance drill', 'p_scopes': ['read']})['token']
    _, client = api.request('/auth/v1/admin/oauth/clients', method='POST', admin=True, allowed=(200, 201),
                            data={'client_name': 'Maintenance drill', 'redirect_uris': [REDIRECT], 'client_type': 'public'})
    client_id = client['client_id']
    session = authorize_client(api, direct, client_id)
    api.rpc('oauth_grant_issue', direct, {'p_workspace_id': workspace, 'p_client_id': client_id,
                                          'p_operations': ['get_entity'],
                                          'p_expires_at': (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()})
    status, issued = exchange_token(api, grant_type='refresh_token', client_id=client_id,
                                    refresh_token=session['refresh_token'])
    check(status == 200 and issued.get('access_token'), 'Native OAuth refresh failed')
    delegated = issued['access_token']

    try:
        with local_adapter('mcp', api.public, api.service):
            check(api.request(rows, token=direct)[1] == [{'id': seed['id']}], 'Data API baseline read failed')
            for token in (opaque, delegated):
                api.mcp(token, 'tools/list')
            set_maintenance(True)
            set_maintenance(True)
            for token in (None, direct):
                _, failure = api.request(rows, token=token, allowed=(503,))
                check(failure.get('code') == 'PT503', 'Data API did not return the maintenance error')
            api.rpc('entity_create', direct, mutation, allowed=(503,))
            for token in (opaque, delegated):
                api.mcp(token, 'tools/list', expected=(503,))
            check(api.request('/auth/v1/user', token=direct)[1]['id'] == user, 'Auth recovery access stopped')
        with local_adapter('export', api.public, api.service):
            check(export_status(export, direct) == 503, 'Existing Export remained available in maintenance')
            set_maintenance(False)
            check(export_status(export, direct) == 200, 'Export did not reopen')
    finally:
        set_maintenance(False)

    check(int(admin('select count(*) from private.application_maintenance_events')) == audit_count + 2,
          'Maintenance did not audit exactly the two state changes')
    check(api.request(rows, token=direct)[1] == [{'id': seed['id']}], 'Blocked mutation changed data or Registry did not reopen')
    with local_adapter('mcp', api.public, api.service):
        for token in (opaque, delegated):
            api.mcp(token, 'tools/list')
    print('PASS: Data API and both MCP credentials closed, Auth stayed available, Export recovered, no blocked write committed, two transitions audited')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm-disposable', action='store_true', required=True)
    parser.parse_args()
    run_maintenance(ReadAPI(*local_keys(), True), 'supabase_db_entitygraph-local')


if __name__ == '__main__':
    main()
