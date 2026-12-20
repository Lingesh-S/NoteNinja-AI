"""Versioned prompt files that ship with the package."""

from importlib import resources
from string import Template

from pydantic import BaseModel

_USER_MARKER = "\n---user---\n"


class Prompt(BaseModel, frozen=True):
    """A prompt's system text and its user template, which uses $placeholders."""

    name: str
    version: str
    system: str
    user_template: str

    @property
    def id(self) -> str:
        """Name and version, such as "extract.v1". Part of every cache key and report."""
        return f"{self.name}.{self.version}"

    def render(self, **values: str) -> str:
        """Fill the user template. A missing placeholder raises KeyError."""
        return Template(self.user_template).substitute(values)


def load_prompt(name: str, version: str = "v1") -> Prompt:
    """Load <name>.<version>.md: system text, then a line "---user---", then the template."""
    path = resources.files("noteninja.prompts").joinpath(f"{name}.{version}.md")
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    system, marker, user = text.partition(_USER_MARKER)
    if not marker:
        raise ValueError(f"Prompt {name}.{version} has no ---user--- line.")
    return Prompt(name=name, version=version, system=system.strip(), user_template=user.strip())
