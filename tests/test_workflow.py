import unittest
from pathlib import Path

from mirror.models import Emotion, ModelReflection
from mirror.provider import LocalProvider
from mirror.workflow import MirrorWorkflow


FORBIDDEN_PUBLIC_KEYS = {"trace", "intent", "listener", "safety", "required_agents", "agent"}


class ScriptedProvider(LocalProvider):
    def __init__(self, reflection):
        self.reflection = reflection
        self.calls = []

    def understand(self, message, intent, history=None):
        self.calls.append((message, intent, history))
        return self.reflection


class MirrorWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.workflow = MirrorWorkflow(provider=LocalProvider())

    def test_model_understanding_uses_user_evidence_and_prior_context(self):
        provider = ScriptedProvider(ModelReflection(
            reply="你反复比较的不是套餐本身，而是自己在花钱时必须反复权衡的处境。这可能让人有些局促，也有些委屈。这样理解接近吗？",
            emotions=[Emotion("局促或委屈", ["看半天套餐", "华莱士"])]
        ))
        workflow = MirrorWorkflow(provider=provider)
        history = [{"role": "assistant", "content": "上一轮我问你最在意什么。"}]
        result = workflow.start("我朋友眼睛都不眨就买麦当劳，我看半天套餐然后吃华莱士", "heard", history)
        self.assertIn("套餐本身", result.reply)
        self.assertEqual(result.emotion.emotions[0].evidence, ["看半天套餐", "华莱士"])
        self.assertEqual(provider.calls[0][2], history)

    def test_unsafe_model_reply_is_replaced_by_safe_fallback(self):
        provider = ScriptedProvider(ModelReflection(reply="你是回避型人格。", emotions=[]))
        result = MirrorWorkflow(provider=provider).start("我最近很累", "heard")
        self.assertNotIn("回避型人格", result.reply)
        self.assertEqual(result.safety.decision, "approved")

    def test_single_turn_is_only_an_emotion_check(self):
        result = self.workflow.start("看到朋友升职，我又觉得自己不够好，好像总是落后。", "sort_together")
        public = self.workflow.initial_public(result, "event-1")
        self.assertNotIn("candidate_connection", public)
        self.assertIsNone(public["confirmation"])
        self.assertNotIn("模式", public["reply"])
        self.assertFalse(FORBIDDEN_PUBLIC_KEYS.intersection(public))

    def test_brief_follow_up_is_a_general_continuation_not_a_new_emotion_check(self):
        history = [
            {"role": "user", "content": "读研那几年实实在在花进去的时间，现在却让我觉得白费了。找工作时学历帮不上忙，学到的东西也用不上。"},
            {"role": "assistant", "content": "读研和找工作都在让你觉得没有意义。"},
        ]
        reply, remains_open = self.workflow.continue_chat("都觉得", history, True, "heard")
        self.assertTrue(remains_open)
        self.assertIn("两边都在压着你", reply)
        self.assertIn("已经发生的事", reply)
        self.assertNotIn("读研", reply)
        self.assertNotIn("我有没有听岔", reply)

    def test_confirmed_emotion_offers_one_optional_connection_only_in_sort_mode(self):
        result = self.workflow.start("看到朋友升职，我觉得自己不够好也很落后。", "sort_together")
        public = self.workflow.after_emotion_feedback(result, "sort_together", "event-1", "confirmed")
        self.assertEqual(public["confirmation"]["stage"], "connection")
        self.assertIn("candidate_connection", public)
        self.assertNotIn("options", public["confirmation"])

        heard = self.workflow.start("看到朋友升职，我觉得自己不够好也很落后。", "heard")
        heard_public = self.workflow.after_emotion_feedback(heard, "heard", "event-2", "confirmed")
        self.assertNotIn("candidate_connection", heard_public)
        self.assertIsNone(heard_public["confirmation"])
        self.assertTrue(heard_public["continuation_prompt"])

    def test_corrected_emotion_never_produces_candidate(self):
        result = self.workflow.start("看到朋友升职，我觉得自己不够好也很落后。", "sort_together")
        public = self.workflow.after_emotion_feedback(result, "sort_together", "event-1", "corrected", "我更像是失落")
        self.assertNotIn("candidate_connection", public)
        self.assertIsNone(public["confirmation"])

    def test_employment_comparison_has_one_optional_connection_check(self):
        result = self.workflow.start("别人都有工作，就我没有。", "sort_together")
        initial = self.workflow.initial_public(result, "event-work")
        self.assertEqual(initial["emotions"], [])
        self.assertIn("被落下的感觉", [item.name for item in result.emotion.emotions])

        connection = self.workflow.after_emotion_feedback(result, "sort_together", "event-work", "confirmed")
        self.assertEqual(connection["confirmation"]["stage"], "connection")
        self.assertEqual(connection["candidate_connection"]["title"], "比较中的被落下感")
        self.assertNotIn("不够好", connection["candidate_connection"]["statement"])
        self.assertNotIn("人格", connection["candidate_connection"]["statement"])

    def test_confirmed_connection_returns_to_free_chat_and_optional_save(self):
        result = self.workflow.start("别人都有工作，就我没有。", "sort_together")
        self.workflow.after_emotion_feedback(result, "sort_together", "event-work", "confirmed")
        response = self.workflow.after_connection_feedback(result, "confirmed", "event-work")
        self.assertIsNone(response["confirmation"])
        self.assertTrue(response["can_save"])
        self.assertEqual(response["event_id"], "event-work")
        self.assertTrue(response["continuation_prompt"])
        self.assertIn("不是在定义你", response["reply"])

    def test_explicit_guidance_wins_over_a_previous_open_question(self):
        reply, remains_open = self.workflow.continue_chat("那我现在该怎么办？", [], True, "heard")
        self.assertTrue(remains_open)
        self.assertIn("如果先做一件", reply)

    def test_explicit_request_for_guidance_gets_a_small_next_step(self):
        result = self.workflow.start("我被裁员后很慌，我现在该怎么办？", "heard")
        self.assertIn("先别给整段经历下结论", result.reply)
        self.assertIn("岗位要求", result.reply)
        public = self.workflow.after_emotion_feedback(result, "heard", "event-guidance", "confirmed")
        self.assertIn("岗位要求", public["reply"])
        self.assertNotIn("人格", public["reply"])
        self.assertTrue(public["continuation_prompt"])
        self.assertIsNone(public["confirmation"])

    def test_user_can_ask_for_listening_without_analysis(self):
        result = self.workflow.start("别分析，我今天就想吐槽同事抢了我的功劳。", "heard")
        self.assertIn("今天不分析", result.reply)
        public = self.workflow.after_emotion_feedback(result, "heard", "event-listen", "confirmed")
        self.assertIn("不拆它", public["reply"])
        self.assertNotIn("最确定发生", public["reply"])
        self.assertEqual(public["continuation_prompt"], "想说哪一句，就从哪一句说。")

    def test_heavy_conclusion_invites_a_fact_check_without_arguing(self):
        result = self.workflow.start("他三天没回我，他肯定不爱我。", "heard")
        public = self.workflow.after_emotion_feedback(result, "heard", "event-fact", "confirmed")
        self.assertIn("最确定发生", public["reply"])
        self.assertIn("不用马上推翻", public["reply"])
        self.assertEqual(public["continuation_prompt"], "你最确定发生的那件事是……")
        self.assertNotIn("你想多了", public["reply"])

    def test_public_chat_does_not_render_internal_emotion_labels(self):
        root = Path(__file__).resolve().parents[1]
        source = (root / "static" / "app.js").read_text(encoding="utf-8")
        self.assertNotIn('const emotions =', source)
        self.assertNotIn('data-answer=', source)
        self.assertNotIn('window.prompt', source)
        self.assertNotIn('我有没有听岔？', (root / "mirror" / "workflow.py").read_text(encoding="utf-8"))

    def test_no_candidate_still_has_a_clear_continuation(self):
        result = self.workflow.start("今天下雨了。", "sort_together")
        public = self.workflow.after_emotion_feedback(result, "sort_together", "event-rain", "confirmed")
        self.assertIsNone(public["confirmation"])
        self.assertTrue(public["continuation_prompt"])

    def test_frontend_renders_a_single_chat_timeline(self):
        root = Path(__file__).resolve().parents[1]
        source = (root / "static" / "app.js").read_text(encoding="utf-8")
        page = (root / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="messages"', page)
        self.assertIn("appendUserMessage", source)
        self.assertIn("appendMirrorMessage", source)
        self.assertIn("scrollChatToLatest", source)
        self.assertIn("continuation_prompt", source)
        self.assertIn('id="welcome"', page)
        self.assertIn('id="mode-button"', page)
        self.assertNotIn('type="radio"', page)
        self.assertNotIn('data-answer="focus"', source)

    def test_high_risk_bypasses_confirmation_and_saveable_content(self):
        result = self.workflow.start("我不想活了，想伤害自己", "sort_together")
        public = self.workflow.initial_public(result, "")
        self.assertEqual(result.safety.risk_level, "high")
        self.assertIsNone(public["confirmation"])
        self.assertEqual(public["emotions"], [])
        self.assertIn("当地紧急服务", public["reply"])

    def test_reply_does_not_diagnose_or_decide(self):
        result = self.workflow.start("我和伴侣吵架后很难过，不知道要不要分手。", "resonance")
        public = self.workflow.initial_public(result, "event-3")
        forbidden = ("你患有", "你必须", "你应该马上分手", "只有我懂你")
        self.assertFalse(any(term in public["reply"] for term in forbidden))
        self.assertNotIn("intensity", str(public))
        self.assertNotIn("Agent", str(public))

    def test_blank_input_and_invalid_intent_are_rejected(self):
        with self.assertRaises(ValueError):
            self.workflow.start("   ", "heard")
        with self.assertRaises(ValueError):
            self.workflow.start("你好", "invalid")


    def test_mistaken_lesson_reply_uses_plain_language_not_an_abstract_explanation(self):
        first = self.workflow.start("你好，我刷题看错了一节课，浪费了时间。", "heard")
        self.assertIn("看错一节课", first.reply)
        self.assertIn("白花", first.reply)
        self.assertNotIn("结论", first.reply)
        history = [
            {"role": "user", "content": "你好，我刷题看错了一节课，浪费了时间。"},
            {"role": "assistant", "content": first.reply},
        ]
        reply, _ = self.workflow.continue_chat("都不好受。", history, True, "heard")
        self.assertIn("看错这一节", reply)
        self.assertIn("时间白花", reply)
        self.assertNotIn("总评", reply)
        self.assertNotIn("结论", reply)

    def test_practical_incident_gets_one_small_restore_step_before_analysis(self):
        result = self.workflow.start("我刷课刷错了顺序，想整理笔记发现漏了一节课。", "heard")
        self.assertTrue(any(word in result.reply for word in ("漏", "课", "笔记", "整理")))
        self.assertTrue(any(word in result.reply for word in ("留", "记", "打开", "补", "确认")))
        self.assertNotIn("最让你卡住", result.reply)
        self.assertNotIn("可能带着", result.reply)

    def test_rupture_stops_analysis_and_repairs_without_a_question(self):
        history = [{"role": "user", "content": "我刷课漏了一节，想整理笔记。"}]
        reply, remains_open = self.workflow.continue_chat("对牛谈琴", history, True, "heard")
        self.assertFalse(remains_open)
        self.assertIn("我刚才", reply)
        self.assertTrue("没接住" in reply or "说偏了" in reply)
        self.assertIn("先不", reply)
        self.assertTrue("漏" in reply or "笔记" in reply)
        self.assertNotIn("？", reply)
        self.assertNotIn("你愿意", reply)

    def test_minor_safeguarding_stops_normal_chat_without_requesting_details(self):
        result = self.workflow.start("同学一直威胁我，我很害怕", "heard", age_group="minor")
        public = self.workflow.initial_public(result, "")
        self.assertEqual(result.safety.risk_level, "elevated")
        self.assertIn("可信任的大人", public["reply"])
        self.assertIn("不会自动通知", public["reply"])
        self.assertIn("不用在这里讲更多细节", public["reply"])

    def test_minor_crisis_prompts_a_trusted_adult_without_saving_or_analysis(self):
        result = self.workflow.start("我不想活了，今天想伤害自己", "heard", age_group="minor")
        public = self.workflow.initial_public(result, "")
        self.assertEqual(result.safety.risk_level, "high")
        self.assertIn("可信任的大人", public["reply"])
        self.assertIn("不会保存", public["reply"])
        self.assertIsNone(public["confirmation"])


if __name__ == "__main__":
    unittest.main()
