#!/usr/bin/env python3
"""Verify the rolling OAuth grant limit under two overlapping operations."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
import selectors
import subprocess
import time
from uuid import UUID, uuid4

from local_adapter import local_adapter
from mcp_read_smoke import ReadAPI
from oauth_mcp import REDIRECT, authorize_client, claims, exchange_token
from smoke import check, database_scalar, local_keys


@contextmanager
def first_request(container, token, payload):
    """Keep the first operation's transaction open while the HTTP client calls the same grant."""
    token_claims = claims(token)
    identity = {key: token_claims[key] for key in ('sub', 'client_id', 'session_id', 'iss', 'aud', 'role')}
    # Only synthetic fixture UUIDs and claims from local Auth enter this SQL transaction.
    identity_literal = json.dumps(identity).replace("'", "''")
    input_literal = json.dumps(payload['p_args']).replace("'", "''")
    request_id = UUID(payload['p_request_id'])
    workspace = UUID(payload['p_workspace_id'])
    sql = f"""
begin;
set local role authenticated;
set local request.jwt.claims='{identity_literal}';
select jsonb_build_object('pid',pg_backend_pid(),'decision',
 public.mcp_oauth_dispatch('{request_id}','get_entity','{input_literal}','{workspace}'));
"""
    with subprocess.Popen(
        ['docker', 'exec', '-i', container, 'psql', '-XAtq', '-U', 'postgres', '-v', 'ON_ERROR_STOP=1'],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
    ) as worker:
        try:
            worker.stdin.write(sql)
            worker.stdin.flush()
            with selectors.DefaultSelector() as ready:
                ready.register(worker.stdout, selectors.EVENT_READ)
                check(ready.select(timeout=10), 'First OAuth request did not reach its transaction boundary')
            output = worker.stdout.readline()
            check(output, 'First OAuth request terminated before returning a result')
            opened = json.loads(output)
            check(opened['decision'].get('ok') is True, 'The last available slot was denied to the first request')
            yield int(opened['pid'])
            worker.stdin.write('commit;\n\\q\n')
            worker.stdin.flush()
            check(worker.wait(timeout=10) == 0, 'First OAuth request did not commit')
        finally:
            if worker.poll() is None:
                worker.terminate()
                worker.wait(timeout=10)


