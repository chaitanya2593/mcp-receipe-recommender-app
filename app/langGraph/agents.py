"""Shared LangChain building blocks used as nodes in the LangGraph orchestration.

Tool-using agents are LangChain tool-calling AgentExecutors over MCP tools;
tool-less ones are plain LCEL chains. Everything is created lazily and cached
so importing this module does not require credentials or a running MCP server.

Every LLM step is a ``SKILL.md`` file in ``app/langGraph/skills/``;
``skill_agent`` turns one into a tool-calling agent (if it declares MCP
servers) and ``skill_chain`` into a plain chain (if it doesn't).
"""

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

from langchain.agents import AgentExecutor, create_tool_calling_agent
from langchain_core.messages import SystemMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool

from .config import get_llm, get_tools_for

if TYPE_CHECKING:  # skills import this module, so avoid a runtime cycle
    from .skills.loader import Skill

_cache: dict[str, object] = {}


def build_chain(system_prompt: str) -> Runnable[dict[str, Any], str]:
    # System prompts are literal (not templated): SKILL.md bodies contain JSON braces.
    prompt = ChatPromptTemplate.from_messages(
        [
            SystemMessage(content=system_prompt),
            ("human", "{input}"),
        ]
    )
    return prompt | get_llm() | StrOutputParser()


def build_tool_agent(system_prompt: str, tools: list[BaseTool]) -> AgentExecutor:
    prompt = ChatPromptTemplate.from_messages(
        [
            SystemMessage(content=system_prompt),
            ("human", "{input}"),
            ("placeholder", "{agent_scratchpad}"),
        ]
    )
    agent = create_tool_calling_agent(get_llm(), tools, prompt)
    return AgentExecutor(agent=agent, tools=tools, verbose=True, max_iterations=8)


def cached_chain(key: str, system_prompt: str) -> Runnable[dict[str, Any], str]:
    if key not in _cache:
        _cache[key] = build_chain(system_prompt)
    chain = _cache[key]
    assert isinstance(chain, Runnable)
    return chain


async def cached_tool_agent(
    key: str, system_prompt: str, load_tools: Callable[[], Awaitable[list[BaseTool]]]
) -> AgentExecutor:
    if key not in _cache:
        _cache[key] = build_tool_agent(system_prompt, await load_tools())
    agent = _cache[key]
    assert isinstance(agent, AgentExecutor)
    return agent


async def skill_agent(skill: "Skill") -> AgentExecutor:
    """Tool-calling agent for a SKILL.md that declares MCP servers."""
    if not skill.uses_tools:
        raise ValueError(f"Skill {skill.name!r} declares no mcp_servers; use skill_chain")

    async def load_tools() -> list[BaseTool]:
        return await get_tools_for(skill.mcp_servers, skill.allowed_tools)

    return await cached_tool_agent(f"skill:{skill.name}", skill.instructions, load_tools)


def skill_chain(skill: "Skill") -> Runnable[dict[str, Any], str]:
    """Plain LLM chain for a SKILL.md without MCP servers."""
    if skill.uses_tools:
        raise ValueError(f"Skill {skill.name!r} declares mcp_servers; use skill_agent")
    return cached_chain(f"skill:{skill.name}", skill.instructions)
