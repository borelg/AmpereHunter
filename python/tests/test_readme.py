"""The examples in the README must work."""

import re
from pathlib import Path

from amperehunter import Project


def test_examples(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    text = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8")
    first, second = re.findall(r"```python\n(.*?)```", text, re.DOTALL)
    (toml,) = re.findall(r"```toml\n(.*?)```", text, re.DOTALL)
    names = {"Project": Project}
    exec(first.replace("AmpereHunter()", "AmpereHunter(demo=True)"), names)
    table = capsys.readouterr().out
    shown = re.search(r"```\n(Phase.*?)```", text, re.DOTALL)
    assert [line.split()[:2] for line in shown[1].splitlines()] == [line.split()[:2] for line in table.splitlines()]
    (tmp_path / "ampere.toml").write_text(toml)
    exec(second, names)
    assert [p.phase for p in names["problems"]] == ["other"], "the button press"
