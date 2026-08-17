import tempfile
import unittest
from pathlib import Path

from mirror.storage import ReflectionRepository


class ReflectionRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repository = ReflectionRepository(Path(self.temp.name) / "mirror.db")

    def tearDown(self):
        self.temp.cleanup()

    def card(self, title=None):
        return {
            "reply": "一份由用户确认的反思卡",
            "emotions": [{"name": "自我怀疑", "evidence": ["不够好"]}],
            "candidate_connection": (
                {"title": title, "statement": "待确认连接", "evidence": ["不够好"], "uncertainty": "暂时观察"}
                if title
                else None
            ),
        }

    def test_companion_name_is_saved_separately_and_can_change(self):
        self.assertIsNone(self.repository.profile("u1"))
        self.assertEqual(self.repository.set_companion_name("u1", "晚风"), {"companion_name": "晚风", "age_group": "unknown"})
        self.assertEqual(self.repository.profile("u1"), {"companion_name": "晚风", "age_group": "unknown"})
        self.assertEqual(self.repository.set_companion_name("u1", "小镜"), {"companion_name": "小镜", "age_group": "unknown"})
        self.assertEqual(self.repository.set_companion_name("u1", "   ")["companion_name"], "Mirror")

    def test_only_public_card_fields_are_persisted_and_listed(self):
        card_id = self.repository.save_card("u1", "我不够好", "sort_together", self.card("比较时的自我评价"), True)
        records = self.repository.list("u1")
        self.assertEqual(records[0]["id"], card_id)
        self.assertNotIn("trace", str(records))
        self.assertNotIn("listener", str(records))
        self.assertTrue(self.repository.delete(card_id, "u1"))
        self.assertEqual(self.repository.list("u1"), [])

    def test_recurrence_requires_two_different_saved_cards(self):
        self.repository.save_card("u1", "第一次", "sort_together", self.card("比较时的自我评价"), True)
        self.assertEqual(self.repository.recurring_connections("u1"), [])
        self.repository.save_card("u1", "第二次", "sort_together", self.card("比较时的自我评价"), True)
        proposals = self.repository.recurring_connections("u1")
        self.assertEqual(len(proposals), 1)
        self.assertEqual(len(proposals[0]["evidence"]), 2)

    def test_unsaved_content_is_not_a_card(self):
        self.assertEqual(self.repository.list("u1"), [])
        self.assertEqual(self.repository.recurring_connections("u1"), [])

    def test_different_connections_are_not_merged(self):
        self.repository.save_card("u1", "第一次", "sort_together", self.card("比较时的自我评价"), True)
        self.repository.save_card("u1", "第二次", "sort_together", self.card("关系中的不确定"), True)
        self.assertEqual(self.repository.recurring_connections("u1"), [])


    def test_profile_can_keep_an_optional_age_group_for_safety_language(self):
        profile = self.repository.set_companion_name("u1", "晚风", age_group="minor")
        self.assertEqual(profile["age_group"], "minor")
        self.assertEqual(self.repository.profile("u1")["age_group"], "minor")


if __name__ == "__main__":
    unittest.main()
