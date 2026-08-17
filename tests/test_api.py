import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from mirror.pending import PendingStore
from mirror.provider import LocalProvider
from mirror.server import MirrorHandler, STATIC_ROOT
from mirror.storage import ReflectionRepository
from mirror.workflow import MirrorWorkflow


class MirrorApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        MirrorHandler.workflow = MirrorWorkflow(provider=LocalProvider())
        MirrorHandler.repository = ReflectionRepository(Path(self.temp.name) / "mirror.db")
        MirrorHandler.pending = PendingStore()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), MirrorHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.user = "test-user"
        self.conversation = "conversation-a"
        self.post("/api/profile", {"user_id": self.user, "companion_name": "晚风"})

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp.cleanup()

    def post(self, path, payload, expected=200):
        request = Request(self.base + path, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urlopen(request, timeout=3) as response:
                self.assertEqual(response.status, expected)
                return json.loads(response.read().decode())
        except HTTPError as error:
            self.assertEqual(error.code, expected)
            return json.loads(error.read().decode())

    def get(self, path):
        with urlopen(self.base + path, timeout=3) as response:
            return json.loads(response.read().decode())

    def delete(self, path):
        request = Request(self.base + path, method="DELETE")
        with urlopen(request, timeout=3) as response:
            return json.loads(response.read().decode())

    def test_user_requested_organize_confirm_save_and_review(self):
        message = "看到同事升职，我觉得自己不够好，也总怕自己落后。"
        chat = self.post("/api/reflect", {"message": message, "user_id": self.user, "conversation_id": self.conversation, "intent": "heard"})
        self.assertIsNone(chat["confirmation"])
        organized = self.post("/api/organize", {"message": message, "user_id": self.user, "conversation_id": self.conversation})
        self.assertEqual(organized["confirmation"]["stage"], "reflection")
        event_id = organized["confirmation"]["event_id"]
        confirmed = self.post("/api/feedback", {"event_id": event_id, "user_id": self.user, "conversation_id": self.conversation, "stage": "reflection", "feedback": "confirmed"})
        self.assertTrue(confirmed["can_save"])
        saved = self.post("/api/save", {"event_id": event_id, "user_id": self.user, "conversation_id": self.conversation})
        self.assertTrue(saved["saved"])
        records = self.get("/api/records?user_id=" + self.user)
        self.assertEqual(len(records["records"]), 1)
        self.assertNotIn("trace", str(records))
        self.assertTrue(records["records"][0]["candidate_confirmed"])

    def test_organize_confirmation_cannot_cross_conversation(self):
        message = "我总怕自己做得不够好。"
        organized = self.post("/api/organize", {"message": message, "user_id": self.user, "conversation_id": self.conversation})
        event_id = organized["confirmation"]["event_id"]
        rejected = self.post("/api/feedback", {"event_id": event_id, "user_id": self.user, "conversation_id": "conversation-b", "stage": "reflection", "feedback": "confirmed"}, expected=400)
        self.assertIn("失效", rejected["error"])

    def test_local_data_can_be_erased(self):
        self.delete("/api/local-data?user_id=" + self.user)
        self.assertIsNone(self.get("/api/profile?user_id=" + self.user)["profile"])
        self.assertEqual(self.get("/api/records?user_id=" + self.user)["records"], [])


    def test_short_follow_up_keeps_the_practical_context_instead_of_restarting(self):
        first = self.post("/api/reflect", {
            "message": "我刷课刷错了顺序，想整理笔记发现漏了一节课。",
            "user_id": self.user,
            "conversation_id": self.conversation,
            "intent": "heard",
        })
        self.assertIsNone(first["confirmation"])
        second = self.post("/api/reflect", {
            "message": "生气了",
            "user_id": self.user,
            "conversation_id": self.conversation,
            "intent": "heard",
        })
        self.assertTrue(any(word in second["reply"] for word in ("漏", "课", "笔记")))
        self.assertNotIn("你提到：生气了", second["reply"])
        self.assertNotIn("最让你卡住", second["reply"])
        self.assertIsNone(second["confirmation"])

    def test_minor_safeguarding_concern_is_not_saved_or_kept_in_context(self):
        self.post("/api/profile", {"user_id": "minor-user", "companion_name": "镜", "age_group": "minor"})
        response = self.post("/api/reflect", {
            "message": "同学威胁我，我不敢回家",
            "user_id": "minor-user",
            "conversation_id": "minor-safety",
            "intent": "heard",
        })
        self.assertIn("可信任的大人", response["reply"])
        self.assertEqual(MirrorHandler.pending.context("minor-safety"), [])
        self.assertEqual(self.get("/api/records?user_id=minor-user")["records"], [])

    def test_minor_crisis_is_not_sent_to_normal_chat_or_context(self):
        self.post("/api/profile", {"user_id": "minor-user", "companion_name": "镜", "age_group": "minor"})
        response = self.post("/api/reflect", {
            "message": "我想伤害自己，不想活了",
            "user_id": "minor-user",
            "conversation_id": "minor-crisis",
            "intent": "heard",
        })
        self.assertIn("可信任的大人", response["reply"])
        self.assertEqual(MirrorHandler.pending.context("minor-crisis"), [])
        self.assertIsNone(response["confirmation"])


if __name__ == "__main__":
    unittest.main()
