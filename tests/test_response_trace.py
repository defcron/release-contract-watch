from unittest import TestCase
from unittest.mock import MagicMock, patch

import release_watch as watch


class ResponseTraceTest(TestCase):
    def test_rejected_success_response_retains_the_attempt(self):
        url = "https://api.github.com/repos/example/project/releases/tags/v1"
        cases = [
            (b'{"unfinished":', "invalid_json"),
            (b'\xff', "invalid_json"),
            (b" " * (watch.LIMIT + 1), "response_too_large"),
        ]
        for body, reason in cases:
            with self.subTest(reason=reason):
                trace = []
                with patch.object(watch, "build_opener") as build_opener:
                    opener = build_opener.return_value
                    response = MagicMock(status=200)
                    response.read.return_value = body
                    opener.open.return_value.__enter__.return_value = response
                    with self.assertRaises(ValueError):
                        watch.fetch_json(url, trace)
                    opener.open.assert_called_once()
                self.assertEqual(trace, [{
                    "action": "github_get",
                    "url": url,
                    "status": 200,
                    "attempt": 1,
                    "decision": "stop",
                    "reason": reason,
                }])
