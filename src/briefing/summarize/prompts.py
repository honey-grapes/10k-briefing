from functools import lru_cache
from string import Template
from briefing.constants import PROMPT_PATH


# Formats section paragraphs as numbered lines
def format_section(paragraphs: list[str], start: int = 1) -> str:
    return "\n".join([f"[P{i}] {p}" for i, p in enumerate(paragraphs, start=start)])


@lru_cache
def _load_prompt(name: str, version: str = "v1") -> Template:
    prompt_path = PROMPT_PATH / version / f"{name}.md"
    raw_text = prompt_path.read_text(encoding="utf-8")
    return Template(raw_text)


# Render by replacing the placeholders
def render_prompt(name: str, version: str = "v1", **values) -> str:
    return _load_prompt(name, version).substitute(**values)
