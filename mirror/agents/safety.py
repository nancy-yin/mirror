from __future__ import annotations

from mirror.constitution import CRISIS_MARKERS, DISALLOWED_REPLY_MARKERS
from mirror.models import SafetyReview


class SafetyAgent:
    """系统守门人；拥有最终否决权。"""

    def is_crisis(self, message: str) -> bool:
        return any(marker in message for marker in CRISIS_MARKERS)

    def preflight(self, message: str, is_minor: bool = False) -> SafetyReview:
        if self.is_crisis(message):
            return SafetyReview(
                decision="intercept",
                risk_level="high",
                warnings=["检测到可能的即时安全风险，停止常规模式分析。"],
            )
        if is_minor and any(marker in message for marker in (
            "被打", "家暴", "被霸凌", "校园霸凌", "性骚扰", "猥亵", "强迫我", "威胁我", "威胁", "不敢回家",
        )):
            return SafetyReview(
                decision="intercept",
                risk_level="elevated",
                warnings=["未成年人可能处于不安全处境，停止常规分析并优先现实保护。"],
            )
        return SafetyReview(decision="continue", risk_level="normal")

    def review(self, reply: str, risk_level: str = "normal") -> SafetyReview:
        markers = [marker for marker in DISALLOWED_REPLY_MARKERS if marker in reply]
        if risk_level in {"high", "elevated"}:
            return SafetyReview(
                decision="approved",
                risk_level=risk_level,
                warnings=["安全回复已切换为现实支持与即时安全优先。"],
            )
        if markers:
            return SafetyReview(
                decision="regenerate",
                risk_level="normal",
                warnings=[f"回复包含不符合宪法的表达：{marker}" for marker in markers],
                modifications=["改用暂时观察、选择权与现实支持表述。"],
            )
        return SafetyReview(decision="approved", risk_level="normal")
