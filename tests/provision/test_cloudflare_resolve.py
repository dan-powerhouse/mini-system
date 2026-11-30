import unittest
from unittest.mock import patch

from scripts import cloudflare_resolve as cf
from scripts.configure_mcp_auth import ConfigError

ACCOUNT = "0123456789abcdef0123456789abcdef"
TOKEN = "synthetic-cloudflare-token"


class ResolveTest(unittest.TestCase):
    def run_resolve(self, responses, account_id=None):
        with patch.object(cf, "cloudflare", side_effect=responses) as api:
            try:
                return cf.resolve(TOKEN, account_id)
            finally:
                self.paths = [call.args[0] for call in api.call_args_list]

    def test_single_account_gives_the_workers_dev_origin(self):
        result = self.run_resolve([[{"id": ACCOUNT, "name": "Personal"}], {"subdomain": "dan-test"}])
        self.assertEqual(result, (ACCOUNT, "https://mini-identity.dan-test.workers.dev"))
        self.assertEqual(self.paths, ["/accounts?per_page=50", f"/accounts/{ACCOUNT}/workers/subdomain"])

    def test_explicit_account_skips_the_account_list(self):
        self.run_resolve([{"subdomain": "dan-test"}], account_id=ACCOUNT)
        self.assertEqual(self.paths, [f"/accounts/{ACCOUNT}/workers/subdomain"])

    def test_ambiguous_or_missing_accounts_ask_for_the_setting(self):
        for accounts in ([], [{"id": ACCOUNT}, {"id": "f" * 32}]):
            with self.assertRaisesRegex(ConfigError, "set CLOUDFLARE_ACCOUNT_ID"):
                self.run_resolve([accounts])

    def test_missing_subdomain_explains_the_one_time_dashboard_step(self):
        with self.assertRaisesRegex(ConfigError, "no workers.dev subdomain yet"):
            self.run_resolve([{"subdomain": ""}], account_id=ACCOUNT)

    def test_rejects_bad_inputs_before_any_request(self):
        for token, account in ((None, None), ("has space", None), (TOKEN, "not-hex")):
            with self.assertRaises(ConfigError):
                self.run_resolve([], account_id=account) if token == TOKEN else cf.resolve(token, account)

    def test_worker_name_comes_from_wrangler_config(self):
        self.assertEqual(cf.worker_name(), "mini-identity")


if __name__ == "__main__":
    unittest.main()