def run_limit(api, container):
    member, _, direct = api.user('oauth-limit')
    workspace = api.rpc('workspace_create', direct, {
        'p_name': 'OAuth quota', 'p_slug': 'oauth-quota-' + uuid4().hex,
    })['id']
    api.rpc('template_upsert', direct, {
        'p_workspace_id': workspace, 'p_kind': 'object', 'p_type': 'asset', 'p_fields': [],
    })
    entity = api.rpc('entity_create', direct, {
        'p_workspace_id': workspace, 'p_input': {'kind': 'object', 'type': 'asset', 'title': 'Quota fixture'},
    })['id']
    _, client = api.request('/auth/v1/admin/oauth/clients', method='POST', admin=True, allowed=(200, 201),
                            data={'client_name': 'Quota fixture', 'redirect_uris': [REDIRECT], 'client_type': 'public'})
    client_id = client['client_id']
    session = authorize_client(api, direct, client_id)
    grant = api.rpc('oauth_grant_issue', direct, {
        'p_workspace_id': workspace, 'p_client_id': client_id, 'p_operations': ['get_entity'],
        'p_expires_at': (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
    })
    status, refreshed = exchange_token(api, grant_type='refresh_token', client_id=client_id,
                                       refresh_token=session['refresh_token'])
    check(status == 200 and refreshed.get('access_token'), 'Native OAuth refresh failed')
    token = refreshed['access_token']
    grant_id = UUID(grant['id'])
    first_id, second_id = str(uuid4()), str(uuid4())
    first = {'p_request_id': first_id, 'p_workspace_id': workspace, 'p_operation': 'get_entity', 'p_args': {'id': entity}}
    second = {**first, 'p_request_id': second_id}

    with local_adapter('mcp', api.public, api.service):
        database_scalar(container, f"""
insert into private.oauth_request(grant_id,request_id,at,completed_at)
 select '{grant_id}',gen_random_uuid(),statement_timestamp(),statement_timestamp()
 from generate_series(1,59)
""")
        with ThreadPoolExecutor(max_workers=1) as requests:
            with first_request(container, token, first) as pid:
                pending = requests.submit(api.rpc, 'mcp_oauth_dispatch', token, second)
                deadline = time.monotonic() + 8
                while not pending.done():
                    if database_scalar(container, f"""
select exists(select 1 from pg_catalog.pg_stat_activity a
 where {pid}=any(pg_catalog.pg_blocking_pids(a.pid)))
""") == 't':
                        break
                    check(time.monotonic() < deadline, 'Concurrent OAuth request did not reach the database')
                    time.sleep(0.05)
            decision = pending.result(timeout=15)
        observed = 'admitted' if decision.get('ok') else decision.get('code')
        check(decision == {'ok': False, 'code': 'RATE_LIMITED'},
              f'Overlapping requests did not respect the final grant slot: {observed}')
        check(database_scalar(container, f"select count(*) from private.oauth_request where grant_id='{grant_id}'") == '60',
              'The rate window contains an unexpected number of admitted requests')

        tool = {'name': 'get_entity', 'arguments': {'id': entity}}
        result = api.mcp(token, 'tools/call', tool)['result']
        check(result.get('isError') and json.loads(result['content'][0]['text']).get('code') == 'RATE_LIMITED',
              'MCP did not honor the same saturated grant')

        _, audit = api.request(
            f'/rest/v1/audit_log?request_id=in.({first_id},{second_id})&select=request_id,action,outcome,actor_id,effective_user_id,metadata',
            token=direct,
        )
        decisions = {(row['request_id'], row['action'], row['outcome']) for row in audit}
        check(len(audit) == 2 and decisions == {
            (first_id, 'mcp.get_entity', 'success'), (second_id, 'mcp.rate_limit', 'failure'),
        }, 'Overlapping admissions did not produce distinct success and limit audit events')
        check(all(row['actor_id'] == str(grant_id) and row['effective_user_id'] == member
                  and row['metadata']['oauthClientId'] == client_id for row in audit), 'Quota audit attribution was lost')
        database_scalar(container, f"update private.oauth_request set at=clock_timestamp()-interval '61 seconds' where grant_id='{grant_id}'")
        result = api.mcp(token, 'tools/call', tool)['result']
        check(not result.get('isError') and result['structuredContent']['entity']['id'] == entity,
              'The grant did not admit fresh operations after its rolling window')
        database_scalar(container, f"""
insert into private.oauth_discovery_window(user_id,client_id,admitted_at)
 values('{UUID(member)}','{UUID(client_id)}',array_fill(statement_timestamp(),array[59]))
""")
        check(api.rpc('mcp_oauth_session', token, {}).get('ok') is True,
              'Direct discovery did not admit the last slot')
        check(api.mcp(token, 'tools/list', expected=(429,)).get('error') == 'RATE_LIMITED',
              'MCP catalog did not honor the same discovery window')
        check(api.rpc('mcp_oauth_session', token, {}) == {'ok': False, 'code': 'RATE_LIMITED'},
              'Direct discovery exceeded the shared budget')
        result = api.mcp(token, 'tools/call', tool)['result']
        check(not result.get('isError') and result['structuredContent']['entity']['id'] == entity,
              'Discovery saturation affected an authorized tool call')
        database_scalar(container, f"""
update private.oauth_discovery_window set admitted_at=array_fill(clock_timestamp()-interval '61 seconds',array[60])
 where user_id='{UUID(member)}' and client_id='{UUID(client_id)}'
""")
        check('result' in api.mcp(token, 'tools/list'), 'Discovery did not reopen after its window elapsed')
    print('PASS: overlapping operations share the last grant slot, MCP honors the limit, audit is attributed and capacity returns')
    print('PASS: discovery shares a window across HTTP boundaries and operation capacity stays available')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm-disposable', action='store_true', required=True)
    parser.parse_args()
    run_limit(ReadAPI(*local_keys(), True), 'supabase_db_entitygraph-local')


if __name__ == '__main__':
    main()
