import pytest

from amperehunter import Project, ProjectError
from amperehunter.phases import Rule, rules

GOOD = """
[phases]
radio = { input = 0 }
active = { above = "5 mA" }
[limits]
radio = { charge = "4 mC" }
other = { average = "10 uA" }
"""


def test_project(tmp_path):
    (tmp_path / "ampere.toml").write_text(GOOD)
    project = Project.load(tmp_path / "ampere.toml")
    assert rules(project.phases) == (Rule("radio", input=0), Rule("active", above=5e-3))
    assert project.limits["radio"] == {"charge": "4 mC"}


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [("[limits]", "[limit]", "unknown section limit"), ("radio = { charge", "raido = { charge", "no phase of that name"),
     ('"4 mC"', '"4 mA"', "4 mA"), ("input = 0", "input = 9", "0 to 7"), ("[phases]", "[phases", "ampere.toml"),
     (GOOD, "phases = 1", "sections")],
)  # fmt: skip
def test_mistakes(tmp_path, old, new, message):
    (tmp_path / "ampere.toml").write_text(GOOD.replace(old, new))
    with pytest.raises(ProjectError, match=message):
        Project.load(tmp_path / "ampere.toml")


def test_missing(tmp_path):
    with pytest.raises(ProjectError, match="does not exist"):
        Project.load(tmp_path / "ampere.toml")
