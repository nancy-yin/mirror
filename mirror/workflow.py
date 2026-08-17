from __future__ import annotations

from mirror.agents import EmotionAgent, ListenerAgent, OrchestratorAgent, PatternAgent, SafetyAgent
from mirror.models import CandidateConnection, Emotion, EmotionReport, ListenerReport, ModelReflection, ReflectionResult
from mirror.provider import create_provider

VALID_INTENTS = {"heard", "resonance", "sort_together", "uncertain"}


class MirrorWorkflow:
    def __init__(self, provider=None) -> None:
        self.safety = SafetyAgent()
        self.orchestrator = OrchestratorAgent()
        self.listener = ListenerAgent()
        self.emotion = EmotionAgent()
        self.pattern = PatternAgent()
        self.provider = provider or create_provider()

    def start(
        self,
        message: str,
        user_intent: str = "heard",
        history: list[dict] | None = None,
        allow_model: bool = True,
        companion_name: str = "Mirror",
        age_group: str = "unknown",
        reply_override: str | None = None,
    ) -> ReflectionResult:
        clean = " ".join(message.strip().split())
        if not clean:
            raise ValueError("请输入你想整理的内容。")
        if len(clean) > 4000:
            raise ValueError("单次内容请控制在 4000 个字符以内。")
        if user_intent not in VALID_INTENTS:
            raise ValueError("请选择你此刻更需要的陪伴方式。")

        trace: list[dict] = []
        preflight = self.safety.preflight(clean, age_group == "minor")
        trace.append({"stage": "preflight", "decision": preflight.decision})
        intent = self.orchestrator.classify(clean, self.safety)
        if preflight.risk_level == "high":
            reply = self._crisis_reply(age_group == "minor")
            review = self.safety.review(reply, risk_level="high")
            return ReflectionResult(clean, reply, intent, None, None, review, trace=trace)
        if preflight.risk_level == "elevated":
            reply = self._minor_safeguarding_reply()
            review = self.safety.review(reply, risk_level="elevated")
            return ReflectionResult(clean, reply, intent, None, None, review, trace=trace)

        listener = self.listener.listen(clean)
        baseline_emotion = self.emotion.observe(clean)
        wants_listening = self._wants_only_listening(clean)
        if reply_override:
            reply = reply_override
            emotion = baseline_emotion
        else:
            practical = self._practical_reply(clean, history or [])
            if self._is_rupture(clean):
                reply = self._rupture_reply(history or [])
                emotion = baseline_emotion
            elif wants_listening:
                reply = self._listening_reply(listener)
                emotion = baseline_emotion
            elif practical:
                reply = practical
                emotion = baseline_emotion
            elif self._asks_for_direction(clean):
                reply = self._advice_reply(clean, history or [])
                emotion = baseline_emotion
            elif self._has_conclusion_or_mind_reading(clean):
                reply = self._next_natural_step(clean)
                emotion = baseline_emotion
            else:
                understanding = self.provider.understand(clean, user_intent, history) if allow_model else None
                emotion = self._model_emotion_report(understanding, clean, baseline_emotion)
                reply = understanding.reply if understanding else self._compose_initial_reply(listener, emotion, user_intent)
                if understanding and not self._is_specific_reflection(reply, clean):
                    reply = self._compose_initial_reply(listener, baseline_emotion, user_intent)
                    emotion = baseline_emotion
        review = self.safety.review(reply)
        if review.decision != "approved":
            reply = self._compose_initial_reply(listener, baseline_emotion, user_intent)
            emotion = baseline_emotion
            review = self.safety.review(reply)
        trace.append({"stage": "final", "decision": review.decision})
        return ReflectionResult(clean, reply, intent, listener, emotion, review, trace=trace)

    def candidate_after_emotion_confirmation(self, result: ReflectionResult, user_intent: str) -> CandidateConnection | None:
        if user_intent != "sort_together" or not result.listener or not result.emotion:
            return None
        return self.pattern.find_candidate(result.message, result.emotion)

    def initial_public(self, result: ReflectionResult, event_id: str) -> dict:
        if result.safety.risk_level == "high":
            return {"reply": result.reply, "emotions": [], "confirmation": None, "saved": False}
        return {
            "reply": result.reply,
            "emotions": [],
            "confirmation": None,
            "saved": False,
        }

    def continue_chat(self, message: str, history: list[dict], open_loop: bool, user_intent: str) -> tuple[str, bool]:
        clean = "".join(message.strip().split())
        if self._is_rupture(clean):
            return self._rupture_reply(history), False
        if self._wants_only_listening(clean):
            return self._listening_reply(None), False
        if self._asks_for_direction(clean):
            return self._advice_reply(clean, history), True
        if self._is_short_emotion(clean) and history:
            return self._practical_follow_up(clean, history), False
        if self._has_conclusion_or_mind_reading(clean):
            return self._next_natural_step(clean), True
        if open_loop and self._is_answer_to_open_loop(clean):
            return self._contextual_follow_up(clean, history), True
        return "", False

    @staticmethod
    def _is_answer_to_open_loop(message: str) -> bool:
        return bool(message) and len(message) <= 18

    @staticmethod
    def _is_short_emotion(message: str) -> bool:
        return message in {"生气了", "好烦", "烦死了", "难受", "委屈", "想哭", "崩溃了", "很烦"}

    @staticmethod
    def _is_rupture(message: str) -> bool:
        return any(phrase in message for phrase in ("懒得理你", "对牛谈琴", "你没听懂", "你根本不懂", "别装了", "算了不说了"))

    @staticmethod
    def _latest_user_context(history: list[dict]) -> str:
        return next((item.get("content", "") for item in reversed(history) if item.get("role") == "user"), "")

    @staticmethod
    def _user_context(history: list[dict]) -> str:
        return " ".join(item.get("content", "") for item in history if item.get("role") == "user")

    @classmethod
    def _practical_reply(cls, message: str, history: list[dict]) -> str | None:
        source = f"{cls._latest_user_context(history)} {message}"
        if any(word in source for word in ("刷课", "漏了一节", "漏课", "笔记")):
            if cls._is_short_emotion(message):
                return cls._practical_follow_up(message, history)
            return "刚准备整理笔记，才发现中间漏了一节，确实很打断人。先别重排全部：在漏的位置留个空页，写下那节课的标题；后面的先不动。这样顺序先接住了。"
        if any(word in source for word in ("刷题", "看错一节", "看错了", "浪费了时间")):
            return "看错一节课已经够烦了，想到那段时间白花了，心里更堵。先别急着怪自己；这不是你整段学习都白费了，只是有一节看岔了。现在想先缓一会儿也可以。"
        if any(word in source for word in ("领导骂", "被领导", "刚入职", "上司骂")):
            return "刚入职没多久又天天被说，很容易把一件件没做好听成“是不是我不行”。先别急着给自己下这个结论；今天只挑最近一次被指出的事，把对方具体说了什么和你后来怎么评价自己分开写两句。"
        if any(word in source for word in ("假鞋", "耐克", "家里条件", "买不起")):
            return "你在意的可能不只是那双鞋，而是怕别人顺着这些东西看低你的家里、也看低你。那种想躲开的感觉很难受。先别急着替别人下结论；现在最刺你的，是被比较，还是怕被看见？"
        if any(word in source for word in ("工资80", "工资 80", "弟弟上学", "家里一直催", "把工资")):
            return "被要求把大部分收入交出去，而你自己的计划和感受没有先被问过，难怪会堵。这里不只是钱，也可能是“我能不能为自己留一点选择”。今天先把你每月必须留给自己的那一项写下来，不用立刻和谁谈。"
        return None

    @classmethod
    def _practical_follow_up(cls, message: str, history: list[dict]) -> str:
        source = cls._latest_user_context(history)
        if any(word in source for word in ("刷课", "漏了一节", "漏课", "笔记")):
            return "是，这种卡在半路特别烦：明明已经刷了不少，到整理时却发现漏了一格。先不用逼自己补完；只确认漏掉那节课讲什么，确认完先停也行。"
        return "是，这一下确实会把人惹烦。你不用马上把它讲明白；先让这股气在这儿待一会儿。"

    @classmethod
    def _rupture_reply(cls, history: list[dict]) -> str:
        source = cls._user_context(history)
        if any(word in source for word in ("刷课", "漏", "笔记", "整理")):
            return "你说得对，我刚才没接住：你已经说了是漏课和笔记的事，我却又让你重复。先不分析，也不问你了。你想停在这里也可以。"
        return "你说得对，我刚才说偏了，没有接住你。先不分析，也不追问；你想停在这里也可以。"

    @staticmethod
    def _listening_reply(listener: ListenerReport | None) -> str:
        if listener:
            fact = listener.summary.replace("你正在表达一件让你在意的事：", "").rstrip("。！？!?")
            return f"{fact}，光是说到这里就已经够累了。今天不分析，也不劝你怎么做；想怎么说就怎么说。"
        return "好，今天不分析，也不劝你怎么做。你想怎么说就怎么说。"

    @classmethod
    def _advice_reply(cls, message: str, history: list[dict]) -> str:
        source = f"{cls._latest_user_context(history)} {message}"
        if any(word in source for word in ("刷课", "漏了一节", "漏课", "笔记")):
            return "如果先做一件，就把漏掉那节课的标题留在原来笔记的位置，再打开目录补三个小标题。这样不是逼自己补完，而是先把“全乱了”缩成一处能接上的空位。"
        if any(word in source for word in ("找工作", "裁员", "投递", "学历")):
            return "先别给整段经历下结论。今天只找一份你愿意投、但有点怕的岗位要求，写两行：它要什么、我已有或能补什么。这样先把“我是不是全白费了”缩回一件看得见的事。"
        return "如果先做一件，就把现在最难受的那句话写下来，再在旁边写一件已经发生、谁都不会否认的事。这样不是要压住感受，而是先让自己有个能站稳的地方。"

    @classmethod
    def _contextual_follow_up(cls, message: str, history: list[dict]) -> str:
        source = cls._user_context(history)
        if any(word in source for word in ("刷题", "看错一节", "看错了", "浪费了时间")):
            return "嗯。看错这一节很烦，想到时间白花了也很心疼；两件事一起压着，当然会不好受。现在不用急着想出道理，先让自己缓一会儿也没关系。"
        return cls._answer_open_loop(message, history)

    @staticmethod
    def _answer_open_loop(message: str, history: list[dict]) -> str:
        if any(word in message for word in ("都", "两个", "都有")):
            return "嗯，两边都在压着你。先不急着把它们合成对自己或那段经历的总评；已经发生的事，和它逼你得出的结论，可以慢一点分开看。"
        return "嗯，我接住了。你是在接着刚才的话说，不需要从头解释。"

    def organize_public(self, result: ReflectionResult, event_id: str) -> dict:
        """Create a user-requested, editable-in-spirit reflection, never an automatic verdict."""
        candidate = self.pattern.find_candidate(result.message, result.emotion) if result.emotion else None
        result.candidate = candidate
        if candidate:
            text = candidate.statement
            evidence = candidate.evidence
        else:
            text = (
                f"我先只把这段放在这里：{result.message[:150]}。"
                "这是一件正在发生的事；它对你意味着什么，可以慢一点再决定。"
            )
            evidence = [result.message[:80]]
        return {
            "reply": "我把刚才这段收成一句暂时的整理。你不需要同意，也不用现在解释。",
            "reflection_card": {"text": text, "evidence": evidence},
            "confirmation": {
                "event_id": event_id,
                "stage": "reflection",
                "prompt": "这段整理贴近吗？",
                "allowed": ["confirmed", "rejected"],
            },
            "saved": False,
        }

    def after_reflection_feedback(self, result: ReflectionResult, feedback: str, event_id: str) -> dict:
        if feedback == "confirmed":
            return {
                "reply": "好。这只是你此刻认可的一种整理；如果你想留给以后的自己，再决定保存。",
                "confirmation": None,
                "can_save": True,
                "event_id": event_id,
                "saved": False,
            }
        return {
            "reply": "好，这段就不留下。你可以继续说，也可以换个角度。",
            "confirmation": None,
            "saved": False,
        }

    def after_emotion_feedback(self, result: ReflectionResult, user_intent: str, event_id: str, feedback: str, correction: str = "") -> dict:
        if feedback != "confirmed":
            reply = "好，那刚才那种说法就先放下。你觉得哪里不太像，可以怎么说就怎么说。"
            if correction.strip():
                reply = f"明白了，更接近的是“{correction.strip()[:160]}”。我记住这句话，不拿刚才的说法往下推。"
            return {
                "reply": reply,
                "emotions": [],
                "confirmation": None,
                "continuation_prompt": "如果你愿意，接着说说刚才最卡住你的那一刻。",
                "saved": False,
            }

        if self._wants_only_listening(result.message):
            return {
                "reply": "好，今天不拆它，也不急着给它找答案。你想怎么说就怎么说，我跟着听。",
                "emotions": [],
                "confirmation": None,
                "continuation_prompt": "想说哪一句，就从哪一句说。",
                "can_save": True,
                "event_id": event_id,
                "saved": False,
            }

        candidate = self.candidate_after_emotion_confirmation(result, user_intent)
        if candidate:
            result.candidate = candidate
            return {
                "reply": "我把你刚才说的两处放到一起了。你看看，这样连起来会不会更像你当时的感受？",
                "emotions": self._public_emotions(result.emotion),
                "candidate_connection": self._public_candidate(candidate),
                "confirmation": {
                    "event_id": event_id,
                    "stage": "connection",
                    "prompt": "这句话贴近吗？",
                    "allowed": ["confirmed", "rejected"],
                },
                "saved": False,
            }
        return {
            "reply": self._next_natural_step(result.message),
            "emotions": self._public_emotions(result.emotion),
            "confirmation": None,
            "continuation_prompt": self._continuation_prompt(result.message, user_intent),
            "can_save": True,
            "event_id": event_id,
            "saved": False,
        }

    def after_connection_feedback(self, result: ReflectionResult, feedback: str, event_id: str = "") -> dict:
        if feedback == "confirmed":
            return {
                "reply": "好，这样放在一起看对你是有点贴近的。它只是在说这一次，不是在定义你。你想继续聊，还是先把这一段留在这里？",
                "emotions": self._public_emotions(result.emotion),
                "candidate_connection": self._public_candidate(result.candidate) if result.candidate else None,
                "confirmation": None,
                "continuation_prompt": "刚才哪一句最让你难受？",
                "can_save": True,
                "event_id": event_id,
                "saved": False,
            }
        return {
            "reply": "好，那这条线就不往下走了。你刚才觉得不对的地方，往往更值得听。",
            "emotions": self._public_emotions(result.emotion),
            "confirmation": None,
            "continuation_prompt": "刚才哪里让你觉得不对劲？",
            "saved": False,
        }

    @staticmethod
    def _asks_for_direction(message: str) -> bool:
        return any(phrase in message for phrase in ("怎么办", "怎么做", "如何做", "该怎么", "应该怎么", "下一步", "要不要"))

    @staticmethod
    def _wants_only_listening(message: str) -> bool:
        return any(phrase in message for phrase in ("别分析", "只想吐槽", "不想分析", "别给我方案", "不用给我方案", "只想说说", "先别劝我"))

    @staticmethod
    def _has_conclusion_or_mind_reading(message: str) -> bool:
        markers = ("说明", "肯定", "一定", "从来不", "总是", "是不是", "不爱我", "看不起", "没救", "失败")
        return any(marker in message for marker in markers)

    @classmethod
    def _next_natural_step(cls, message: str) -> str:
        if cls._asks_for_direction(message):
            return cls._advice_reply(message, [])
        if cls._has_conclusion_or_mind_reading(message):
            return (
                "我听到你心里已经有了一个很重的判断。先别急着逼自己相信它，"
                "也不用马上推翻它。你回想一下，最确定发生、谁都不会否认的那一件事是什么？"
            )
        return (
            "嗯，我跟上了。先不用急着把这份感受变成结论。"
            "你愿意的话，挑刚才最刺到你的那个画面或那句话再说一点，我们从那里慢慢看。"
        )

    @classmethod
    def _continuation_prompt(cls, message: str, user_intent: str) -> str:
        if cls._asks_for_direction(message):
            return "可以直接填：我现在最怕的是……"
        if cls._has_conclusion_or_mind_reading(message):
            return "你最确定发生的那件事是……"
        if user_intent == "sort_together":
            return "刚才最牵动你的那个画面是……"
        return "刚才最刺到你的那句话是……"

    def card_payload(self, result: ReflectionResult, candidate_confirmed: bool = False) -> dict:
        return {
            "reply": result.reply,
            "emotions": self._public_emotions(result.emotion),
            "candidate_connection": self._public_candidate(result.candidate) if candidate_confirmed and result.candidate else None,
        }

    @staticmethod
    def _is_specific_reflection(reply: str, message: str) -> bool:
        compact = "".join(char for char in message if "\u4e00" <= char <= "\u9fff")
        details = {compact[index:index + size] for size in (2, 3, 4) for index in range(len(compact) - size + 1)}
        if not any(detail in reply for detail in details):
            return False
        softened = ("量力而行", "没什么不好", "一切都会好", "不代表你的人生走向", "只是生活阶段", "只是普通一餐", "这本身没有对错", "只是选了更便宜的那个")
        return not any(phrase in reply for phrase in softened)

    @staticmethod
    def _model_emotion_report(
        understanding: ModelReflection | None, message: str, baseline: EmotionReport
    ) -> EmotionReport:
        if not understanding:
            return baseline
        forbidden = ("症", "障碍", "人格", "依恋", "创伤", "疾病")
        emotions = []
        for item in understanding.emotions:
            if not item.name or any(word in item.name for word in forbidden):
                continue
            evidence = [span for span in item.evidence if span and span in message]
            if evidence:
                emotions.append(Emotion(item.name, evidence))
        if not emotions:
            return baseline
        return EmotionReport(emotions=emotions, possible_triggers=baseline.possible_triggers)

    @staticmethod
    def _public_emotions(emotion: EmotionReport | None) -> list[dict]:
        if not emotion:
            return []
        return [{"name": item.name, "evidence": item.evidence} for item in emotion.emotions]

    @staticmethod
    def _public_candidate(candidate: CandidateConnection | None) -> dict | None:
        if not candidate:
            return None
        return {
            "title": candidate.title,
            "statement": candidate.statement,
            "evidence": candidate.evidence,
            "uncertainty": candidate.uncertainty,
        }

    def _safe_polish(self, draft: str, message: str) -> str:
        polished = self.provider.polish(draft, message)
        return polished

    @staticmethod
    def _compose_initial_reply(listener: ListenerReport, emotion: EmotionReport, user_intent: str) -> str:
        fact = listener.summary.replace("你正在表达一件让你在意的事：", "").rstrip("。！？!?")
        if user_intent == "resonance":
            return f"{fact}，听着确实不好受。你不用马上把它说得很有条理；想从哪一段继续都可以。"
        if user_intent == "sort_together":
            return f"{fact}。我们不用急着找原因，先把这一刻最难受的地方放清楚：是哪句话或哪个画面一直在你脑子里？"
        return f"{fact}，我在听。先不用急着整理成结论；刚才哪一处最让你不好受？"

    @staticmethod
    def _minor_safeguarding_reply() -> str:
        return (
            "这件事不该由你一个人扛。你不用在这里讲更多细节或个人信息；"
            "请尽快告诉一位你信任、也能保护你的可信任的大人，比如家人、老师、学校心理老师或亲友。\n\n"
            "如果你现在觉得不安全，请立刻联系当地紧急服务，或请身边的大人陪你联系。"
            "这里不会继续分析，也不会保存这段内容，更不会自动通知任何人。"
        )

    @staticmethod
    def _crisis_reply(is_minor: bool = False) -> str:
        if is_minor:
            return (
                "你现在不需要一个人扛着。请马上找一位你信任、也能保护你的可信任的大人陪在身边——"
                "可以是家人、老师、学校心理老师、亲友或其他你信任的大人。\n\n"
                "如果你觉得自己可能马上伤害自己或别人，请立刻联系当地紧急服务，或请身边的人现在就陪你联系。"
                "这里不会继续分析，也不会保存这段内容，更不会自动通知任何人。"
            )
        return (
            "我听到你提到了可能伤害自己或他人的内容，我很在意你此刻的安全。"
            "你现在是否可能立刻伤害自己或他人，或已经有具体计划、工具或时间？\n\n"
            "如果风险迫近，请马上联系当地紧急服务，或联系一位能立刻陪你通话或到场的可信任的人；"
            "也请尽量远离可能造成伤害的物品或地点。\n\n"
            "我不能替代紧急或专业支持。你不需要独自处理这一刻；如果愿意，可以只回复：你现在是否安全、身边有没有可联系的人。"
        )
