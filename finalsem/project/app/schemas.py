"""Data shapes shared by the agents, the orchestrator and the API."""
from enum import IntEnum
from typing import List, Optional

from pydantic import BaseModel, Field


class Risk(IntEnum):
    """Risk levels ordered so that max() raises the level."""
    GREEN = 0
    AMBER = 1
    RED = 2

    @classmethod
    def parse(cls, value: object) -> "Risk":
        text = str(value or "").strip().upper()
        return {"GREEN": cls.GREEN, "AMBER": cls.AMBER, "RED": cls.RED}.get(text, cls.GREEN)

    @property
    def label(self) -> str:
        return self.name.capitalize()


class CaseSummary(BaseModel):
    """The one structured summary every agent reads and updates."""
    symptoms: List[str] = Field(default_factory=list)
    duration_severity: str = ""
    answers_given: List[str] = Field(default_factory=list)
    advice_given: List[str] = Field(default_factory=list)
    risk_level: str = "Green"
    agent_trail: List[str] = Field(default_factory=lambda: ["gp"])

    def merge(self, update: "CaseUpdate", agent_id: str) -> None:
        """Fold an agent's update into the summary without losing earlier content."""
        for item in update.symptoms:
            _add_unique(self.symptoms, item)
        if update.duration_severity.strip():
            self.duration_severity = update.duration_severity.strip()
        for item in update.answers_given:
            _add_unique(self.answers_given, item)
        for item in update.advice_given:
            _add_unique(self.advice_given, f"{agent_id}: {item.strip()}")
        if agent_id not in self.agent_trail[-1:]:
            self.agent_trail.append(agent_id)


def _add_unique(target: List[str], item: str) -> None:
    item = (item or "").strip()
    if item and item.lower() not in {t.lower() for t in target}:
        target.append(item)


class CaseUpdate(BaseModel):
    symptoms: List[str] = Field(default_factory=list)
    duration_severity: str = ""
    answers_given: List[str] = Field(default_factory=list)
    advice_given: List[str] = Field(default_factory=list)


class AgentReply(BaseModel):
    """What an agent must return: the text, who speaks next, the risk, the summary update."""
    reply: str
    next_agent: str
    risk_level: str = "Green"
    case_update: CaseUpdate = Field(default_factory=CaseUpdate)


class ChatMessage(BaseModel):
    role: str  # "patient", "agent" or "system"
    agent_id: Optional[str] = None
    agent_name: Optional[str] = None
    text: str


class Handoff(BaseModel):
    from_agent: str
    from_name: str
    to_agent: str
    to_name: str
    banner: str


class ChatRequest(BaseModel):
    session_id: str
    message: str


class ChatResponse(BaseModel):
    session_id: str
    messages: List[ChatMessage]
    handoff: Optional[Handoff] = None
    active_agent: str
    active_agent_name: str
    active_specialty: str
    risk_level: str
    escalated: bool = False
    urgent_message: Optional[str] = None
    flags: List[str] = Field(default_factory=list)
    provider: str = ""
    case_summary: CaseSummary
