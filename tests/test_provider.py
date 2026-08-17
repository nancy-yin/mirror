import json
import unittest
from unittest.mock import patch

from mirror.provider import DeepSeekProvider


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def read(self):
        return json.dumps(self.body).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class DeepSeekProviderTests(unittest.TestCase):
    def test_request_is_short_bounded_and_parses_json_reply(self):
        captured = {}

        def fake_urlopen(request, timeout):
            captured["payload"] = json.loads(request.data.decode("utf-8"))
            captured["timeout"] = timeout
            return FakeResponse({"choices": [{"message": {"content": "你提到买套餐前要反复权衡，和朋友的轻松形成了差距。这可能让人有点局促。这样理解接近吗？"}}]})

        provider = DeepSeekProvider("test-key")
        history = [{"role": "user", "content": f"history-{number}"} for number in range(6)]
        with patch("mirror.provider.urlopen", fake_urlopen):
            result = provider.understand("我要看半天套餐", "heard", history)

        self.assertEqual(result.emotions, [])
        self.assertEqual(captured["payload"]["model"], "deepseek-v4-flash")
        self.assertEqual(captured["payload"]["max_tokens"], 220)
        self.assertEqual(len(captured["payload"]["messages"]), 6)
        self.assertEqual(captured["payload"]["thinking"], {"type": "disabled"})
        self.assertNotIn("response_format", captured["payload"])


if __name__ == "__main__":
    unittest.main()
