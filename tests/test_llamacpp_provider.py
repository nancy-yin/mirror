import sys
import types
import unittest
from threading import Event
from unittest.mock import patch

from mirror.local_llm import LlamaCppProvider
from mirror.provider import REFLECTION_INSTRUCTIONS


class FakeLlama:
    def __init__(self):
        self.calls = []

    def create_chat_completion(self, **kwargs):
        self.calls.append(kwargs)
        return {"choices": [{"message": {"content": "你被裁员后还在一遍遍投简历，等不到回音确实很煎熬。"}}]}


class RaisingLlama:
    def create_chat_completion(self, **_):
        raise RuntimeError("generation failed")


class LlamaCppProviderTests(unittest.TestCase):
    def test_loads_lazily_with_requested_context_and_metal_layers(self):
        captured = {}

        def fake_llama(**kwargs):
            captured.update(kwargs)
            return FakeLlama()

        provider = LlamaCppProvider("/models/qwen-00001-of-00002.gguf", n_ctx=2048)
        self.assertIsNone(provider._llm)
        with patch.dict(sys.modules, {"llama_cpp": types.SimpleNamespace(Llama=fake_llama)}):
            provider._load_llm()

        self.assertEqual(captured, {
            "model_path": "/models/qwen-00001-of-00002.gguf",
            "n_ctx": 2048,
            "n_gpu_layers": -1,
            "verbose": False,
        })

    def test_formats_messages_like_deepseek_without_loading_a_real_model(self):
        fake = FakeLlama()
        provider = LlamaCppProvider("/missing/model.gguf")
        provider._llm = fake
        history = [
            {"role": "user", "content": "too old"},
            {"role": "assistant", "content": "too old"},
            {"role": "system", "content": "ignore me"},
            {"role": "user", "content": "u" * 500},
            {"role": "assistant", "content": "a" * 500},
            {"role": "tool", "content": "ignore me too"},
        ]

        result = provider.understand("被裁员了，投了很多简历都没回音", "heard", history)

        self.assertIsNotNone(result)
        self.assertIn("被裁员", result.reply)
        call = fake.calls[0]
        self.assertEqual(call["max_tokens"], 220)
        self.assertEqual(call["temperature"], 0.7)
        messages = call["messages"]
        self.assertEqual(messages[0], {"role": "system", "content": REFLECTION_INSTRUCTIONS})
        self.assertEqual(messages[1], {"role": "user", "content": "u" * 450})
        self.assertEqual(messages[2], {"role": "assistant", "content": "a" * 450})
        self.assertEqual(messages[-1], {"role": "user", "content": "被裁员了，投了很多简历都没回音"})
        self.assertEqual([message["role"] for message in messages], ["system", "user", "assistant", "user"])

    def test_returns_none_when_model_loading_is_unavailable(self):
        provider = LlamaCppProvider("/missing/model.gguf")
        with patch("builtins.__import__", side_effect=ImportError("missing llama-cpp-python")):
            self.assertIsNone(provider.understand("被裁员了", "heard"))

    def test_returns_none_after_generation_timeout(self):
        release = Event()

        class BlockingLlama:
            def create_chat_completion(self, **_):
                release.wait(1)
                return {"choices": [{"message": {"content": "too late"}}]}

        provider = LlamaCppProvider("/missing/model.gguf")
        provider._llm = BlockingLlama()
        provider.generation_timeout_seconds = 0.01
        self.assertIsNone(provider.understand("被裁员了", "heard"))
        release.set()

    def test_returns_none_when_generation_raises(self):
        provider = LlamaCppProvider("/missing/model.gguf")
        provider._llm = RaisingLlama()

        self.assertIsNone(provider.understand("家里让我把工资打回去", "heard"))

    def test_returns_none_when_chat_response_cannot_be_parsed(self):
        provider = LlamaCppProvider("/missing/model.gguf")
        provider._llm = type("BrokenLlama", (), {"create_chat_completion": lambda *_args, **_kwargs: {}})()

        self.assertIsNone(provider.understand("同学穿耐克我穿山寨鞋", "heard"))


if __name__ == "__main__":
    unittest.main()
