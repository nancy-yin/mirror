from __future__ import annotations

from dataclasses import dataclass, field
from uuid import uuid4

from mirror.models import ReflectionResult


@dataclass
class PendingTurn:
    event_id: str
    user_id: str
    user_intent: str
    save_requested: bool
    result: ReflectionResult
    conversation_id: str = ""
    emotion_status: str = "unreviewed"
    connection_status: str = "unreviewed"
    reflection_status: str = "unreviewed"


@dataclass
class PendingReview:
    review_id: str
    user_id: str
    proposal: dict
    status: str = "unreviewed"


class PendingStore:
    """仅保存当前服务进程中的待确认内容；未确认内容不会写入成长记录。"""

    def __init__(self) -> None:
        self.turns: dict[str, PendingTurn] = {}
        self.reviews: dict[str, PendingReview] = {}
        self.contexts: dict[str, list[dict]] = {}
        self.open_loops: dict[str, bool] = {}
        self.model_calls: dict[str, int] = {}

    def create_turn(self, user_id: str, user_intent: str, save_requested: bool, result: ReflectionResult, conversation_id: str = "") -> PendingTurn:
        turn = PendingTurn(str(uuid4()), user_id, user_intent, save_requested, result, conversation_id)
        self.turns[turn.event_id] = turn
        return turn

    def get_turn(self, event_id: str, user_id: str, conversation_id: str = "") -> PendingTurn | None:
        turn = self.turns.get(event_id)
        if not turn or turn.user_id != user_id:
            return None
        return turn if not conversation_id or turn.conversation_id == conversation_id else None

    def create_review(self, user_id: str, proposal: dict) -> PendingReview:
        review = PendingReview(str(uuid4()), user_id, proposal)
        self.reviews[review.review_id] = review
        return review

    def get_review(self, review_id: str, user_id: str) -> PendingReview | None:
        review = self.reviews.get(review_id)
        return review if review and review.user_id == user_id else None

    def context(self, conversation_id: str) -> list[dict]:
        return list(self.contexts.get(conversation_id, []))

    def add_context(self, conversation_id: str, role: str, content: str) -> None:
        if not conversation_id or role not in {"user", "assistant"}:
            return
        self.contexts.setdefault(conversation_id, []).append({"role": role, "content": content[:600]})
        self.contexts[conversation_id] = self.contexts[conversation_id][-8:]

    def has_open_loop(self, conversation_id: str) -> bool:
        return bool(self.open_loops.get(conversation_id))

    def set_open_loop(self, conversation_id: str, is_open: bool) -> None:
        if conversation_id:
            self.open_loops[conversation_id] = is_open

    def reserve_model_call(self, conversation_id: str, maximum: int) -> bool:
        used = self.model_calls.get(conversation_id, 0)
        if used >= maximum:
            return False
        self.model_calls[conversation_id] = used + 1
        return True

    def clear_context(self, conversation_id: str) -> None:
        self.contexts.pop(conversation_id, None)
        self.open_loops.pop(conversation_id, None)
        self.model_calls.pop(conversation_id, None)
