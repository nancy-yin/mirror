from __future__ import annotations

from mirror.models import ListenerReport


class ListenerAgent:
    """先理解，再分析。只整理用户已表达的信息。"""

    def listen(self, message: str) -> ListenerReport:
        clean = " ".join(message.strip().split())
        facts = [clean]
        needs: list[str] = []
        if any(word in clean for word in ("伴侣", "男朋友", "女朋友", "朋友", "家人", "关系")):
            needs.append("安全感或被理解")
        if any(word in clean for word in ("工作", "压力", "累", "考试", "升职")):
            needs.append("休息、掌控感或支持")
        if any(word in clean for word in ("失败", "不够好", "配不上", "自责")):
            needs.append("认可与更温和的自我看待")
        if not needs:
            needs.append("被倾听与进一步梳理")

        question = None
        if len(clean) < 24:
            question = "如果你愿意，可以多说一点：这件事从什么时候开始让你最难受？"

        summary = f"你正在表达一件让你在意的事：{clean[:120]}"
        return ListenerReport(
            facts=facts,
            summary=summary,
            possible_needs=needs,
            clarification_question=question,
        )
