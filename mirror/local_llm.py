from __future__ import annotations

from threading import Event, Lock, Thread

from mirror.models import ModelReflection
from mirror.provider import REFLECTION_INSTRUCTIONS


class LlamaCppProvider:
    """本地 GGUF 推理；缺模型或失败时安全回退。"""

    name = "llamacpp"
    is_remote = False
    generation_timeout_seconds = 60

    def __init__(self, model_path: str, n_ctx: int = 2048) -> None:
        self.model_path = model_path
        self.n_ctx = n_ctx
        self._llm = None
        self._generation_lock = Lock()
        self._generation_in_flight = False

    def _load_llm(self):
        if self._llm is None:
            from llama_cpp import Llama

            self._llm = Llama(
                model_path=self.model_path,
                n_ctx=self.n_ctx,
                n_gpu_layers=-1,
                verbose=False,
            )
        return self._llm

    @staticmethod
    def _messages(user_message: str, history: list[dict] | None) -> list[dict]:
        messages = [{"role": "system", "content": REFLECTION_INSTRUCTIONS}]
        for item in (history or [])[-4:]:
            role = item.get("role")
            content = str(item.get("content", "")).strip()
            if role in {"user", "assistant"} and content:
                messages.append({"role": role, "content": content[:450]})
        messages.append({"role": "user", "content": user_message[:1800]})
        return messages

    def understand(self, user_message: str, _: str, history: list[dict] | None = None) -> ModelReflection | None:
        try:
            llm = self._load_llm()
            messages = self._messages(user_message, history)
        except Exception:
            return None

        with self._generation_lock:
            if self._generation_in_flight:
                return None
            self._generation_in_flight = True

        done = Event()
        result: dict[str, object] = {}

        def generate() -> None:
            try:
                result["response"] = llm.create_chat_completion(
                    messages=messages,
                    max_tokens=220,
                    temperature=0.7,
                )
            except Exception as error:
                result["error"] = error
            finally:
                with self._generation_lock:
                    self._generation_in_flight = False
                done.set()

        Thread(target=generate, daemon=True).start()
        if not done.wait(self.generation_timeout_seconds):
            return None
        if "error" in result:
            return None

        try:
            response = result["response"]
            reply = str(response["choices"][0]["message"]["content"]).strip()[:500]
        except (TypeError, KeyError, IndexError):
            return None
        return ModelReflection(reply=reply, emotions=[]) if reply else None
