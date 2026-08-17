from __future__ import annotations

from mirror.models import CandidateConnection, EmotionReport


class PatternAgent:
    """只提出当前片段的候选连接；不从单次表达得出长期模式。"""

    def find_candidate(self, message: str, emotion: EmotionReport) -> CandidateConnection | None:
        comparison = any(term in message for term in ("别人", "朋友", "同事", "伴侣", "比较"))
        self_criticism = any(term in message for term in ("失败", "不够好", "配不上", "落后", "自责"))
        employment_terms = ("工作", "失业", "待业", "找工作", "求职")
        relative_deprivation = any(term in message for term in ("别人都有", "只有我没有", "就我没有"))
        if relative_deprivation and any(term in message for term in employment_terms):
            evidence = [term for term in ("别人都有", "只有我没有", "就我没有", *employment_terms) if term in message]
            return CandidateConnection(
                title="比较中的被落下感",
                statement=(
                    "你提到“别人都有工作，就我没有”这样的差异。看到这种差异时，"
                    "可能会有被落下的感觉，或对现实压力感到不安；这几个片段之间的连接接近你的体验吗？"
                ),
                evidence=evidence,
            )
        if not (comparison and self_criticism):
            return None

        evidence = [
            term
            for term in ("别人", "朋友", "同事", "伴侣", "比较", "失败", "不够好", "配不上", "落后", "自责")
            if term in message
        ]
        emotion_labels = "、".join(item.name for item in emotion.emotions[:2])
        return CandidateConnection(
            title="比较时的自我评价",
            statement=(
                "在这段话里，你提到了与他人比较，也提到了“自己不够好”或“落后”的想法，"
                f"同时出现了{emotion_labels}。这些片段的先后关系接近你的体验吗？"
            ),
            evidence=evidence,
        )
