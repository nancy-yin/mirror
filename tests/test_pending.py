import unittest

from mirror.pending import PendingStore
from mirror.provider import LocalProvider
from mirror.workflow import MirrorWorkflow


class PendingStoreTests(unittest.TestCase):
    def setUp(self):
        self.store = PendingStore()
        self.workflow = MirrorWorkflow(provider=LocalProvider())

    def test_feedback_is_bound_to_the_same_user(self):
        result = self.workflow.start("我很累", "heard")
        turn = self.store.create_turn("user-a", "heard", False, result)
        self.assertIsNotNone(self.store.get_turn(turn.event_id, "user-a"))
        self.assertIsNone(self.store.get_turn(turn.event_id, "user-b"))

    def test_context_is_bounded_and_clearable(self):
        for number in range(10):
            self.store.add_context("chat-1", "user", f"message-{number}")
        self.assertEqual(len(self.store.context("chat-1")), 8)
        self.assertTrue(self.store.reserve_model_call("chat-1", 1))
        self.assertFalse(self.store.reserve_model_call("chat-1", 1))
        self.store.clear_context("chat-1")
        self.assertEqual(self.store.context("chat-1"), [])
        self.assertTrue(self.store.reserve_model_call("chat-1", 1))

    def test_confirmation_is_separate_from_save_preference(self):
        result = self.workflow.start("我很累", "heard")
        turn = self.store.create_turn("user-a", "heard", False, result)
        self.assertFalse(turn.save_requested)
        self.assertEqual(turn.emotion_status, "unreviewed")


if __name__ == "__main__":
    unittest.main()
