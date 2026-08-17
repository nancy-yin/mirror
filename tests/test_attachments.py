import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class AttachmentUiTests(unittest.TestCase):
    def setUp(self):
        self.page = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
        self.script = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
        self.style = (ROOT / "static" / "styles.css").read_text(encoding="utf-8")

    def test_chat_has_image_voice_and_two_sided_avatars(self):
        self.assertIn('id="image-button"', self.page)
        self.assertIn('id="voice-button"', self.page)
        self.assertIn('navigator.mediaDevices.getUserMedia', self.script)
        self.assertIn('SpeechRecognition || window.webkitSpeechRecognition', self.script)
        self.assertIn('message-avatar user-avatar', self.script)
        self.assertIn('message-avatar mirror-avatar', self.script)
        self.assertIn('.message-avatar', self.style)

    def test_attachments_are_not_uploaded_or_sent_to_reflection_api(self):
        self.assertNotIn('/api/upload', self.script)
        self.assertNotIn('attachments})', self.script)
        self.assertIn('不上传、不保存，也不会自动分析', self.script)
        self.assertIn('clearPendingAttachments(false)', self.script)

    def test_attachments_are_user_selected_and_removable(self):
        self.assertIn('accept="image/jpeg,image/png,image/webp,image/gif"', self.page)
        self.assertIn('data-remove', self.script)
        self.assertIn('单个附件请控制在 5MB 以内', self.script)
        self.assertIn('一次最多发送两份附件', self.script)


    def test_welcome_wording_is_clear_and_enter_preference_is_available(self):
        self.assertIn("你想怎么称呼这位陪伴者？", self.page)
        self.assertNotIn("它想被你怎么称呼？", self.page)
        self.assertIn('id="enter-to-send"', self.page)
        self.assertIn("event.isComposing", self.script)
        self.assertIn("event.shiftKey", self.script)
        self.assertIn("localStorage", self.script)


if __name__ == "__main__":
    unittest.main()
