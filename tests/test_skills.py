"""Tests for SKILL.md loading and skill -> agent/chain wiring (MCP + LLM mocked)."""
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.langGraph import agents, config
from app.langGraph.skills.loader import SKILLS_DIR, SkillError, discover_skills, parse_skill

P = Path("SKILL.md")


def _md(front: str, body: str = "# Do things\nReturn {\"ok\": true}.") -> str:
    return f"---\n{front}\n---\n{body}\n"


class TestParseSkill:
    def test_parses_frontmatter_and_body(self):
        s = parse_skill(_md("name: x\ndescription: does x\nmetadata:\n  mcp-servers: osm\n  allowed-tools: \"a b\""), P)
        assert (s.name, s.description, s.mcp_servers, s.allowed_tools) == ("x", "does x", ("osm",), ("a", "b"))
        assert s.instructions.startswith("# Do things") and s.uses_tools

    def test_tool_less_skill(self):
        s = parse_skill(_md("name: x\ndescription: d"), P)
        assert s.mcp_servers == () and s.allowed_tools is None and not s.uses_tools

    @pytest.mark.parametrize(
        "text",
        [
            "no frontmatter",
            "---\nname: x\n",  # unterminated
            _md("name: x"),  # no description
            _md("name: x\ndescription: d", body=""),
            _md("name: x\ndescription: d\nmetadata:\n  mcp-servers: [osm]"),  # not a string
            _md("name: x\ndescription: d\nmetadata:\n  allowed-tools: a"),  # tools without servers
            _md("name: Bad_Name\ndescription: d"),
            _md("name: x\ndescription: d\nmetadata: oops"),
            _md("name: [unclosed"),
        ],
    )
    def test_rejects_malformed(self, text: str):
        with pytest.raises(SkillError):
            parse_skill(text, P)

    def test_name_must_match_directory(self, tmp_path: Path):
        (tmp_path / "other").mkdir()
        (tmp_path / "other" / "SKILL.md").write_text(_md("name: same\ndescription: d"))
        with pytest.raises(SkillError, match="directory"):
            discover_skills(tmp_path)


class TestProjectSkills:
    def test_all_skills_present(self):
        assert set(discover_skills(SKILLS_DIR)) == {
            "intake", "weather-check", "hike-planner", "restaurant-finder", "recipe-finder"
        }

    def test_declared_servers_exist(self):
        for skill in discover_skills(SKILLS_DIR).values():
            assert set(skill.mcp_servers) <= set(config.MCP_SERVERS), skill.name

    def test_skill_wiring(self):
        skills = discover_skills(SKILLS_DIR)
        assert skills["hike-planner"].mcp_servers == ("hikes",)
        assert skills["hike-planner"].allowed_tools == ("find_hikes",)
        assert "list_pois" in (skills["restaurant-finder"].allowed_tools or ())
        assert not skills["recipe-finder"].uses_tools
        assert not skills["intake"].uses_tools
        assert skills["weather-check"].allowed_tools == ("get_city_coordinates", "get_forecast")


def _tool(name: str) -> MagicMock:
    t = MagicMock()
    t.name = name
    return t


class TestToolsFor:
    @pytest.mark.asyncio
    async def test_allowlist_filters_and_orders(self):
        loader = AsyncMock(side_effect=lambda s: {"osm": [_tool("a"), _tool("b")], "hikes": [_tool("c")]}[s])
        with patch.object(config, "get_server_tools", loader):
            tools = await config.get_tools_for(("osm", "hikes"), ("c", "a"))
        assert [t.name for t in tools] == ["c", "a"]

    @pytest.mark.asyncio
    async def test_missing_allowlisted_tool_fails_loudly(self):
        with patch.object(config, "get_server_tools", AsyncMock(return_value=[_tool("a")])):
            with pytest.raises(ValueError, match="renamed_tool"):
                await config.get_tools_for(("osm",), ("renamed_tool",))

    @pytest.mark.asyncio
    async def test_unknown_server_rejected(self):
        with pytest.raises(ValueError, match="Unknown MCP server"):
            await config.get_server_tools("nope")


class TestSkillRunnables:
    def test_skill_chain_keeps_json_braces_literal(self):
        skill = parse_skill(_md("name: t\ndescription: d"), P)
        with patch.object(agents, "get_llm", return_value=MagicMock()), patch.dict(agents._cache, clear=True):
            chain = agents.skill_chain(skill)
        prompt = chain.first  # type: ignore[attr-defined]
        assert prompt.input_variables == ["input"]
        assert '{"ok": true}' in prompt.format_messages(input="hi")[0].content

    @pytest.mark.asyncio
    async def test_kind_mismatch_rejected(self):
        tool_skill = parse_skill(_md("name: t\ndescription: d\nmetadata:\n  mcp-servers: osm"), P)
        plain_skill = parse_skill(_md("name: p\ndescription: d"), P)
        with pytest.raises(ValueError):
            agents.skill_chain(tool_skill)
        with pytest.raises(ValueError):
            await agents.skill_agent(plain_skill)
