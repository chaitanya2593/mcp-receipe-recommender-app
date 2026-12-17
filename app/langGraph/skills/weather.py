"""Weather check skill - glue for ``weather-check/SKILL.md`` (Weather MCP)."""

from langchain.agents import AgentExecutor

from ..agents import skill_agent
from .loader import Skill, load_skill


def skill() -> Skill:
    return load_skill("weather-check")


def task(place: str) -> str:
    return f"Place: {place}"


async def get_agent() -> AgentExecutor:
    return await skill_agent(skill())
