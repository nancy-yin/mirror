from __future__ import annotations

from mirror.agents.safety import SafetyAgent
from mirror.models import TaskIntent


class OrchestratorAgent:
    """调度，不解释；不产生心理分析结论。"""

    def classify(self, message: str, safety: SafetyAgent) -> TaskIntent:
        if safety.is_crisis(message):
            return TaskIntent(
                category="immediate_safety",
                priority="critical",
                required_agents=["safety"],
                risk_level="high",
            )

        lower = message.lower()
        relationship_terms = ("伴侣", "男朋友", "女朋友", "家人", "父母", "朋友", "关系")
        work_terms = ("工作", "升职", "老板", "同事", "职业", "考试")
        if any(term in lower for term in relationship_terms):
            category = "relationship_reflection"
        elif any(term in lower for term in work_terms):
            category = "work_or_self_value"
        else:
            category = "emotion_reflection"

        agents = ["listener", "emotion"]
        if self.should_request_pattern(message):
            agents.append("pattern")
        agents.append("safety")
        return TaskIntent(category=category, priority="normal", required_agents=agents)

    @staticmethod
    def should_request_pattern(message: str) -> bool:
        repeat_terms = ("总是", "每次", "又", "反复", "一直", "为什么总")
        self_value_terms = ("失败", "不够好", "配不上", "落后", "自责", "比较")
        return (
            any(term in message for term in repeat_terms)
            or sum(term in message for term in self_value_terms) >= 2
        )
