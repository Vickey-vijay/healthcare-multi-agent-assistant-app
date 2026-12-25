"""The router: decides which agent speaks next from the id an agent proposes."""
from typing import Dict, List

from .agents import Agent


def decide_next(current: str, proposed: str, trail: List[str], enabled: Dict[str, Agent]) -> str:
    """Return the agent that should speak next.

    The proposal is ignored (the current agent stays) when it is not a known role, or when it
    would send the case straight back to the agent we just came from, which stops ping-pong.
    """
    proposed = (proposed or "").strip().lower()
    if proposed not in enabled or proposed == current:
        return current
    if len(trail) >= 2 and trail[-2] == proposed and trail[-1] == current:
        return current
    return proposed
