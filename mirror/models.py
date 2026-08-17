from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TaskIntent:
    category: str
    priority: str
    required_agents: list[str]
    risk_level: str = "normal"


@dataclass
class ListenerReport:
    facts: list[str]
    summary: str
    possible_needs: list[str]
    clarification_question: str | None = None


@dataclass
class Emotion:
    name: str
    evidence: list[str]


@dataclass
class EmotionReport:
    emotions: list[Emotion] = field(default_factory=list)
    possible_triggers: list[str] = field(default_factory=list)
    uncertainty: str = "这只是基于当前表达的暂时观察，欢迎你更正。"


@dataclass
class ModelReflection:
    reply: str
    emotions: list[Emotion] = field(default_factory=list)


@dataclass
class CandidateConnection:
    title: str
    statement: str
    evidence: list[str]
    uncertainty: str = "这只是一个待你确认的连接，不是对你的定义。"


@dataclass
class SafetyReview:
    decision: str
    risk_level: str
    warnings: list[str] = field(default_factory=list)
    modifications: list[str] = field(default_factory=list)


@dataclass
class ReflectionResult:
    message: str
    reply: str
    intent: TaskIntent
    listener: ListenerReport | None
    emotion: EmotionReport | None
    safety: SafetyReview
    candidate: CandidateConnection | None = None
    trace: list[dict] = field(default_factory=list)
