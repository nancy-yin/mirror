from __future__ import annotations

import json
import os
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4
from urllib.parse import parse_qs, urlparse

from mirror.pending import PendingStore
from mirror.storage import ReflectionRepository
from mirror.workflow import MirrorWorkflow, VALID_INTENTS

ROOT = Path(__file__).resolve().parent.parent
STATIC_ROOT = ROOT / "static"


class MirrorHandler(SimpleHTTPRequestHandler):
    workflow: MirrorWorkflow
    repository: ReflectionRepository
    pending: PendingStore

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(STATIC_ROOT), **kwargs)

    def do_GET(self):
        parsed = urlparse(self.path)
        user_id = parse_qs(parsed.query).get("user_id", ["local-user"])[0][:80]
        if parsed.path == "/api/profile":
            return self._json(HTTPStatus.OK, {"profile": self.repository.profile(user_id)})
        if parsed.path == "/api/records":
            return self._json(HTTPStatus.OK, {"records": self.repository.list(user_id)})
        if parsed.path == "/api/review":
            proposals = self.repository.recurring_connections(user_id)
            if not proposals:
                return self._json(HTTPStatus.OK, {"reply": "还没有两张不同、已确认且已保存的反思卡可供回看。", "recurring_connection": None, "confirmation": None})
            proposal = proposals[0]
            review = self.pending.create_review(user_id, proposal)
            return self._json(
                HTTPStatus.OK,
                {
                    "reply": "你主动打开了回看。下面是你曾在不同反思卡中确认过的相似处；请你决定它是否贴近，不需要马上给自己下结论。",
                    "recurring_connection": proposal,
                    "confirmation": {
                        "event_id": review.review_id,
                        "stage": "recurrence",
                        "prompt": "这项回看接近你的体验吗？",
                        "allowed": ["confirmed", "rejected"],
                    },
                },
            )
        if parsed.path == "/":
            self.path = "/index.html"
        return super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/profile":
            payload = self._read_json()
            if payload is None:
                return
            try:
                user_id = str(payload.get("user_id", "local-user"))[:80]
                existing = self.repository.profile(user_id)
                age_group = str(payload.get("age_group", existing.get("age_group", "unknown") if existing else "unknown"))
                profile = self.repository.set_companion_name(
                    user_id,
                    str(payload.get("companion_name", "")),
                    age_group,
                )
                return self._json(HTTPStatus.OK, {"profile": profile})
            except ValueError as error:
                return self._json(HTTPStatus.BAD_REQUEST, {"error": str(error)})

        if parsed.path == "/api/reflect":
            payload = self._read_json()
            if payload is None:
                return
            try:
                message = str(payload.get("message", ""))
                user_id = str(payload.get("user_id", "local-user"))[:80]
                conversation_id = str(payload.get("conversation_id", ""))[:80] or str(uuid4())
                user_intent = str(payload.get("intent", ""))
                if user_intent not in VALID_INTENTS:
                    raise ValueError("请选择你此刻更需要的陪伴方式。")
                maximum = max(1, min(int(os.getenv("MIRROR_MAX_MODEL_CALLS", "20")), 100))
                remote = getattr(self.workflow.provider, "is_remote", False)
                allow_model = not remote or (not self.workflow.safety.is_crisis(message) and self.pending.reserve_model_call(conversation_id, maximum))
                profile = self.repository.profile(user_id)
                if not profile:
                    raise ValueError("请先给你的陪伴者取一个名字。")
                history = self.pending.context(conversation_id)
                continuation, still_open = self.workflow.continue_chat(
                    message, history, self.pending.has_open_loop(conversation_id), user_intent
                )
                result = self.workflow.start(
                    message,
                    user_intent,
                    history,
                    allow_model,
                    profile["companion_name"],
                    profile.get("age_group", "unknown"),
                    continuation or None,
                )
                if result.safety.risk_level in {"high", "elevated"}:
                    self.pending.clear_context(conversation_id)
                    return self._json(HTTPStatus.OK, self.workflow.initial_public(result, ""))
                self.pending.add_context(conversation_id, "user", message)
                self.pending.add_context(conversation_id, "assistant", result.reply)
                self.pending.set_open_loop(conversation_id, still_open or result.reply.count("？") == 1)
                return self._json(HTTPStatus.OK, self.workflow.initial_public(result, ""))
            except ValueError as error:
                return self._json(HTTPStatus.BAD_REQUEST, {"error": str(error)})

        if parsed.path == "/api/organize":
            payload = self._read_json()
            if payload is None:
                return
            return self._organize_turn(payload)

        if parsed.path == "/api/feedback":
            payload = self._read_json()
            if payload is None:
                return
            return self._handle_feedback(payload)

        if parsed.path == "/api/save":
            payload = self._read_json()
            if payload is None:
                return
            return self._save_event(payload)

        return self._json(HTTPStatus.NOT_FOUND, {"error": "未找到接口。"})

    def do_DELETE(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/local-data":
            user_id = parse_qs(parsed.query).get("user_id", [""])[0][:80]
            if not user_id:
                return self._json(HTTPStatus.BAD_REQUEST, {"error": "缺少本机资料标识。"})
            self.repository.delete_local_data(user_id)
            return self._json(HTTPStatus.OK, {"deleted": True})
        if parsed.path.startswith("/api/conversations/"):
            self.pending.clear_context(parsed.path.rsplit("/", 1)[-1][:80])
            return self._json(HTTPStatus.OK, {"cleared": True})
        if not parsed.path.startswith("/api/records/"):
            return self._json(HTTPStatus.NOT_FOUND, {"error": "未找到接口。"})
        try:
            record_id = int(parsed.path.rsplit("/", 1)[-1])
        except ValueError:
            return self._json(HTTPStatus.BAD_REQUEST, {"error": "无效记录编号。"})
        user_id = parse_qs(parsed.query).get("user_id", ["local-user"])[0][:80]
        return self._json(HTTPStatus.OK, {"deleted": self.repository.delete(record_id, user_id)})

    def _organize_turn(self, payload: dict):
        user_id = str(payload.get("user_id", "local-user"))[:80]
        conversation_id = str(payload.get("conversation_id", ""))[:80]
        message = str(payload.get("message", "")).strip()
        if not conversation_id or not message:
            return self._json(HTTPStatus.BAD_REQUEST, {"error": "这段内容已失效，请继续聊一会儿再整理。"})
        profile = self.repository.profile(user_id)
        if not profile:
            return self._json(HTTPStatus.BAD_REQUEST, {"error": "请先设置称呼。"})
        result = self.workflow.start(message, "sort_together", self.pending.context(conversation_id), False, profile["companion_name"], profile.get("age_group", "unknown"))
        if result.safety.risk_level in {"high", "elevated"}:
            self.pending.clear_context(conversation_id)
            return self._json(HTTPStatus.OK, self.workflow.initial_public(result, ""))
        turn = self.pending.create_turn(user_id, "sort_together", False, result, conversation_id)
        return self._json(HTTPStatus.OK, self.workflow.organize_public(result, turn.event_id))

    def _handle_feedback(self, payload: dict):
        user_id = str(payload.get("user_id", "local-user"))[:80]
        event_id = str(payload.get("event_id", ""))
        stage = str(payload.get("stage", ""))
        feedback = str(payload.get("feedback", ""))
        correction = str(payload.get("correction", ""))[:800]

        conversation_id = str(payload.get("conversation_id", ""))[:80]
        if stage == "reflection":
            turn = self.pending.get_turn(event_id, user_id, conversation_id)
            if not turn or turn.reflection_status != "unreviewed" or feedback not in {"confirmed", "rejected"}:
                return self._json(HTTPStatus.BAD_REQUEST, {"error": "这段整理已失效或无效。"})
            turn.reflection_status = feedback
            return self._json(HTTPStatus.OK, self.workflow.after_reflection_feedback(turn.result, feedback, event_id))

        if stage == "recurrence":
            review = self.pending.get_review(event_id, user_id)
            if not review or feedback not in {"confirmed", "rejected"}:
                return self._json(HTTPStatus.BAD_REQUEST, {"error": "这项回看已失效或无效。"})
            review.status = feedback
            reply = "谢谢你的确认。这只是一份可随时更正的回看，不会把它当作对你的固定定义。" if feedback == "confirmed" else "谢谢你调整我。这项回看不会被保留为你的结论。"
            return self._json(HTTPStatus.OK, {"reply": reply, "recurring_connection": None, "confirmation": None})

        turn = self.pending.get_turn(event_id, user_id, conversation_id)
        if not turn:
            return self._json(HTTPStatus.BAD_REQUEST, {"error": "这次确认已失效，请重新开始。"})
        if stage == "emotion":
            if turn.emotion_status != "unreviewed" or feedback not in {"confirmed", "corrected", "skipped"}:
                return self._json(HTTPStatus.BAD_REQUEST, {"error": "无效的情绪确认。"})
            turn.emotion_status = feedback
            response = self.workflow.after_emotion_feedback(turn.result, turn.user_intent, event_id, feedback, correction)
            self.pending.add_context(turn.conversation_id, "assistant", response["reply"])
            return self._json(HTTPStatus.OK, response)

        if stage == "connection":
            if turn.emotion_status != "confirmed" or turn.connection_status != "unreviewed" or feedback not in {"confirmed", "rejected"}:
                return self._json(HTTPStatus.BAD_REQUEST, {"error": "需要先确认感受，才能核对暂时观察。"})
            if not turn.result.candidate:
                return self._json(HTTPStatus.BAD_REQUEST, {"error": "当前没有可核对的暂时观察。"})
            turn.connection_status = feedback
            response = self.workflow.after_connection_feedback(turn.result, feedback, event_id)
            self.pending.add_context(turn.conversation_id, "assistant", response["reply"])
            return self._json(HTTPStatus.OK, response)

        return self._json(HTTPStatus.BAD_REQUEST, {"error": "无效的确认阶段。"})

    def _save_event(self, payload: dict):
        user_id = str(payload.get("user_id", "local-user"))[:80]
        event_id = str(payload.get("event_id", ""))
        conversation_id = str(payload.get("conversation_id", ""))[:80]
        turn = self.pending.get_turn(event_id, user_id, conversation_id)
        if not turn:
            return self._json(HTTPStatus.BAD_REQUEST, {"error": "这段内容已失效，请重新开始。"})
        if turn.save_requested:
            return self._json(HTTPStatus.BAD_REQUEST, {"error": "这段反思已经保存。"})
        if turn.reflection_status != "confirmed" and turn.emotion_status != "confirmed":
            return self._json(HTTPStatus.BAD_REQUEST, {"error": "请先确认这段整理，再决定是否保存。"})
        if turn.reflection_status != "confirmed" and turn.result.candidate and turn.connection_status != "confirmed":
            return self._json(HTTPStatus.BAD_REQUEST, {"error": "请先确认或拒绝暂时观察，再决定是否保存。"})
        candidate_confirmed = bool(turn.result.candidate and (turn.reflection_status == "confirmed" or turn.connection_status == "confirmed"))
        card_id = self.repository.save_card(
            user_id, turn.result.message, turn.user_intent,
            self.workflow.card_payload(turn.result, candidate_confirmed), candidate_confirmed,
        )
        turn.save_requested = True
        return self._json(HTTPStatus.OK, {
            "reply": "已保存这段反思。你可以在回看里查看或删除它。",
            "confirmation": None,
            "saved": True,
            "record_id": card_id,
        })

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > 12000:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "请求内容无效或过长。"})
            return None
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._json(HTTPStatus.BAD_REQUEST, {"error": "请求不是有效 JSON。"})
            return None

    def _json(self, status: HTTPStatus, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run(port: int = 8080) -> None:
    MirrorHandler.workflow = MirrorWorkflow()
    MirrorHandler.repository = ReflectionRepository(ROOT / "data" / "mirror.db")
    MirrorHandler.pending = PendingStore()
    server = ThreadingHTTPServer(("127.0.0.1", port), MirrorHandler)
    print(f"Mirror 正在运行：http://127.0.0.1:{port}")
    print("按 Ctrl+C 停止服务。")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nMirror 已停止。")
    finally:
        server.server_close()
