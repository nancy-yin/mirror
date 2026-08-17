from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from pathlib import Path


class ReflectionRepository:
    """只持久化用户主动保存且已经确认的反思卡；不保存内部推理轨迹。"""

    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS profiles (
                    user_id TEXT PRIMARY KEY,
                    companion_name TEXT NOT NULL,
                    age_group TEXT NOT NULL DEFAULT 'unknown',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            columns = {row[1] for row in connection.execute("PRAGMA table_info(profiles)")}
            if "age_group" not in columns:
                connection.execute("ALTER TABLE profiles ADD COLUMN age_group TEXT NOT NULL DEFAULT 'unknown'")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS reflection_cards (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    source_text TEXT NOT NULL,
                    user_intent TEXT NOT NULL,
                    reply TEXT NOT NULL,
                    emotions_json TEXT NOT NULL,
                    candidate_json TEXT,
                    candidate_confirmed INTEGER NOT NULL DEFAULT 0
                )
                """
            )

    def _connect(self):
        return sqlite3.connect(self.database_path)

    def profile(self, user_id: str) -> dict | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT companion_name, age_group FROM profiles WHERE user_id = ?", (user_id,)
            ).fetchone()
        return {"companion_name": row[0], "age_group": row[1]} if row else None

    def set_companion_name(self, user_id: str, companion_name: str, age_group: str = "unknown") -> dict:
        name = companion_name.strip()[:20] or "Mirror"
        if age_group not in {"unknown", "minor", "adult"}:
            raise ValueError("年龄段设置无效。")
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO profiles (user_id, companion_name, age_group) VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    companion_name = excluded.companion_name,
                    age_group = excluded.age_group,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (user_id, name, age_group),
            )
        return {"companion_name": name, "age_group": age_group}

    def save_card(self, user_id: str, source_text: str, user_intent: str, card: dict, candidate_confirmed: bool) -> int:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO reflection_cards
                (user_id, source_text, user_intent, reply, emotions_json, candidate_json, candidate_confirmed)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    source_text,
                    user_intent,
                    card["reply"],
                    json.dumps(card["emotions"], ensure_ascii=False),
                    json.dumps(card.get("candidate_connection"), ensure_ascii=False)
                    if card.get("candidate_connection")
                    else None,
                    int(candidate_confirmed),
                ),
            )
            return int(cursor.lastrowid)

    def list(self, user_id: str) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, created_at, source_text, user_intent, reply, emotions_json, candidate_json, candidate_confirmed
                FROM reflection_cards WHERE user_id = ? ORDER BY id DESC
                """,
                (user_id,),
            ).fetchall()
        return [
            {
                "id": row[0],
                "created_at": row[1],
                "source_text": row[2],
                "user_intent": row[3],
                "reply": row[4],
                "emotions": json.loads(row[5]),
                "candidate_connection": json.loads(row[6]) if row[6] else None,
                "candidate_confirmed": bool(row[7]),
            }
            for row in rows
        ]

    def recurring_connections(self, user_id: str) -> list[dict]:
        groups: dict[str, list[dict]] = defaultdict(list)
        for card in self.list(user_id):
            candidate = card["candidate_connection"]
            if card["candidate_confirmed"] and candidate:
                groups[candidate["title"]].append(card)

        proposals = []
        for title, cards in groups.items():
            if len({card["id"] for card in cards}) < 2:
                continue
            proposals.append(
                {
                    "title": title,
                    "evidence": [
                        {
                            "card_id": card["id"],
                            "created_at": card["created_at"],
                            "source_text": card["source_text"][:180],
                        }
                        for card in cards
                    ],
                    "uncertainty": "这些是你在不同反思卡中确认过的相似处，不构成对你的固定定义。",
                }
            )
        return proposals

    def delete_local_data(self, user_id: str) -> None:
        with self._connect() as connection:
            connection.execute("DELETE FROM reflection_cards WHERE user_id = ?", (user_id,))
            connection.execute("DELETE FROM profiles WHERE user_id = ?", (user_id,))

    def delete(self, record_id: int, user_id: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM reflection_cards WHERE id = ? AND user_id = ?",
                (record_id, user_id),
            )
            return cursor.rowcount == 1
