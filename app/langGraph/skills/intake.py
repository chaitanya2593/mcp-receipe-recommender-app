"""Intake skill - glue for ``intake/SKILL.md`` (no MCP tools).

The extraction rules and JSON schema live in SKILL.md; this module supplies the
per-turn data. Validation of the extracted values happens in the graph.
"""

import json
from typing import Any

from langchain_core.runnables import Runnable

from ..agents import skill_chain
from .loader import Skill, load_skill


def skill() -> Skill:
    return load_skill("intake")


def task(message: str, stage: str, known: dict[str, Any], hike_names: list[str]) -> str:
    hikes = "\n".join(f"{i}. {name}" for i, name in enumerate(hike_names, 1)) or "(none yet)"
    return (
        f"Conversation stage: {stage}\n"
        f"Already known: {json.dumps(known)}\n"
        f"Suggested hikes:\n{hikes}\n\n"
        f"Hiker's message:\n{message}"
    )


def get_chain() -> Runnable[dict[str, Any], str]:
    return skill_chain(skill())
