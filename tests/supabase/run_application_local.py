#!/usr/bin/env python3
"""Run all application HTTP groups on an already running disposable local Supabase stack."""
import argparse
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm-disposable', action='store_true', required=True)
    parser.add_argument('--browser', action='store_true', help='Require Chromium revocation through the Identity form')
    parser.add_argument('--sdk', action='store_true', help='Require official MCP SDK and ES256/OIDC acceptance')
    args = parser.parse_args()
    mcp_flags = [flag for flag, enabled in [('--browser', args.browser), ('--sdk', args.sdk)] if enabled]
    directory = Path(__file__).resolve().parent
    failed = []
    for script in ('smoke.py', 'run_mcp_local.py', 'oauth_rate_limit.py', 'exchange_workflows.py', 'maintenance.py'):
        print(f'Running {script}', flush=True)
        flags = mcp_flags if script == 'run_mcp_local.py' else []
        result = subprocess.run(
            [sys.executable, str(directory / script), '--confirm-disposable', *flags],
            cwd=directory.parents[1],
        )
        if result.returncode:
            failed.append(script)
    if failed:
        print('Failed application groups: ' + ', '.join(failed), file=sys.stderr)
    return int(bool(failed))


if __name__ == '__main__':
    sys.exit(main())
