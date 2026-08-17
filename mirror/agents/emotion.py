from __future__ import annotations

from mirror.models import Emotion, EmotionReport


class EmotionAgent:
    """描述表达中可能出现的感受；不把推测伪装成客观量表。"""

    RULES = (
        ("比较中的失落或委屈", ("眼睛都不眨", "别人都有", "就我没有", "只有我没有")),
        ("窘迫或局促", ("看半天套餐", "吃个华莱士", "买不起", "舍不得", "精打细算")),
        ("被落下的感觉", ("就我没有", "只有我没有", "别人都有")),
        ("不安或压力", ("没有工作", "失业", "待业", "找工作", "求职")),
        ("焦虑或担心", ("焦虑", "担心", "害怕", "不安", "压力", "未来")),
        ("自我怀疑", ("失败", "不够好", "配不上", "落后", "自责", "没用")),
        ("失落或难过", ("难过", "失落", "孤独", "委屈", "低落", "伤心")),
        ("愤怒或挫败", ("生气", "愤怒", "烦", "不公平", "受够")),
        ("疲惫", ("累", "疲惫", "撑不住", "失眠")),
    )

    def observe(self, message: str) -> EmotionReport:
        emotions: list[Emotion] = []
        for label, words in self.RULES:
            evidence = [word for word in words if word in message]
            if evidence:
                emotions.append(Emotion(label, evidence))

        if not emotions:
            emotions.append(Emotion("还需要一起辨认的感受", ["当前表达"]))

        triggers = []
        if any(word in message for word in ("麦当劳", "华莱士", "套餐", "买不起", "舍不得", "精打细算")):
            triggers.append("消费选择与资源差异")
        if any(word in message for word in ("别人", "朋友", "同事", "伴侣", "比较")):
            triggers.append("比较或关系中的差异")
        if any(word in message for word in ("没有工作", "失业", "待业", "找工作", "求职")):
            triggers.append("就业处境或资源差异")
        elif any(word in message for word in ("工作", "考试", "升职", "业绩")):
            triggers.append("工作或表现压力")
        if not triggers:
            triggers.append("具体情境仍需进一步确认")
        return EmotionReport(emotions=emotions, possible_triggers=triggers)
