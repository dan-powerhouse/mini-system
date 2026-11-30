#!/usr/bin/env python3
"""Find the Cloudflare account and the Identity's workers.dev origin from the API token.

Reads CLOUDFLARE_API_TOKEN (and optionally CLOUDFLARE_ACCOUNT_ID) from the environment and prints
  CLOUDFLARE_ACCOUNT_ID=<32 hex>
  IDENTITY_ORIGIN=https://<worker>.<subdomain>.workers.dev
Neither value is secret. Errors never include the token or raw API bodies.
"""
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError
from urllib.request import Request, build_opener

try:
    from scripts.configure_mcp_auth import ConfigError, NoRedirect
except ImportError:  # run as python3 scripts/cloudflare_resolve.py
    from configure_mcp_auth import ConfigError, NoRedirect

API = "https://api.cloudflare.com/client/v4"
WRANGLER = Path(__file__).resolve().parents[1] / "apps" / "identity" / "wrangler.jsonc"


def cloudflare(path, token):
    request = Request(f"{API}{path}", headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
    try:
        with build_opener(NoRedirect()).open(request, timeout=30) as response:
            body = json.load(response)
    except HTTPError as error:
        with error:
            hint = " Check that the token is valid and uses the Edit Cloudflare Workers permissions." if error.code in (401, 403) else ""
            raise ConfigError(f"Cloudflare API {path.split('?')[0]} returned HTTP {error.code}.{hint}") from None
    except (OSError, ValueError):
        raise ConfigError(f"Cloudflare API {path.split('?')[0]} did not return a valid response.") from None
    if not isinstance(body, dict) or body.get("success") is not True:
        raise ConfigError(f"Cloudflare API {path.split('?')[0]} reported an error.")
    return body.get("result")


def worker_name():
    text = re.sub(r"^\s*//.*$", "", WRANGLER.read_text(), flags=re.M)
    name = json.loads(text).get("name", "")
    if not re.fullmatch(r"[a-z0-9-]+", name):
        raise ConfigError("apps/identity/wrangler.jsonc has no valid Worker name.")
    return name


def resolve(token, account_id=None):
    if not token or not token.isascii() or any(ch.isspace() or not ch.isprintable() for ch in token):
        raise ConfigError("Set CLOUDFLARE_API_TOKEN in the environment.")
    if account_id:
        if not re.fullmatch(r"[0-9a-f]{32}", account_id):
            raise ConfigError("CLOUDFLARE_ACCOUNT_ID must be 32 hexadecimal characters.")
    else:
        accounts = cloudflare("/accounts?per_page=50", token)
        ids = [a.get("id") for a in accounts or [] if isinstance(a, dict) and re.fullmatch(r"[0-9a-f]{32}", str(a.get("id")))]
        if len(ids) != 1:
            raise ConfigError(f"The token reaches {len(ids)} Cloudflare accounts; set CLOUDFLARE_ACCOUNT_ID in deploy/production.env.")
        account_id = ids[0]
    result = cloudflare(f"/accounts/{account_id}/workers/subdomain", token)
    subdomain = result.get("subdomain") if isinstance(result, dict) else None
    if not subdomain or not re.fullmatch(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?", subdomain):
        raise ConfigError("This Cloudflare account has no workers.dev subdomain yet: open Workers & Pages "
                          "in the dashboard once to create it, then run the deploy again.")
    return account_id, f"https://{worker_name()}.{subdomain}.workers.dev"


def main():
    try:
        account_id, origin = resolve(os.environ.get("CLOUDFLARE_API_TOKEN"), os.environ.get("CLOUDFLARE_ACCOUNT_ID") or None)
    except ConfigError as error:
        raise SystemExit(f"ERROR: {error}") from None
    sys.stdout.write(f"CLOUDFLARE_ACCOUNT_ID={account_id}\nIDENTITY_ORIGIN={origin}\n")


if __name__ == "__main__":
    main()
