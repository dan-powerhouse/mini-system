#!/usr/bin/env python3
"""Rebuild a disposable Supabase stack and verify restored Registry, Auth and Storage."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
from tempfile import TemporaryDirectory
import time
from urllib.error import HTTPError
from urllib.request import Request, build_opener
from uuid import uuid4

from exchange_workflows import import_form, package
from local_adapter import ADAPTER_URL, local_adapter
from mcp_read_smoke import ReadAPI
from oauth_mcp import NoRedirect, REDIRECT, authorize_client
from smoke import BASE, check, database_scalar, local_keys


SUPABASE = Path(__file__).resolve().parents[2] / 'supabase'
AUTH_TABLES = ('auth.users', 'auth.identities', 'auth.oauth_clients', 'auth.oauth_consents')
# The rebuilt project issues its own signing material and opaque credentials.
EXCLUDED_DATA = ('private.search_cursor_key', 'private.api_token', 'private.api_rate_bucket',
                 'private.application_maintenance', 'private.oauth_discovery_window')
CURSOR_FINGERPRINT = "select encode(extensions.digest(secret,'sha256'),'hex') from private.search_cursor_key"
BUCKET = 'registry-exchange'


@contextmanager
def cli_stack(directory):
    # The fixed test URL can only belong to the stack created by this run.
    with socket.socket() as port:
        port.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        port.bind(('0.0.0.0', 54321))
    stack = f'mini-recovery-{uuid4().hex[:12]}'
    project = directory / 'supabase'
    shutil.copytree(SUPABASE / 'migrations', project / 'migrations')
    shutil.copyfile(SUPABASE / 'seed.sql', project / 'seed.sql')
    text = (SUPABASE / 'config.toml').read_text()
    text, matches = re.subn(r'^project_id = "[^"]+"$', f'project_id = "{stack}"', text, flags=re.MULTILINE)
    check(matches == 1, 'Unable to isolate the disposable project ID')
    (project / 'config.toml').write_text(text)
    try:
        # Supabase startup and status print test keys. Keep their output out of CI logs.
        subprocess.run([
            'supabase', 'start', '-x',
            'studio,edge-runtime,logflare,vector,supavisor,postgres-meta,realtime,imgproxy',
        ], cwd=directory, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        yield ReadAPI(*local_keys(directory), True), f'supabase_db_{stack}'
    finally:
        subprocess.run(['supabase', 'stop', '--project-id', stack, '--no-backup'], cwd=directory, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, check=True)


def snapshot_database(container, archive):
    tables = ('public.*', 'private.*', *AUTH_TABLES)
    with archive.open('xb') as target:
        subprocess.run(
            ['docker', 'exec', container, 'pg_dump', '-U', 'postgres', '-d', 'postgres', '-Fc', '--data-only',
             '--strict-names', *(f'--table={table}' for table in tables),
             *(f'--exclude-table-data={table}' for table in EXCLUDED_DATA)],
            stdout=target, stderr=subprocess.DEVNULL, check=True,
        )


def restore_database(container, archive):
    # postgres is not a superuser on Supabase, so pg_restore --disable-triggers is not available.
    # Replay the data as SQL with session_replication_role=replica, as Supabase documents for restores.
    with archive.open('rb') as source:
        result = subprocess.run(
            ['docker', 'exec', '-i', container, 'sh', '-c',
             'pg_restore --data-only -f /tmp/restore.sql && '
             'psql -X -q -U postgres -d postgres -v ON_ERROR_STOP=1 --single-transaction '
             '-c "SET session_replication_role = replica" -f /tmp/restore.sql'],
            stdin=source, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
        )
    if result.returncode:
        raise SystemExit(f'database restore failed:\n{result.stderr[-2000:]}')


def binary_request(url, *, method='GET', headers=None, body=None):
    try:
        request = Request(url, data=body, method=method, headers=headers or {})
        with build_opener(NoRedirect()).open(request, timeout=20) as response:
            return response.status, response.read()
    except HTTPError as error:
        with error:
            return error.code, b''


def app_user(api, label):
    email = f'{label}-{uuid4().hex}@example.invalid'
    password = secrets.token_urlsafe(24)
    _, user = api.request('/auth/v1/admin/users', method='POST', admin=True, allowed=(200, 201),
                          data={'email': email, 'password': password, 'email_confirm': True})
    return user['id'], email, password


def sign_in(api, fixture):
    user_id, email, password = fixture
    _, session = api.request('/auth/v1/token?grant_type=password', method='POST',
                             data={'email': email, 'password': password})
    check(session['user']['id'] == user_id, 'Auth identity changed after sign-in')
    return session['access_token']


def get_entity_over_mcp(api, token, entity_id):
    result = api.mcp(token, 'tools/call', {'name': 'get_entity', 'arguments': {'id': entity_id}})['result']
    check(not result.get('isError') and result['structuredContent']['entity']['id'] == entity_id,
          'MCP could not read the recovery fixture')


def run_recovery(directory, stack_factory=cli_stack):
    started = time.monotonic()
    archive = directory / 'database.dump'
    object_backup = directory / 'registry.zip'
    with stack_factory(directory / 'source') as (api, source_db):
        owner = app_user(api, 'recovery-owner')
        outsider = app_user(api, 'recovery-outsider')
        direct = sign_in(api, owner)
        workspace = api.rpc('workspace_create', direct, {'p_name': 'Recovery drill', 'p_slug': 'recovery-' + uuid4().hex})['id']
        api.rpc('template_upsert', direct, {'p_workspace_id': workspace, 'p_kind': 'object',
                                            'p_type': 'asset', 'p_fields': []})
        entity = api.rpc('entity_create', direct, {'p_workspace_id': workspace, 'p_input': {
            'kind': 'object', 'type': 'asset', 'title': 'Before the backup',
        }})
        imported = str(uuid4())
        headers, body = import_form(workspace, package(imported, workspace))
        with local_adapter('import', api.public, api.service):
            status, response = binary_request(
                ADAPTER_URL, method='POST', body=body, headers={**headers, 'Authorization': 'Bearer ' + direct},
            )
        check(status == 201, f'Unable to stage the source import (HTTP {status})')
        upload = json.loads(response)
        preview = api.rpc('import_preview', direct, {'p_workspace_id': workspace, 'p_upload_id': upload['uploadId']})
        check(preview['validRows'] == 1 and preview['errors'] == [], 'Source import preview is invalid')
        object_path = f'{BUCKET}/{workspace}/{owner[0]}/{upload["uploadId"]}.zip'
        download = f'{BASE}/storage/v1/object/authenticated/{object_path}'
        admin = {'Authorization': 'Bearer ' + api.service, 'apikey': api.service}
        status, raw = binary_request(download, headers=admin)
        object_digest = sha256(raw).hexdigest()
        check(status == 200 and object_digest == upload['sha256'], 'Source Storage bytes do not match the import')
        object_backup.write_bytes(raw)

        _, client = api.request('/auth/v1/admin/oauth/clients', admin=True, method='POST', allowed=(200, 201),
                                data={'client_name': 'Recovery drill', 'redirect_uris': [REDIRECT], 'client_type': 'public'})
        client_id = client['client_id']
        authorize_client(api, direct, client_id)
        grant = api.rpc('oauth_grant_issue', direct, {'p_workspace_id': workspace, 'p_client_id': client_id,
                                                      'p_operations': ['get_entity'],
                                                      'p_expires_at': (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()})
        old_opaque = api.rpc('token_issue', direct, {'p_workspace_id': workspace, 'p_user_id': owner[0],
                                                     'p_label': 'Source only', 'p_scopes': ['read']})['token']
        with local_adapter('mcp', api.public, api.service):
            get_entity_over_mcp(api, old_opaque, entity['id'])
        source_cursor = database_scalar(source_db, CURSOR_FINGERPRINT)
        check(database_scalar(source_db, 'select private.set_application_maintenance(true)') == 't',
              'Restore fixture did not enter maintenance before the snapshot')
        snapshot_database(source_db, archive)
        database_digest = digest(archive)
    print('PASS: captured application/Auth rows and private Storage bytes from the source stack', flush=True)

    restore_started = time.monotonic()
    with stack_factory(directory / 'destination') as (api, destination_db):
        check(destination_db != source_db, 'Restore must use a distinct database container')
        clean = 'select not exists(select from auth.users) and not exists(select from public.workspace)'
        check(database_scalar(destination_db, clean) == 't', 'Restore destination already has application data')
        admin = {'Authorization': 'Bearer ' + api.service, 'apikey': api.service}
        check(binary_request(download, headers=admin)[0] in (400, 404), 'Storage destination already has the fixture')
        destination_cursor = database_scalar(destination_db, CURSOR_FINGERPRINT)
        check(len(source_cursor) == len(destination_cursor) == 64 and destination_cursor != source_cursor,
              'Destination cursor signing key was not independently generated')
        verify_backup(archive, database_digest)
        verify_backup(object_backup, object_digest)
        restore_database(destination_db, archive)
        check(database_scalar(destination_db, CURSOR_FINGERPRINT) == destination_cursor,
              'The database restore changed the destination cursor signing key')
        check(database_scalar(destination_db, 'select enabled from private.application_maintenance') == 'f',
              'The isolated destination inherited the source maintenance flag')
        check(database_scalar(destination_db,
                              'select enabled from private.application_maintenance_events order by id desc limit 1') == 't',
              'The source maintenance event was not restored')
        check(database_scalar(destination_db, 'select count(*) from auth.sessions') == '0', 'Source sessions were copied')
        status, _ = binary_request(f'{BASE}/storage/v1/object/{object_path}', method='POST',
                                    headers={**admin, 'Content-Type': 'application/zip'},
                                    body=object_backup.read_bytes())
        check(status in (200, 201), f'Unable to restore private Storage object (HTTP {status})')
        status, restored = binary_request(download, headers=admin)
        check(status == 200 and sha256(restored).hexdigest() == object_digest, 'Restored Storage digest does not match')
        print('PASS: rebuilt the destination from migrations and restored the database and exact Storage bytes', flush=True)

        direct = sign_in(api, owner)
        denied_user = sign_in(api, outsider)
        rows = f'/rest/v1/entity?workspace_id=eq.{workspace}&select=id,title'
        check(api.request(rows, token=direct)[1] == [{'id': entity['id'], 'title': entity['title']}],
              'Registry record not restored')
        check(api.request(rows, token=denied_user)[1] == [], 'Outsider can read restored Registry data')
        for token in (direct, denied_user):
            status, _ = binary_request(download, headers={'Authorization': 'Bearer ' + token, 'apikey': api.public})
            check(status in (400, 401, 403, 404), 'Storage privacy did not survive the restore')
        _, before = api.request(f'/rest/v1/audit_log?target_id=eq.{entity["id"]}&select=action,outcome', token=direct)
        check({'action': 'entity.create', 'outcome': 'success'} in before, 'Source audit history not restored')
        result = api.rpc('import_commit', direct, {'p_workspace_id': workspace, 'p_preview_id': preview['previewId']})
        check(result == {'entitiesCreated': 1, 'relationsCreated': 0}, 'Restored import could not resume')
        check({row['id'] for row in api.request(rows, token=direct)[1]} == {entity['id'], imported},
              'Resumed import did not persist the expected entity')
        print('PASS: fresh Auth sessions, Registry RLS, audit history and the pending import verified', flush=True)

        _, grants = api.request('/auth/v1/user/oauth/grants', token=direct)
        check(any(row['client']['id'] == client_id for row in grants), 'Native consent was not restored')
        check(any(row['id'] == grant['id'] for row in api.rpc('oauth_grant_list', direct, {'p_workspace_id': workspace})),
              'Workspace application grant was not restored')
        oauth = authorize_client(api, direct, client_id)['access_token']
        check(api.request(rows, token=oauth)[1] == [], 'Restored OAuth client can read direct Registry data')
        with local_adapter('mcp', api.public, api.service):
            api.mcp(old_opaque, 'tools/list', expected=(401,))
            get_entity_over_mcp(api, oauth, imported)
            api.request(f'/auth/v1/user/oauth/grants?client_id={client_id}', token=direct, method='DELETE', allowed=(204,))
            api.mcp(oauth, 'tools/list', expected=(401,))
        print('PASS: fresh OAuth restored MCP access, consent revocation took effect and the old opaque token was refused', flush=True)
        restore_elapsed = time.monotonic() - restore_started
    print(f'PASS: recovery drill finished in {time.monotonic() - started:.1f}s '
          f'({restore_elapsed:.1f}s from destination provisioning to acceptance)', flush=True)


def verify_backup(path, expected):
    check(digest(path) == expected, f'Backup integrity check failed for {path.name}')


def digest(path):
    with path.open('rb') as source:
        return file_digest(source, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm-disposable', action='store_true', required=True)
    parser.parse_args()
    with TemporaryDirectory(prefix='mini-system-recovery-') as workdir:
        run_recovery(Path(workdir))


if __name__ == '__main__':
    main()
