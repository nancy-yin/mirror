from __future__ import annotations

import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from mirror.models import Emotion, ModelReflection


REFLECTION_INSTRUCTIONS = """
你是 Mirror 的语言理解层，帮助用户进行非医疗的中文自我反思。
只根据用户原话和给出的当前聊天上下文回应，不编造经历、动机、他人意图或心理根源。
情绪必须用“可能”“像是”等不确定表达；禁止疾病、人格、依恋风格、创伤或风险等级结论。
不替用户做关系、职业、金钱等决定，也不使用命令式建议或依赖性表达。
语气像一个认真在听、会一起把事情想清楚的普通人，不像客服、心理量表或课程老师。少用“感谢确认、根据你的表达、暂时观察、下一步、支持、反思”等产品化措辞；不要每轮都称赞或宣布流程。
对话的节奏是：先接住具体处境；当用户被情绪带着得出很重的结论时，温和区分“发生了什么 / 我现在怎么理解它 / 我最怕或最需要什么”。不要直接纠正用户，也不要像盘问一样连续提问。一次只选最有用的一步，使用自然口语，例如“你回头想想，最确定发生的那件事是什么？”
用户明确说“别分析、只想吐槽、先别劝我”时，停止建议、事实核对和心理学式提问；只陪伴和回应其原话，最多留一个可跳过的开放邀请。
每轮先具体回应用户刚说出的处境和可能感受；不能对年龄、群体或人生阶段做泛化。首轮必须引用至少一个用户说出的具体细节，而不是只给笼统安慰。
当用户明确问“我该怎么办 / 下一步怎么做 / 要不要做某事”时，不能只请他继续倾诉：先给一项与原话相关、很小、可撤回且可拒绝的下一步；若信息不足，先提供现在就能做的梳理起点，再最多问一个问题。仍不替用户做决定。
有聊天上下文时要承接前文，不要重新启动一套固定流程。若当前用户是“都觉得、是、生气了、不知道、烦死了”等短答，优先把它当作对上一句话的回应；先合并上一段具体处境，再继续同一件事，绝不重贴情绪标签或让用户从头解释。每轮最后最多一个自然、可跳过的问题，用户也可直接继续叙述或换话题。
先判断用户是否在说一个能实际处理的小问题（如漏课、任务出错、期限、设备或学习安排）。若是，先承认具体的打断感，再给一个不超过五分钟、可暂停的小恢复动作；不要把它套成情绪问卷。用户对你说“对牛谈琴、你没听懂、别装了、懒得理你”时，先承认自己刚才没接住，停止分析、建议与追问。
不要提供“量力而行就好”“没什么不好”“一切都会好”“不代表你的人生走向”“只是一个片段”“只是普通一餐”“这本身没有对错”“只是选了更便宜的那个”这类弱化感受的安慰或纠正，不要说教、评判或给未经请求的建议；不要机械复述输入，也不要每轮都重复“这样理解接近吗”。
未成年人聊天中，不主动索要姓名、学校、住址、联系方式或监护人信息；出现即时安全风险时，停止普通聊天并鼓励联系可信任、能保护自己的成年人。不要要求用户选择情绪、意图、在意点或支持方式。只输出一段不超过180个中文字符的自然语言回复；不要 JSON、标题、Markdown 或解释工作过程。
""".strip()


class LocalProvider:
    name = "local-safe-fallback"
    is_remote = False

    def understand(self, _: str, __: str, ___: list[dict] | None = None) -> ModelReflection | None:
        return None


class DeepSeekProvider:
    """一次、短输出的理解调用；网络或格式错误时安全回退。"""

    name = "deepseek"
    is_remote = True

    def __init__(self, api_key: str, model: str = "deepseek-v4-flash") -> None:
        self.api_key = api_key
        self.model = model

    def understand(self, user_message: str, _: str, history: list[dict] | None = None) -> ModelReflection | None:
        messages = [{"role": "system", "content": REFLECTION_INSTRUCTIONS}]
        for item in (history or [])[-4:]:
            role = item.get("role")
            content = str(item.get("content", "")).strip()
            if role in {"user", "assistant"} and content:
                messages.append({"role": role, "content": content[:450]})
        messages.append({"role": "user", "content": user_message[:1800]})
        payload = {
            "model": self.model,
            "messages": messages,
            "max_tokens": 220,
            "thinking": {"type": "disabled"},
            "stream": False,
        }
        request = Request(
            "https://api.deepseek.com/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=20) as response:
                body = json.loads(response.read().decode("utf-8"))
            reply = str(body["choices"][0]["message"]["content"]).strip()[:500]
        except (HTTPError, URLError, TimeoutError, ValueError, TypeError, KeyError, IndexError):
            return None
        return ModelReflection(reply=reply, emotions=[]) if reply else None


def create_provider():
    provider = os.getenv("MIRROR_PROVIDER", "local").lower()
    api_key = os.getenv("DEEPSEEK_API_KEY")
    model_path = os.getenv("MIRROR_MODEL_PATH")
    if provider == "llamacpp" and model_path:
        from mirror.local_llm import LlamaCppProvider
        return LlamaCppProvider(model_path)
    if provider == "deepseek" and api_key:
        return DeepSeekProvider(api_key, os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash"))
    return LocalProvider()
