"""Result tables for the test programs, also shown on the GitHub run's page."""
import os


def q95(values):
    """Return (value not exceeded by 95 % of the runs, worst value)."""
    values = sorted(abs(v) for v in values)
    return values[int(.95 * len(values))], values[-1]


class Table:
    def __init__(self, title, note):
        self.title, self.note, self.rows = title, note, []

    def add(self, figure, values, limit, unit, scale=1):
        """Add a row. A limit of None means that the figure is only reported. Return True if it passes."""
        usual, worst = (v * scale for v in q95(values))
        good = limit is None or usual <= limit
        self.rows.append(f"| {figure} | {usual:.3g} {unit} | {worst:.3g} {unit} | "
                         f"{'none' if limit is None else f'{limit:.3g} {unit}'} | "
                         f"{'reported' if limit is None else 'pass' if good else '**FAIL**'} |")
        return good

    def show(self):
        text = "\n".join([f"## {self.title}", "", self.note, "", "| Figure | 95 % of runs | Worst run | Limit | |",
                          "|---|---|---|---|---|", *self.rows, ""])
        print(text)
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
                out.write(text + "\n")
