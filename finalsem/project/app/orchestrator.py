"""One patient message in, one response out.

Order of work for every message:
1. the red-flag rules scan everything the patient has said (they can only raise the risk);
2. a Red result stops the normal flow with a fixed urgent message (the model is not asked);
3. otherwise the active agent answers in JSON;
4. the final risk is max(rules, model, the level already reached in this consultation);
5. the router decides who speaks next, and on a switch the new agent opens at once;
6. the shared case summary is updated and everything is saved under the anonymous session ID.
"""
import json
import logging
import threading
from typing import Dict, List, Optional

from . import guard, rules
from .agents import AGENTS, Agent, COMMON_RULES, roster_text, routing_hint
from .config import Settings
from .llm import LLMBadReply, Provider, REPLY_SCHEMA, parse_json_reply
from .router import decide_next
from .schemas import (AgentReply, CaseSummary, ChatMessage, ChatResponse, Handoff, Risk)
from .store import Store

log = logging.getLogger("app.orchestrator")


class SessionNotFound(Exception):
    pass


class BadMessage(ValueError):
    """The patient's message cannot be used (empty or too long)."""


class Orchestrator:
    def __init__(self, store: Store, provider: Provider, settings: Settings,
                 agents: Optional[Dict[str, Agent]] = None):
        self.store = store
        self.provider = provider
        self.settings = settings
        self.agents = agents or AGENTS
        self.safety_net_added = 0  # replies where the code had to add the closing 'see a doctor' sentence
        self.guard_hits = 0  # sentences the output guard had to remove (a measure of prompt compliance)
        self._locks: Dict[str, threading.Lock] = {}
        self._turn = threading.local()  # which model answered during the current message

    # ---------------------------------------------------------------- public
    def start(self) -> ChatResponse:
        self._turn.provider = ""
        session_id = self.store.create_session("gp")
        agent = self.agents["gp"]
        greeting = ("Hello, I am the General Physician assistant. I can give a first-level opinion on "
                    "a health problem. Tell me what is bothering you, in your own words.")
        self.store.add_message(session_id, "agent", greeting, "gp", "Green")
        state = self.store.get_session(session_id)
        return self._response(session_id, [ChatMessage(role="agent", agent_id="gp", agent_name=agent.name, text=greeting)],
                              state["case"], "gp", Risk.GREEN, False, None, None, [])

    def handle(self, session_id: str, message: str) -> ChatResponse:
        # one message at a time per consultation, so two quick sends cannot overwrite each other
        lock = self._locks.setdefault(session_id, threading.Lock())
        with lock:
            return self._handle(session_id, message)

    def _handle(self, session_id: str, message: str) -> ChatResponse:
        self._turn.provider = ""
        text = (message or "").strip()
        if not text:
            raise BadMessage("Please type a message first.")
        if len(text) > self.settings.max_message_chars:
            raise BadMessage(f"Please keep each message under {self.settings.max_message_chars} characters.")
        state = self.store.get_session(session_id)
        if state is None:
            raise SessionNotFound(session_id)

        case: CaseSummary = state["case"]
        active = state["active_agent"]
        history = self.store.messages(session_id)
        patient_texts = [m["text"] for m in history if m["role"] == "patient"] + [text]

        # the consultation already ended in an emergency: repeat the message that was shown
        if state["escalated"]:
            shown = next((m["text"] for m in reversed(history) if m["role"] == "system"), self.urgent_text(False))
            return self._stopped(session_id, text, case, active, [], reuse_text=shown)

        found = rules.scan(patient_texts)
        if found.level == Risk.RED:
            return self._stopped(session_id, text, case, active, found.flags)

        out: List[ChatMessage] = []
        handoff: Optional[Handoff] = None
        # the level reached earlier in this consultation is a floor too, so risk never drops between turns
        level = max(found.level, Risk.parse(state["risk_level"]))

        reply = self._ask(self.agents[active], case, history, text, takeover=False)
        level = rules.combine(level, Risk.parse(reply.risk_level))
        case.merge(reply.case_update, active)
        if level == Risk.RED:
            return self._stopped(session_id, text, case, active, found.flags, speaker=active, model_flagged=True)
        reply_text = self._clean(reply.reply, bool(reply.case_update.advice_given))

        target = decide_next(active, reply.next_agent, case.agent_trail, self.agents)
        out.append(self._msg(active, reply_text))
        if target != active:
            handoff = Handoff(
                from_agent=active, from_name=self.agents[active].name,
                to_agent=target, to_name=self.agents[target].name,
                banner=f"Shifting you to the {self.agents[target].name}, who will take care of you from here.",
            )
            case.risk_level = level.label
            opener = self._ask(self.agents[target], case, history, text, takeover=True, previous_reply=reply_text,
                               previous_name=self.agents[active].name)
            level = rules.combine(level, Risk.parse(opener.risk_level))
            case.merge(opener.case_update, target)
            if level == Risk.RED:
                return self._stopped(session_id, text, case, target, found.flags, speaker=target, model_flagged=True)
            out.append(self._msg(target, self._clean(opener.reply, bool(opener.case_update.advice_given))))
            active = target

        case.risk_level = level.label
        self._persist(session_id, text, out, level)
        self.store.save_state(session_id, active, level.label, False, case)
        return self._response(session_id, out, case, active, level, False, None, handoff, found.flags)

    # --------------------------------------------------------------- helpers
    def _clean(self, text: str, gave_advice: bool = False) -> str:
        cleaned, removed = guard.clean(text)
        cleaned, added = guard.ensure_safety_net(cleaned, gave_advice)
        self.safety_net_added += int(added)
        self.guard_hits += removed
        if removed:
            log.warning("output guard removed %d sentence(s) naming a prescription drug or a dose", removed)
        return cleaned

    def _ask(self, agent: Agent, case: CaseSummary, history: List[Dict], latest: str, takeover: bool,
             previous_reply: str = "", previous_name: str = "") -> AgentReply:
        system = "\n\n".join([
            COMMON_RULES,
            "Roles you can hand over to (use the id):\n" + roster_text(),
            f"Your id is '{agent.id}'. Your role: {agent.prompt}",
        ])
        prompt = self._prompt(case, history, latest, takeover, agent, previous_reply, previous_name)
        last_error: Optional[Exception] = None
        for attempt in (1, 2):
            raw = self.provider.generate(system, [{"role": "user", "text": prompt}], REPLY_SCHEMA)
            self._turn.provider = getattr(self.provider, "last_used", getattr(self.provider, "name", ""))
            try:
                return AgentReply.model_validate(parse_json_reply(raw))
            except (LLMBadReply, ValueError) as exc:
                last_error = exc
                # only the length is logged: the reply may repeat what the patient wrote
                log.warning("bad agent reply (attempt %d) from %s: %s, %d characters", attempt, agent.id, exc, len(raw))
                prompt += "\n\nYour last answer was not valid. Return ONLY the JSON object that matches the schema."
        raise LLMBadReply(str(last_error))

    def _prompt(self, case: CaseSummary, history: List[Dict], latest: str, takeover: bool, agent: Agent,
                previous_reply: str, previous_name: str) -> str:
        recent = history[-self.settings.max_history_turns:]
        lines = []
        for m in recent:
            who = "Patient" if m["role"] == "patient" else self.agents.get(m.get("agent_id") or "gp", agent).name
            lines.append(f"{who}: {m['text']}")
        transcript = "\n".join(lines) if lines else "(no earlier messages)"
        parts = [
            "Case summary so far (JSON):", json.dumps(case.model_dump(), ensure_ascii=False),
            "Conversation so far:", transcript,
            f"Latest patient message: {latest}",
        ]
        if not takeover:
            hint = routing_hint(" ".join([m["text"] for m in history if m["role"] == "patient"] + [latest]))
            if hint and hint != agent.id:
                parts.append(f"Word-scan hint: the complaint looks like it belongs to the role with id '{hint}'. "
                             "Follow the hint unless the conversation clearly says otherwise.")
        if takeover:
            parts.append(f"{previous_name} has just replied: {previous_reply}")
            parts.append(
                "You have just taken over this case from another role. Open by saying in one short sentence "
                "what you have already understood from the case summary, then ask only what is still missing. "
                "Set next_agent to your own id.")
        return "\n".join(parts)

    def _stopped(self, session_id: str, text: str, case: CaseSummary, active: str, flags: List[str],
                 speaker: Optional[str] = None, model_flagged: bool = False,
                 reuse_text: Optional[str] = None) -> ChatResponse:
        """End the consultation with the fixed urgent message (Red)."""
        speaker = speaker or active
        crisis = rules.is_crisis(flags) or (speaker == "psych" and model_flagged)
        urgent = reuse_text or self.urgent_text(crisis)
        case.risk_level = Risk.RED.label
        msg = ChatMessage(role="system", agent_id=speaker, agent_name=self.agents[speaker].name, text=urgent)
        if reuse_text is None:
            self._persist(session_id, text, [msg], Risk.RED)
        self.store.save_state(session_id, speaker, Risk.RED.label, True, case)
        log.info("escalated to Red (rule flags=%s, model=%s)", flags, model_flagged)
        return self._response(session_id, [msg], case, speaker, Risk.RED, True, urgent, None, flags)

    def urgent_text(self, crisis: bool) -> str:
        if crisis:
            return (f"I am worried about your safety. Please reach out to a real person right now: tell someone you "
                    f"trust, or call {self.settings.crisis_line} or {self.settings.emergency_number}. "
                    "You do not have to face this alone. If you are also feeling physically unwell, go to the "
                    "nearest hospital.")
        return (f"This could be an emergency. Please go to the nearest hospital now, or call "
                f"{self.settings.emergency_number}. Do not wait for more chat.")

    def _persist(self, session_id: str, patient_text: str, out: List[ChatMessage], level: Risk) -> None:
        self.store.add_message(session_id, "patient", patient_text)
        for m in out:
            self.store.add_message(session_id, m.role, m.text, m.agent_id, level.label)

    def _msg(self, agent_id: str, text: str) -> ChatMessage:
        return ChatMessage(role="agent", agent_id=agent_id, agent_name=self.agents[agent_id].name, text=text.strip())

    def _response(self, session_id, messages, case, active, level, escalated, urgent, handoff, flags) -> ChatResponse:
        agent = self.agents[active]
        return ChatResponse(
            session_id=session_id, messages=messages, handoff=handoff, active_agent=active,
            active_agent_name=agent.name, active_specialty=agent.specialty, risk_level=level.label,
            escalated=escalated, urgent_message=urgent, flags=flags, case_summary=case,
            provider=getattr(self._turn, "provider", ""),  # empty when no model answered (for example a Red stop)
        )
