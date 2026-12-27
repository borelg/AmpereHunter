"""The project file: names and limits of the phases of one target."""

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Self

from .errors import ProjectError
from .phases import rules
from .report import check_limits

NAME = "ampere.toml"


@dataclass(frozen=True)
class Project:
    """Phases and limits, as in the file."""

    phases: Mapping[str, Any] = field(default_factory=dict)
    limits: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)

    @classmethod
    def load(cls, path: str | Path = NAME) -> Self:
        """Read and check a project file."""
        try:
            with Path(path).open("rb") as file:
                content = tomllib.load(file)
        except FileNotFoundError:
            raise ProjectError(f"{path} does not exist") from None
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
            raise ProjectError(f"{path}: {error}") from error
        if unknown := set(content) - {"phases", "limits"}:
            raise ProjectError(f"{path}: unknown section {', '.join(sorted(unknown))}. Use [phases] and [limits]")
        project = cls(content.get("phases", {}), content.get("limits", {}))
        try:
            if not isinstance(project.phases, Mapping) or not isinstance(project.limits, Mapping):
                raise ValueError("phases and limits must be sections")  # noqa: TRY004, TRY301
            check_limits(project.limits, [r.name for r in rules(project.phases)])
        except ValueError as error:
            raise ProjectError(f"{path}: {error}") from error
        return project
