"""Load skills defined as ``skills/<name>/SKILL.md`` files (Agent Skills format).

A SKILL.md has YAML frontmatter followed by a markdown body. Project-specific
fields go under ``metadata`` (string values, space-separated lists), keeping the
files valid against the Agent Skills spec:

    ---
    name: hike-planner               # must match the directory name
    description: What the skill does and when to use it.
    metadata:
      mcp-servers: "hikes"           # MCP servers whose tools the skill may use
      allowed-tools: "find_hikes"    # optional allowlist; omit for all their tools
    ---
    # Instructions (used as the agent's system prompt)

Skills with no ``mcp-servers`` run as plain LLM chains; the rest run as
tool-calling agents over the listed MCP tools.
"""

import re

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

import yaml

SKILLS_DIR = Path(__file__).resolve().parent
SKILL_FILE = "SKILL.md"
_NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


class SkillError(ValueError):
    """A SKILL.md file is missing or malformed."""


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    instructions: str
    mcp_servers: tuple[str, ...]
    allowed_tools: Optional[tuple[str, ...]]
    path: Path

    @property
    def uses_tools(self) -> bool:
        return bool(self.mcp_servers)


def _word_list(metadata: dict[str, Any], key: str, path: Path) -> Optional[tuple[str, ...]]:
    value = metadata.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise SkillError(f"{path}: metadata '{key}' must be a space-separated string")
    return tuple(value.split())


def parse_skill(text: str, path: Path) -> Skill:
    if not text.startswith("---"):
        raise SkillError(f"{path}: missing YAML frontmatter")
    parts = text.split("---", 2)
    if len(parts) < 3:
        raise SkillError(f"{path}: unterminated YAML frontmatter")
    try:
        meta = yaml.safe_load(parts[1]) or {}
    except yaml.YAMLError as exc:
        raise SkillError(f"{path}: invalid YAML frontmatter: {exc}") from exc
    if not isinstance(meta, dict):
        raise SkillError(f"{path}: frontmatter must be a mapping")

    name = str(meta.get("name") or "").strip()
    description = str(meta.get("description") or "").strip()
    instructions = parts[2].strip()
    if not name or not description:
        raise SkillError(f"{path}: 'name' and 'description' are required")
    if not instructions:
        raise SkillError(f"{path}: instructions body is empty")

    if not _NAME_RE.match(name):
        raise SkillError(f"{path}: name {name!r} must be lowercase letters, digits and hyphens")
    if path.parent.name != name and path.parent != Path("."):
        raise SkillError(f"{path}: name {name!r} must match its directory {path.parent.name!r}")

    metadata = meta.get("metadata") or {}
    if not isinstance(metadata, dict):
        raise SkillError(f"{path}: 'metadata' must be a mapping")
    allowed = _word_list(metadata, "allowed-tools", path)
    servers = _word_list(metadata, "mcp-servers", path) or ()
    if allowed and not servers:
        raise SkillError(f"{path}: 'allowed-tools' requires 'mcp-servers'")

    return Skill(
        name=name,
        description=description,
        instructions=instructions,
        mcp_servers=servers,
        allowed_tools=allowed,
        path=path,
    )


@lru_cache(maxsize=None)
def load_skill(name: str) -> Skill:
    """Load ``skills/<name>/SKILL.md`` (cached)."""
    path = SKILLS_DIR / name / SKILL_FILE
    if not path.is_file():
        raise SkillError(f"No {SKILL_FILE} found at {path}")
    return parse_skill(path.read_text(encoding="utf-8"), path)


def discover_skills(root: Path = SKILLS_DIR) -> dict[str, Skill]:
    """All skills under ``root``, keyed by skill name."""
    skills: dict[str, Skill] = {}
    for path in sorted(root.glob(f"*/{SKILL_FILE}")):
        skill = parse_skill(path.read_text(encoding="utf-8"), path)
        if skill.name in skills:
            raise SkillError(f"Duplicate skill name {skill.name!r} in {path}")
        skills[skill.name] = skill
    return skills
