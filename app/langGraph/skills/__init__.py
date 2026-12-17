"""Skills of the hiking day planner, each defined by a SKILL.md.

User-facing skills:
- ``hike-planner/``: recommends trails via the hike-finder MCP server
- ``restaurant-finder/``: finds eateries/huts on the route via OSM + hike-finder POIs
- ``recipe-finder/``: suggests a post-hike recipe to cook at home (LLM only)

Supporting skills:
- ``intake/``: extracts structured fields from each chat message (LLM only)
- ``weather-check/``: current weather via the Weather MCP server

Each ``<name>/SKILL.md`` (frontmatter: name, description, metadata with MCP
servers and tool allowlist; body: instructions) is paired with a small
``<name_with_underscores>.py`` module (``weather.py`` for ``weather-check``) that
supplies per-turn data and parses output. See ``loader.py`` for the format.
"""

from . import hike_planner, intake, recipe_finder, restaurant_finder, weather

__all__ = ["hike_planner", "intake", "recipe_finder", "restaurant_finder", "weather"]
