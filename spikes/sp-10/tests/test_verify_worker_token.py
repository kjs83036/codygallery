"""읽기 전용 Workers Scripts 권한 조회의 차단과 비밀 비노출 회귀."""

import io
import sys
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from verify_worker_token import verify_account_scripts  # noqa: E402


class Response:
    def __init__(self, body: bytes, status: int = 200):
        self.body = io.BytesIO(body)
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.body.close()

    def read(self, size=-1):
        return self.body.read(size)


class VerifyWorkerTokenTests(unittest.TestCase):
    def test_success_uses_only_read_only_endpoint(self):
        calls = []

        def opener(request, timeout):
            calls.append((request.get_method(), request.full_url, timeout,
                          request.get_header("Authorization")))
            return Response(b'{"success": true, "result": []}')

        self.assertEqual(verify_account_scripts("acct", "private-value", opener),
                         "PASS_CF_WORKER_SCRIPTS_READ")
        self.assertEqual(calls, [
            ("GET", "https://api.cloudflare.com/client/v4/accounts/acct/workers/scripts",
             15, "Bearer private-value")])

    def test_unauthorized_and_wrong_scope_are_blocked_without_secret(self):
        for code in (401, 403, 404):
            def opener(_request, timeout, code=code):
                raise HTTPError("https://api.cloudflare.com/secret", code,
                                "private-value", {}, None)

            outcome = verify_account_scripts("acct", "private-value", opener)
            self.assertEqual(outcome, f"BLOCKED_CF_WORKER_SCRIPTS_READ_HTTP_{code}")
            self.assertNotIn("private-value", outcome)

    def test_bad_reply_network_and_missing_secret_block(self):
        self.assertEqual(verify_account_scripts("", "token"),
                         "BLOCKED_CF_WORKER_SECRET_MISSING")
        self.assertEqual(verify_account_scripts("acct", "", None),
                         "BLOCKED_CF_WORKER_SECRET_MISSING")
        self.assertEqual(verify_account_scripts("acct", "token",
                             lambda *_args, **_kwargs: Response(b'{"success": false}')),
                         "BLOCKED_CF_WORKER_SCRIPTS_READ_RESPONSE")

        def network_failure(*_args, **_kwargs):
            raise URLError("secret path")

        self.assertEqual(verify_account_scripts("acct", "token", network_failure),
                         "BLOCKED_CF_WORKER_SCRIPTS_READ_RESPONSE")


if __name__ == "__main__":
    unittest.main()
