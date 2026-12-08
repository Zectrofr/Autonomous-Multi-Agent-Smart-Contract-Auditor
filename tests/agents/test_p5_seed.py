"""Multi-seed runs: the Ollama seed is a CLI choice and is sent and recorded as a provider param."""

import unittest

from agent import demo
from agent.providers import OllamaProvider, make_provider


class _Resp:
    status_code = 200

    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


class _FakeRequests:
    class exceptions:
        Timeout = TimeoutError
        RequestException = OSError

    def __init__(self):
        self.posted = None

    def get(self, url, timeout=None):
        return _Resp({"models": [{"name": "m:1", "digest": "abc"}]})

    def post(self, url, json=None, timeout=None):
        self.posted = json
        return _Resp({"message": {"content": "{}"}, "prompt_eval_count": 3, "eval_count": 2})


class SeedParam(unittest.TestCase):
    def test_default_seed_unchanged(self):
        self.assertEqual(make_provider("ollama", "m:1").seed, 7)

    def test_explicit_seed(self):
        self.assertEqual(make_provider("ollama", "m:1", seed=2).seed, 2)

    def test_seed_sent_and_recorded(self):
        p = OllamaProvider("m:1", seed=3)
        fake = _FakeRequests()
        p._requests = lambda: fake
        c = p.complete("s", "u", max_tokens=10, timeout_s=5)
        self.assertEqual(fake.posted["options"]["seed"], 3)
        self.assertEqual(c.params["seed"], 3)

    def test_seed_rejected_for_other_provider(self):
        with self.assertRaises(SystemExit):
            demo.main(["--run-id", "x", "--provider", "anthropic", "--seed", "2"])


if __name__ == "__main__":
    unittest.main()
